import hashlib
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from flask import current_app
from sqlalchemy import func, or_

from models.database import Registrar_produto, Usuario, db
from service.build_product_catalog import build_product_catalog
from service.password_security import hash_password
from service.product_pdf_import import (
    PRODUCT_CATALOG_PARSER_VERSION,
    ProductImageCurationError,
    find_and_upload_product_image,
    track_unsplash_download,
)


_catalog_image_worker_lock = threading.Lock()
_catalog_image_worker_started = False


def _catalog_manifest_sources(pdf_directory):
    sources = []
    for pdf_path in sorted(Path(pdf_directory).glob("*.pdf")):
        sources.append({
            "filename": pdf_path.name,
            "size": pdf_path.stat().st_size,
            "modified_ns": pdf_path.stat().st_mtime_ns,
        })
    return sources


def _load_catalog_products(pdf_directory, manifest_path):
    pdf_directory = Path(pdf_directory)
    manifest_path = Path(manifest_path)
    sources = _catalog_manifest_sources(pdf_directory)
    if not sources:
        raise FileNotFoundError(f"Não encontrei PDFs de produtos em {pdf_directory}.")

    manifest_is_current = False
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest_is_current = (
                manifest.get("parser_version") == PRODUCT_CATALOG_PARSER_VERSION
                and manifest.get("sources") == sources
            )
        except (OSError, ValueError, AttributeError):
            manifest_is_current = False

    if not manifest_is_current:
        build_product_catalog(pdf_directory, manifest_path)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    products = manifest.get("products")
    if not isinstance(products, list) or not products:
        raise ValueError("O catálogo de produtos incorporado está vazio ou inválido.")
    return products


def _official_store():
    email = current_app.config["OFFICIAL_STORE_EMAIL"].strip().lower()
    store_name = current_app.config["OFFICIAL_STORE_NAME"].strip()
    matching_users = Usuario.query.filter(
        func.lower(Usuario.email) == email
    ).limit(2).all()
    if len(matching_users) > 1:
        raise RuntimeError("Existem várias contas com o email oficial da loja.")
    if matching_users:
        store = matching_users[0]
        store.nome = store_name
        return store

    digest = hashlib.sha256(email.encode("utf-8")).hexdigest().upper()
    store = Usuario(
        nome=store_name,
        telefone=f"store-{digest[:12].lower()}",
        senha_hash=hash_password(os.urandom(32).hex()),
        email=email,
        data_nascimento="none",
        codigo_convite=f"STORE{digest[:11]}",
    )
    db.session.add(store)
    db.session.flush()
    return store


def sync_official_product_catalog():
    products = _load_catalog_products(
        current_app.config["OFFICIAL_CATALOG_PDF_DIR"],
        current_app.config["OFFICIAL_CATALOG_MANIFEST"],
    )
    store = _official_store()
    existing = {
        product.seed_source: product
        for product in Registrar_produto.query.filter(
            Registrar_produto.id_usuario == store.id,
            Registrar_produto.seed_source.isnot(None),
        ).all()
    }

    created = 0
    updated = 0
    for entry in products:
        source = entry.get("source")
        product_data = entry.get("product")
        if not isinstance(source, str) or not isinstance(product_data, dict):
            raise ValueError("O catálogo incorporado contém um produto inválido.")

        product = existing.pop(source, None)
        if product is None:
            product = Registrar_produto(
                seed_source=source,
                url_imagem_produto="none",
                id_usuario=store.id,
                nome_vendedor=store.nome,
            )
            db.session.add(product)
            created += 1
        else:
            updated += 1

        product.nome_produto = product_data["nome"]
        product.descricao_produto = product_data["descricao"]
        product.tipo_produto = product_data["tipo"]
        product.preco_produto = product_data["preco"]
        product.quantidade_estoque = product_data.get("quantidade_estoque")
        product.nome_vendedor = store.nome

    db.session.commit()
    current_app.logger.info(
        "Catálogo oficial sincronizado: %s produtos novos, %s atualizados.",
        created,
        updated,
    )
    return store.id, created, updated


def _enrich_product_image(app, product_id, api_key):
    with app.app_context():
        product = db.session.get(Registrar_produto, product_id)
        if not product or product.url_imagem_produto not in (None, "", "none"):
            return
        try:
            image = find_and_upload_product_image(api_key, {
                "nome": product.nome_produto,
                "tipo": product.tipo_produto,
            })
            product.url_imagem_produto = image["url"]
            product.image_source_url = image.get("source_url")
            product.image_creator = image.get("creator")
            product.image_license = image.get("license")
            db.session.commit()
            track_unsplash_download(
                image.get("download_location"),
                app.config.get("UNSPLASH_ACCESS_KEY"),
            )
            try:
                from routes.websocket import socketio

                socketio.emit(
                    "produto_imagem_atualizada",
                    {
                        "id": product.id,
                        "id_usuario": product.id_usuario,
                        "url_imagem_produto": product.url_imagem_produto,
                        "image_source_url": product.image_source_url,
                        "image_creator": product.image_creator,
                        "image_license": product.image_license,
                    },
                    namespace="/",
                )
            except Exception:
                app.logger.exception(
                    "Falha ao notificar clientes sobre a imagem do produto oficial %s.",
                    product_id,
                )
        except ProductImageCurationError as error:
            db.session.rollback()
            app.logger.info(
                "Sem imagem aprovada para o produto oficial %s: %s",
                product_id,
                error.curation_result.get("rejection_reason"),
            )
        except Exception as error:
            db.session.rollback()
            app.logger.warning(
                "Falha ao preparar imagem do produto oficial %s (%s).",
                product_id,
                type(error).__name__,
                exc_info=True,
            )


def _process_missing_product_images(app, api_key):
    with app.app_context():
        product_ids = [
            row[0]
            for row in db.session.query(Registrar_produto.id).filter(
                Registrar_produto.seed_source.isnot(None),
                or_(
                    Registrar_produto.url_imagem_produto.is_(None),
                    Registrar_produto.url_imagem_produto == "",
                    Registrar_produto.url_imagem_produto == "none",
                ),
            ).all()
        ]
    with ThreadPoolExecutor(max_workers=4) as executor:
        tasks = [
            executor.submit(_enrich_product_image, app, product_id, api_key)
            for product_id in product_ids
        ]
        for task in as_completed(tasks):
            task.result()


def start_official_catalog_image_worker(app):
    global _catalog_image_worker_started
    with _catalog_image_worker_lock:
        if _catalog_image_worker_started or app.config.get("TESTING"):
            return
        _catalog_image_worker_started = True

    access_key = app.config.get("UNSPLASH_ACCESS_KEY")
    if not access_key:
        app.logger.warning(
            "A pesquisa de imagens do catálogo oficial está desativada: "
            "falta UNSPLASH_ACCESS_KEY."
        )
        return

    worker = threading.Thread(
        target=_process_missing_product_images,
        args=(app, access_key),
        name="official-catalog-image-enrichment",
        daemon=True,
    )
    worker.start()
