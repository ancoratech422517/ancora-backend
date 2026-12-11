import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from models.database import Registrar_produto, Usuario, db
from service.product_catalog_seed import (
    _load_catalog_products,
    sync_official_product_catalog,
)
from service.product_pdf_import import PRODUCT_CATALOG_PARSER_VERSION


class ProductCatalogSeedTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SECRET_KEY="product-catalog-test-secret-with-at-least-32-bytes",
            OFFICIAL_STORE_EMAIL="ancoranew18@gmail.com",
            OFFICIAL_STORE_NAME="Âncora Ecommerce",
            OFFICIAL_CATALOG_PDF_DIR="unused",
            OFFICIAL_CATALOG_MANIFEST="unused",
            TESTING=True,
        )
        db.init_app(self.app)
        with self.app.app_context():
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    @patch(
        "service.product_catalog_seed._load_catalog_products",
        return_value=[{
            "source": "catalogo.pdf:YL001",
            "product": {
                "nome": "Produto de teste",
                "descricao": "Descrição curta.",
                "tipo": "Geral",
                "preco": "110",
                "quantidade_estoque": 3,
                "detalhes": "Referência: YL001",
            },
        }],
    )
    def test_sync_creates_official_owner_and_is_idempotent(self, _load_catalog):
        with self.app.app_context():
            first_result = sync_official_product_catalog()
            second_result = sync_official_product_catalog()

            owners = Usuario.query.filter_by(email="ancoranew18@gmail.com").all()
            products = Registrar_produto.query.filter(
                Registrar_produto.seed_source.isnot(None)
            ).all()

        self.assertEqual(first_result[1:], (1, 0))
        self.assertEqual(second_result[1:], (0, 1))
        self.assertEqual(len(owners), 1)
        self.assertEqual(owners[0].nome, "Âncora Ecommerce")
        self.assertTrue(owners[0].telefone.startswith("store-"))
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0].id_usuario, owners[0].id)
        self.assertEqual(products[0].preco_produto, "110")
        self.assertEqual(products[0].seed_source, "catalogo.pdf:YL001")
        self.assertEqual(products[0].url_imagem_produto, "none")

    def test_manifest_from_an_older_parser_version_is_rebuilt(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            pdf_directory = Path(temp_dir) / "pdfs"
            pdf_directory.mkdir()
            pdf_path = pdf_directory / "catalogo.pdf"
            pdf_path.write_bytes(b"%PDF-1.4")
            source = {
                "filename": pdf_path.name,
                "size": pdf_path.stat().st_size,
                "modified_ns": pdf_path.stat().st_mtime_ns,
            }
            manifest_path = Path(temp_dir) / "catalog.json"
            manifest_path.write_text(json.dumps({
                "sources": [source],
                "products": [{"source": "stale-manifest"}],
            }), encoding="utf-8")
            rebuilt_products = [{"source": "updated-parser"}]

            def rebuild(_pdf_directory, output_path):
                Path(output_path).write_text(json.dumps({
                    "parser_version": PRODUCT_CATALOG_PARSER_VERSION,
                    "sources": [source],
                    "products": rebuilt_products,
                }), encoding="utf-8")

            with patch(
                "service.product_catalog_seed.build_product_catalog",
                side_effect=rebuild,
            ) as build_catalog:
                products = _load_catalog_products(pdf_directory, manifest_path)

        build_catalog.assert_called_once_with(pdf_directory, manifest_path)
        self.assertEqual(products, rebuilt_products)


if __name__ == "__main__":
    unittest.main()
