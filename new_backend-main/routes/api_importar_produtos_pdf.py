import logging
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import cloudinary.uploader
import requests
from flask import Blueprint, current_app, g, jsonify, request

from models.database import ImportacaoProdutos, Registrar_produto, Usuario, db
from routes.websocket import socketio
from service.product_pdf_import import (
    PdfOcrUnavailableError,
    ProductImageCurationError,
    extract_pdf_pages,
    extract_products_from_pages,
    find_and_upload_product_image,
    track_unsplash_download,
)

from service.upload_validation import upload_size, validate_extension

importar_produtos_pdf = Blueprint("importar_produtos_pdf", __name__)
_LOGGER = logging.getLogger(__name__)
MAX_PDF_BYTES = 120 * 1024 * 1024
IMPORT_TTL = timedelta(minutes=30)


def _user_id():
    try:
        return int(g.principal["sub"])
    except (KeyError, TypeError, ValueError):
        return None


def _extract_and_enrich_products(pdf_bytes):
    paginas = extract_pdf_pages(pdf_bytes)
    return extract_products_from_pages(paginas)


def _remover_imagens(public_ids):
    erros = []
    for public_id in public_ids:
        try:
            cloudinary.uploader.destroy(public_id, resource_type="image")
        except Exception as error:
            erros.append(error)
    if erros:
        raise RuntimeError("Não foi possível remover todas as imagens temporárias.") from erros[0]


def _preparar_produto(produto, api_key):
    try:
        imagem = find_and_upload_product_image(api_key, produto)
    except ProductImageCurationError as error:
        _LOGGER.info(
            "Nenhuma imagem de catálogo passou pela curadoria de «%s»: %s",
            produto.get("nome", "Produto sem nome"),
            error.curation_result.get("rejection_reason"),
        )
        imagem = {
            "url": "none",
            "public_id": None,
            "source_url": None,
            "creator": None,
            "curadoria_imagem": error.curation_result,
        }
    except (ValueError, requests.RequestException) as error:
        _LOGGER.warning(
            "Não foi possível obter imagem para «%s»; o produto seguirá sem foto (%s).",
            produto.get("nome", "Produto sem nome"),
            type(error).__name__,
            exc_info=True,
        )
        imagem = {
            "url": "none",
            "public_id": None,
            "source_url": None,
            "creator": None,
            "curadoria_imagem": None,
        }
    return {
        **produto,
        "url_imagem_produto": imagem["url"],
        "cloudinary_public_id": imagem.get("public_id"),
        "image_source_url": imagem.get("source_url"),
        "image_creator": imagem.get("creator"),
        "image_license": imagem.get("license"),
        "unsplash_download_location": imagem.get("download_location"),
        "curadoria_imagem": imagem.get("curadoria_imagem"),
    }


def _preparar_produtos(produtos, api_key):
    preparados = {}
    erros = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        for inicio in range(0, len(produtos), 4):
            lote = produtos[inicio:inicio + 4]
            tarefas = {
                executor.submit(_preparar_produto, produto, api_key): inicio + indice
                for indice, produto in enumerate(lote)
            }
            for tarefa in as_completed(tarefas):
                try:
                    preparados[tarefas[tarefa]] = tarefa.result()
                except Exception as error:
                    erros.append(error)
            if erros:
                break

    if erros:
        try:
            _remover_imagens([
                produto["cloudinary_public_id"]
                for produto in preparados.values()
                if produto.get("cloudinary_public_id")
            ])
        except Exception:
            current_app.logger.exception("Falha ao limpar imagens de uma importação incompleta")
        raise erros[0]
    return [preparados[indice] for indice in range(len(produtos))]


@importar_produtos_pdf.route("/api/produtos/importacao/pdf/preview", methods=["POST"])
def preview_importacao_pdf():
    user_id = _user_id()
    if user_id is None:
        return jsonify({"error": "Sessão inválida."}), 401
    if not db.session.get(Usuario, user_id):
        return jsonify({"error": "Utilizador não encontrado."}), 404

    ficheiro = request.files.get("pdf")
    if not ficheiro or not ficheiro.filename:
        return jsonify({"error": "Seleciona o PDF com os dados dos produtos."}), 400
    try:
        validate_extension(ficheiro, {"pdf"})
        upload_size(ficheiro, MAX_PDF_BYTES)
        pdf_bytes = ficheiro.read()
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    access_key = current_app.config.get("UNSPLASH_ACCESS_KEY")
    if not access_key:
        return jsonify({"error": "Configure UNSPLASH_ACCESS_KEY para pesquisar imagens."}), 503

    try:
        produtos = _extract_and_enrich_products(pdf_bytes)
    except PdfOcrUnavailableError as error:
        current_app.logger.error("OCR de PDF não está disponível: %s", error)
        return jsonify({"error": str(error)}), 503
    except ValueError as error:
        return jsonify({"error": str(error)}), 422

    try:
        preparados = _preparar_produtos(produtos, access_key)
    except ValueError as error:
        current_app.logger.info("Não foi possível preparar o lote PDF: %s", error)
        return jsonify({"error": str(error)}), 422
    except requests.RequestException as error:
        current_app.logger.warning(
            "Serviço de pesquisa de imagens indisponível (%s)", type(error).__name__
        )
        return jsonify({"error": "A pesquisa de imagens está temporariamente indisponível."}), 503
    except Exception as error:
        current_app.logger.warning(
            "Falha ao preparar imagens do lote PDF (%s)", type(error).__name__
        )
        return jsonify({"error": "Não foi possível preparar as imagens dos produtos."}), 503

    lote_id = str(uuid.uuid4())
    lote = ImportacaoProdutos(
        id=lote_id,
        id_usuario=user_id,
        produtos=preparados,
        estado="pendente",
    )
    try:
        db.session.add(lote)
        db.session.commit()
    except Exception:
        db.session.rollback()
        try:
            _remover_imagens([
                produto["cloudinary_public_id"]
                for produto in preparados
                if produto.get("cloudinary_public_id")
            ])
        except Exception:
            current_app.logger.exception("Falha ao limpar imagens de um lote não guardado")
        current_app.logger.exception("Falha ao guardar a pré-visualização do lote PDF")
        return jsonify({"error": "Não foi possível preparar a pré-visualização."}), 500

    return jsonify({
        "batch_id": lote_id,
        "expires_in": int(IMPORT_TTL.total_seconds()),
        "produtos": [
            {
                "nome": produto["nome"],
                "descricao": produto["descricao"],
                "tipo": produto["tipo"],
                "preco": produto["preco"],
                "preco_original": produto["preco_original"],
                "quantidade_estoque": produto["quantidade_estoque"],
                "detalhes": produto["detalhes"],
                "imagem": produto["url_imagem_produto"],
                "origem_imagem": produto.get("image_source_url"),
                "image_creator": produto.get("image_creator"),
                "image_license": produto.get("image_license"),
                "curadoria_imagem": produto.get("curadoria_imagem"),
            }
            for produto in preparados
        ],
    }), 200


@importar_produtos_pdf.route("/api/produtos/importacao/confirmar", methods=["POST"])
def confirmar_importacao_pdf():
    user_id = _user_id()
    if user_id is None:
        return jsonify({"error": "Sessão inválida."}), 401
    payload = request.get_json(silent=True)
    batch_id = payload.get("batch_id") if isinstance(payload, dict) else None
    if not isinstance(batch_id, str):
        return jsonify({"error": "Lote de produtos inválido."}), 400

    lote = db.session.query(ImportacaoProdutos).filter_by(
        id=batch_id,
        id_usuario=user_id,
    ).with_for_update().first()
    if not lote:
        return jsonify({"error": "Lote não encontrado."}), 404
    if lote.estado != "pendente":
        return jsonify({"error": "Este lote já foi processado."}), 409
    agora_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    if lote.criado_em < agora_utc - IMPORT_TTL:
        try:
            _remover_imagens([
                produto["cloudinary_public_id"]
                for produto in lote.produtos
                if produto.get("cloudinary_public_id")
            ])
        except Exception as error:
            current_app.logger.warning(
                "Falha ao remover imagens de uma pré-visualização expirada (%s)",
                type(error).__name__,
            )
            return jsonify({"error": "Não foi possível limpar as imagens temporárias. Tenta novamente."}), 503
        lote.estado = "expirado"
        db.session.commit()
        return jsonify({"error": "A pré-visualização expirou. Envie o PDF novamente."}), 410

    vendedor = db.session.get(Usuario, user_id)
    if not vendedor:
        return jsonify({"error": "Utilizador não encontrado."}), 404

    novos_produtos = [
        Registrar_produto(
            nome_produto=produto["nome"],
            descricao_produto=produto["descricao"],
            tipo_produto=produto["tipo"],
            preco_produto=produto["preco"],
            url_imagem_produto=produto["url_imagem_produto"],
            quantidade_estoque=produto.get("quantidade_estoque"),
            image_source_url=produto.get("image_source_url"),
            image_creator=produto.get("image_creator"),
            image_license=produto.get("image_license"),
            nome_vendedor=vendedor.nome,
            id_usuario=user_id,
        )
        for produto in lote.produtos
    ]
    try:
        db.session.add_all(novos_produtos)
        lote.estado = "concluido"
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Falha ao registar os produtos do lote PDF")
        return jsonify({"error": "Não foi possível registar os produtos."}), 500

    access_key = current_app.config.get("UNSPLASH_ACCESS_KEY")
    for produto in lote.produtos:
        track_unsplash_download(
            produto.get("unsplash_download_location"),
            access_key,
        )

    socketio.emit("produto_registrado", {
        "id_usuario": user_id,
        "quantidade": len(novos_produtos),
        "origem": "importacao_pdf",
    }, namespace="/")
    return jsonify({"status": "Produtos registados com sucesso.", "quantidade": len(novos_produtos)}), 200


@importar_produtos_pdf.route("/api/produtos/importacao/cancelar", methods=["POST"])
def cancelar_importacao_pdf():
    user_id = _user_id()
    if user_id is None:
        return jsonify({"error": "Sessão inválida."}), 401
    payload = request.get_json(silent=True)
    batch_id = payload.get("batch_id") if isinstance(payload, dict) else None
    if not isinstance(batch_id, str):
        return jsonify({"error": "Lote de produtos inválido."}), 400

    lote = db.session.query(ImportacaoProdutos).filter_by(
        id=batch_id,
        id_usuario=user_id,
    ).with_for_update().first()
    if not lote:
        return jsonify({"error": "Lote não encontrado."}), 404
    if lote.estado != "pendente":
        return jsonify({"error": "Este lote já foi processado."}), 409

    try:
        _remover_imagens([
            produto["cloudinary_public_id"]
            for produto in lote.produtos
            if produto.get("cloudinary_public_id")
        ])
    except Exception as error:
        current_app.logger.warning(
            "Falha ao remover imagens de um lote cancelado (%s)", type(error).__name__
        )
        return jsonify({"error": "Não foi possível limpar as imagens temporárias. Tenta novamente."}), 503

    lote.estado = "cancelado"
    db.session.commit()
    return jsonify({"status": "Importação cancelada."}), 200
