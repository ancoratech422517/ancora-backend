import io
import unittest
from unittest.mock import patch

from flask import Flask, g, request

from models.database import ImportacaoProdutos, Registrar_produto, Usuario, db
from routes.api_importar_produtos_pdf import importar_produtos_pdf
from service.product_pdf_import import (
    PdfOcrUnavailableError,
    _extrair_tabelas_largura_fixa,
    extract_pdf_pages,
    extract_products_from_pages,
    find_and_upload_product_image,
    upload_product_image,
)


class ProductPdfParsingTests(unittest.TestCase):
    def test_extracts_text_from_every_pdf_page(self):
        class FakePage:
            def __init__(self, text):
                self.text = text

            def extract_text(self, extraction_mode):
                self.extraction_mode = extraction_mode
                return self.text

        class FakeReader:
            is_encrypted = False
            pages = [
                FakePage("Página 1 com texto selecionável suficiente."),
                FakePage("Página 2 com texto selecionável suficiente."),
            ]

            def __init__(self, _file, strict):
                self.strict = strict

        with patch("service.product_pdf_import.PdfReader", FakeReader):
            paginas = extract_pdf_pages(b"pdf")

        self.assertEqual(
            paginas,
            [
                "Página 1 com texto selecionável suficiente.",
                "Página 2 com texto selecionável suficiente.",
            ],
        )

    def test_scanned_pdf_pages_use_ocr_when_text_is_not_selectable(self):
        class FakePage:
            def extract_text(self, extraction_mode):
                return ""

        class FakeReader:
            is_encrypted = False
            pages = [FakePage()]

            def __init__(self, _file, strict):
                self.strict = strict

        def fake_ocr(_pdf_bytes, paginas, indices):
            self.assertEqual(indices, [0])
            paginas[0] = "Produto IMIDOS 1.000,00"

        with (
            patch("service.product_pdf_import.PdfReader", FakeReader),
            patch("service.product_pdf_import._ocr_pdf_pages", side_effect=fake_ocr) as ocr,
        ):
            paginas = extract_pdf_pages(b"pdf")

        self.assertEqual(paginas, ["Produto IMIDOS 1.000,00"])
        ocr.assert_called_once()

    def test_delimited_table_preserves_pdf_prices_and_extracts_product_fields(self):
        pagina = (
            "Produto;Preço;Quantidade;Categoria;Descrição;Marca\n"
            "Camisola azul;1.500,00 Kz;12;Moda;Algodão confortável. Ideal para uso diário.;Marca A\n"
            "Telemóvel X;80.000 Kz;3;;Telefone desbloqueado.;Marca B\n"
        )

        with patch("service.product_pdf_import.requests.post") as external_request:
            produtos = extract_products_from_pages([pagina])

        self.assertEqual(len(produtos), 2)
        self.assertEqual(produtos[0]["nome"], "Camisola azul")
        self.assertEqual(produtos[0]["preco_original"], "1500.00")
        self.assertEqual(produtos[0]["preco"], "1500.00")
        self.assertEqual(produtos[0]["quantidade_estoque"], 12)
        self.assertEqual(produtos[0]["tipo"], "Moda")
        self.assertEqual(produtos[0]["descricao"], "Algodão confortável.")
        self.assertEqual(produtos[0]["detalhes"], "Marca A")
        self.assertEqual(produtos[1]["tipo"], "Eletrónica")
        self.assertEqual(produtos[1]["descricao"], "Telefone desbloqueado.")
        external_request.assert_not_called()

    def test_aligned_table_is_parsed_without_delimiters(self):
        pagina = (
            f"{'Nome do produto':<24}{'Preço':<16}{'Quantidade':<12}\n"
            f"{'Camisa azul':<24}{'2.000 Kz':<16}{'8':<12}\n"
            f"{'Teclado':<24}{'5.500 Kz':<16}{'2':<12}\n"
        )

        produtos = extract_products_from_pages([pagina])

        self.assertEqual([produto["nome"] for produto in produtos], ["Camisa azul", "Teclado"])
        self.assertEqual([produto["quantidade_estoque"] for produto in produtos], [8, 2])
        self.assertEqual([produto["preco"] for produto in produtos], ["2000", "5500"])
        self.assertEqual(produtos[0]["tipo"], "Moda e acessórios")
        self.assertEqual(produtos[1]["tipo"], "Eletrónica")

    def test_recovers_price_when_product_name_is_on_previous_line(self):
        cabecalho = (
            f"{'Produto':<20}{'Quantidade':<14}"
            f"{'Preço unitário':<18}{'Total':<12}"
        )
        linha_com_valores = (
            f"{'':<20}{'2':<14}{'1.000,00':<18}{'2.000,00':<12}"
        )
        pagina = f"{cabecalho}\nIMIDOS\n{linha_com_valores}\n"

        with self.assertRaisesRegex(ValueError, "IMIDOS"):
            _extrair_tabelas_largura_fixa(pagina)

        produto = extract_products_from_pages([pagina])[0]

        self.assertEqual(produto["nome"], "IMIDOS")
        self.assertEqual(produto["preco_original"], "1000.00")
        self.assertEqual(produto["preco"], "1000.00")
        self.assertEqual(produto["quantidade_estoque"], 2)

    def test_still_reports_price_missing_when_continuation_has_no_values(self):
        pagina = f"{'Produto':<20}{'Preço unitário':<18}\nIMIDOS\n"

        with self.assertRaisesRegex(ValueError, "preço do produto «IMIDOS»"):
            extract_products_from_pages([pagina])

    def test_recovers_quantity_when_column_alignment_reads_price_as_quantity(self):
        cabecalho = (
            f"{'Produto':<20}{'Preço unitário':<16}"
            f"{'Quantidade':<14}{'Total':<12}"
        )
        linha = (
            f"{'IMIDOS':<20}{'1.000,00':<16}"
            f"{'3.000.000.000':<14}{'2.000,00':<12}"
        )
        pagina = f"{cabecalho}\n{linha}\n"

        with self.assertRaisesRegex(ValueError, "quantidade indicada no PDF"):
            _extrair_tabelas_largura_fixa(pagina)

        produto = extract_products_from_pages([pagina])[0]

        self.assertEqual(produto["nome"], "IMIDOS")
        self.assertEqual(produto["quantidade_estoque"], 2)
        self.assertEqual(produto["preco"], "1000.00")

    def test_catalog_layout_uses_price_with_vat_and_joins_wrapped_product_names(self):
        cabecalho = (
            f"{'NOME DO PRODUTO':<36}{'NOVA REFERÊNCIA':<20}"
            f"{'PREÇO':<16}{'PREÇO Com IVA':<18}{'QUANTIDADE':<20}"
            f"{'PREÇO':<16}{'PREÇO Com IVA':<16}{'QUANTIDADE':<16}{'IVA':<8}"
        )
        primeira_linha = (
            f"{'BOTAS DE CHUVA DE MULHER':<36}{'BH001':<20}"
            f"{'2,200.00':<16}{'2,508.00':<18}{'1 PARES':<20}"
            f"{'-':<16}{'-':<16}{'-':<16}{'14%':<8}"
        )
        produto_com_nome_partido = (
            f"{'HIDRÓXIDO DE ALUMÍNIO EM':<36}{'YL087':<20}"
            f"{'400.00':<16}{'400.00':<18}{'1 CAIXINHA':<20}"
            f"{'-':<16}{'-':<16}{'-':<16}{'0%':<8}"
        )
        continuacao = "COMPRIMIDOS(250MG+120MG)"
        pagina = "\n".join((
            cabecalho,
            primeira_linha,
            produto_com_nome_partido,
            continuacao,
        ))

        produtos = extract_products_from_pages([pagina])

        self.assertEqual(len(produtos), 2)
        self.assertEqual(produtos[0]["nome"], "BOTAS DE CHUVA DE MULHER")
        self.assertEqual(produtos[0]["preco_original"], "2200.00")
        self.assertEqual(produtos[0]["preco"], "2508.00")
        self.assertEqual(produtos[0]["quantidade_estoque"], 1)
        self.assertEqual(
            produtos[1]["nome"],
            "HIDRÓXIDO DE ALUMÍNIO EM COMPRIMIDOS(250MG+120MG)",
        )
        self.assertEqual(produtos[1]["tipo"], "Farmácia e saúde")

    def test_catalog_header_is_carried_across_pdf_pages(self):
        cabecalho = (
            f"{'NOME DO PRODUTO':<36}{'NOVA REFERÊNCIA':<20}"
            f"{'PREÇO':<16}{'PREÇO Com IVA':<18}{'QUANTIDADE':<20}"
            f"{'PREÇO':<16}{'PREÇO Com IVA':<16}{'QUANTIDADE':<16}{'IVA':<8}"
        )
        primeira_linha = (
            f"{'CADEIRA DE RODAS':<36}{'YL001':<20}"
            f"{'20,000.00':<16}{'20,000.00':<18}{'1 PCS':<20}"
            f"{'-':<16}{'-':<16}{'-':<16}{'0%':<8}"
        )
        segunda_linha = (
            f"{'TERMÓMETRO DIGITAL':<36}{'YL002':<20}"
            f"{'1,500.00':<16}{'1,500.00':<18}{'2 PCS':<20}"
            f"{'-':<16}{'-':<16}{'-':<16}{'0%':<8}"
        )

        produtos = extract_products_from_pages([
            f"{cabecalho}\n{primeira_linha}",
            f"{segunda_linha}\nPara mais quantidades contacte: 939171028\n"
            "AO006200000145318910188",
        ])

        self.assertEqual(
            [produto["nome"] for produto in produtos],
            ["CADEIRA DE RODAS", "TERMÓMETRO DIGITAL"],
        )
        self.assertEqual(
            [produto["preco"] for produto in produtos],
            ["20000.00", "1500.00"],
        )

    def test_labeled_product_blocks_are_parsed_without_assistant(self):
        paginas = [
            "Nome: Perfume Floral\nPreço: 10.000 Kz\nQuantidade: 4\n"
            "Marca: Exemplo\nDescrição: Fragrância floral. Aroma leve para o dia a dia.\n\n"
            "Nome: Produto sem categoria\nPreço: 500 Kz\nQuantidade: 1"
        ]

        produtos = extract_products_from_pages(paginas)

        self.assertEqual(len(produtos), 2)
        self.assertEqual(produtos[0]["nome"], "Perfume Floral")
        self.assertEqual(produtos[0]["tipo"], "Beleza e cuidados pessoais")
        self.assertEqual(produtos[0]["descricao"], "Fragrância floral.")
        self.assertEqual(produtos[0]["detalhes"], "Exemplo")
        self.assertEqual(produtos[1]["tipo"], "Geral")
        self.assertEqual(produtos[1]["descricao"], "Produto sem categoria.")

    def test_missing_product_rows_returns_extraction_error(self):
        with self.assertRaisesRegex(ValueError, "Não encontrei produtos estruturados"):
            extract_products_from_pages(["Texto sem tabela de produtos"])


class ProductImageHandlingTests(unittest.TestCase):
    def test_image_search_tries_next_google_images_result_after_download_failure(self):
        images = [
            {"image_url": "https://first.example/image.jpg", "source_url": None, "creator": None},
            {"image_url": "https://second.example/image.jpg", "source_url": None, "creator": None},
        ]
        uploaded = {
            "url": "https://res.cloudinary.com/demo/product.jpg",
            "public_id": "product",
        }

        with (
            patch("service.product_pdf_import.find_serper_images", return_value=images),
            patch(
                "service.product_pdf_import.upload_product_image",
                side_effect=[ValueError("A origem não devolveu uma imagem."), uploaded],
            ) as upload,
        ):
            result = find_and_upload_product_image(
                "test-api-key",
                {"nome": "Produto", "tipo": "Geral"},
            )

        self.assertEqual(result["url"], uploaded["url"])
        self.assertEqual(result["image_url"], images[1]["image_url"])
        self.assertEqual(upload.call_count, 2)

    def test_image_search_tries_serper_thumbnail_after_full_image_download_fails(self):
        image = {
            "image_url": "https://first.example/full.jpg",
            "thumbnail_url": "https://first.example/thumbnail.jpg",
            "source_url": None,
            "creator": None,
        }
        uploaded = {
            "url": "https://res.cloudinary.com/demo/product.jpg",
            "public_id": "product",
        }

        with (
            patch("service.product_pdf_import.find_serper_images", return_value=[image]),
            patch(
                "service.product_pdf_import.upload_product_image",
                side_effect=[ValueError("HTTPError"), uploaded],
            ) as upload,
        ):
            result = find_and_upload_product_image(
                "test-api-key",
                {"nome": "Produto", "tipo": "Geral"},
            )

        self.assertEqual(result["image_url"], image["thumbnail_url"])
        self.assertEqual(upload.call_args_list[1].args[0], image["thumbnail_url"])

    def test_image_search_uses_public_image_url_when_cloudinary_upload_fails(self):
        image = {
            "image_url": "https://images.example/product.jpg",
            "source_url": "https://shop.example/product",
            "creator": "Loja",
        }

        def find_images(_api_key, _product, site=None):
            return [image] if site is None else []

        with (
            patch("service.product_pdf_import.find_serper_images", side_effect=find_images),
            patch("service.product_pdf_import.upload_product_image", side_effect=ValueError("HTTPError")),
            patch("service.product_pdf_import._validar_url_publica"),
        ):
            result = find_and_upload_product_image(
                "test-api-key",
                {"nome": "Produto", "tipo": "Geral"},
            )

        self.assertEqual(result["url"], image["image_url"])
        self.assertIsNone(result["public_id"])
        self.assertEqual(result["source_url"], image["source_url"])

    def test_supplier_image_search_runs_after_google_images_fail(self):
        uploaded = {
            "url": "https://res.cloudinary.com/demo/product.jpg",
            "public_id": "product",
        }
        searches = []

        def find_images(_api_key, _product, site=None):
            searches.append(site)
            if site is None:
                return [{"image_url": "https://google.example/image.jpg"}]
            if site == "made-in-china.com":
                return [{
                    "image_url": "https://supplier.example/image.jpg",
                    "source_url": "https://www.made-in-china.com/product",
                    "creator": "Made-in-China",
                }]
            return []

        with (
            patch("service.product_pdf_import.find_serper_images", side_effect=find_images),
            patch(
                "service.product_pdf_import.upload_product_image",
                side_effect=[ValueError("Google image unavailable."), uploaded],
            ),
        ):
            result = find_and_upload_product_image(
                "test-api-key",
                {"nome": "ECG-06", "tipo": "Equipamento médico"},
            )

        self.assertEqual(result["url"], uploaded["url"])
        self.assertEqual(result["source_url"], "https://www.made-in-china.com/product")
        self.assertEqual(searches, [None, "made-in-china.com"])

    def test_image_search_checks_all_supplier_sites_before_reporting_failure(self):
        searches = []

        def no_images(_api_key, _product, site=None):
            searches.append(site)
            return []

        with patch(
            "service.product_pdf_import.find_serper_images",
            side_effect=no_images,
        ):
            with self.assertRaisesRegex(ValueError, "fontes alternativas"):
                find_and_upload_product_image(
                    "test-api-key",
                    {"nome": "Produto sem imagem", "tipo": "Geral"},
                )

        self.assertEqual(
            searches,
            [
                None,
                "made-in-china.com",
                "alibaba.com",
                "1688.com",
                "aliexpress.com",
            ],
        )

    def test_google_image_redirect_is_revalidated_and_followed(self):
        class FakeResponse:
            def __init__(self, headers, redirect=False):
                self.headers = headers
                self.is_redirect = redirect

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def raise_for_status(self):
                return None

            def iter_content(self, chunk_size):
                self.chunk_size = chunk_size
                return iter([b"image"])

        redirect = FakeResponse(
            {"Location": "https://cdn.example/product.jpg"},
            redirect=True,
        )
        image = FakeResponse({
            "Content-Type": "image/jpeg",
            "Content-Length": "5",
        })

        with (
            patch(
                "service.product_pdf_import._validar_url_publica"
            ) as validate_url,
            patch(
                "service.product_pdf_import.requests.get",
                side_effect=[redirect, image],
            ) as get_image,
            patch(
                "service.product_pdf_import.cloudinary.uploader.upload",
                return_value={
                    "secure_url": "https://res.cloudinary.com/demo/product.jpg",
                    "public_id": "product",
                },
            ),
        ):
            result = upload_product_image("https://images.example/google-result")

        self.assertEqual(result["public_id"], "product")
        self.assertEqual(
            [call.args[0] for call in validate_url.call_args_list],
            [
                "https://images.example/google-result",
                "https://cdn.example/product.jpg",
            ],
        )
        self.assertEqual(get_image.call_count, 2)
        self.assertFalse(get_image.call_args_list[0].kwargs["allow_redirects"])


class ProductPdfImportApiTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SECRET_KEY="product-pdf-test-secret-with-at-least-32-bytes",
            TESTING=True,
            API_KEY_SERPER="test-key",
        )
        db.init_app(self.app)
        self.app.register_blueprint(importar_produtos_pdf)

        @self.app.before_request
        def set_test_principal():
            g.principal = {"sub": request.headers.get("X-Test-User-ID", "1")}

        with self.app.app_context():
            db.create_all()
            db.session.add(Usuario(
                nome="Vendedora",
                telefone="100",
                senha_hash="hash",
                email="vendedora@example.test",
                data_nascimento="1990-01-01",
                codigo_convite="TESTPRODUCTPDF01",
            ))
            db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def authenticate(self, user_id=1):
        self.client.environ_base["HTTP_X_TEST_USER_ID"] = str(user_id)

    def prepare_preview(self):
        return self.client.post(
            "/api/produtos/importacao/pdf/preview",
            data={"pdf": (io.BytesIO(b"%PDF-1.4"), "catalogo.pdf")},
            content_type="multipart/form-data",
        )

    @patch(
        "routes.api_importar_produtos_pdf._extract_and_enrich_products",
        side_effect=PdfOcrUnavailableError("OCR indisponível"),
    )
    def test_preview_reports_unavailable_server_ocr(self, _extract):
        self.authenticate()

        response = self.prepare_preview()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"], "OCR indisponível")

    @patch("routes.api_importar_produtos_pdf.socketio.emit")
    @patch(
        "routes.api_importar_produtos_pdf.find_and_upload_product_image",
        return_value={
            "url": "https://res.cloudinary.com/demo/produto.jpg",
            "public_id": "produto-1",
            "image_url": "https://images.example.test/produto.jpg",
            "source_url": None,
            "creator": "Loja",
        },
    )
    @patch(
        "routes.api_importar_produtos_pdf._extract_and_enrich_products",
        return_value=[{
            "nome": "Camisa azul",
            "descricao": "Camisa de algodão",
            "tipo": "Moda",
            "preco_original": "1000",
            "preco": "1100",
            "quantidade_estoque": 4,
            "detalhes": "Tamanho M",
        }],
    )
    def test_preview_requires_confirmation_and_batch_is_one_time(
        self, _extract, _find_and_upload_image, _emit
    ):
        self.authenticate()
        preview = self.prepare_preview()

        self.assertEqual(preview.status_code, 200)
        produto_preview = preview.get_json()["produtos"][0]
        self.assertEqual(produto_preview["preco"], "1100")
        self.assertEqual(produto_preview["preco_original"], "1000")
        self.assertEqual(produto_preview["quantidade_estoque"], 4)
        lote_id = preview.get_json()["batch_id"]
        with self.app.app_context():
            self.assertEqual(db.session.query(Registrar_produto).count(), 0)
            self.assertEqual(db.session.get(ImportacaoProdutos, lote_id).estado, "pendente")

        confirmed = self.client.post(
            "/api/produtos/importacao/confirmar",
            json={"batch_id": lote_id},
        )
        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.get_json()["quantidade"], 1)
        self.assertEqual(
            self.client.post(
                "/api/produtos/importacao/confirmar",
                json={"batch_id": lote_id},
            ).status_code,
            409,
        )
        with self.app.app_context():
            produto = db.session.query(Registrar_produto).one()
            self.assertEqual(produto.id_usuario, 1)
            self.assertEqual(produto.url_imagem_produto, "https://res.cloudinary.com/demo/produto.jpg")
            self.assertEqual(produto.preco_produto, "1100")
            self.assertEqual(produto.quantidade_estoque, 4)

    @patch("routes.api_importar_produtos_pdf.socketio.emit")
    @patch(
        "routes.api_importar_produtos_pdf.find_and_upload_product_image",
        return_value={
            "url": "https://images.example.test/produto.jpg",
            "public_id": None,
            "source_url": "https://loja.example.test/produto",
            "creator": "Loja",
        },
    )
    @patch(
        "routes.api_importar_produtos_pdf._extract_and_enrich_products",
        return_value=[{
            "nome": "Produto sem upload",
            "descricao": "Descrição curta",
            "tipo": "Geral",
            "preco_original": "1000",
            "preco": "1100",
            "quantidade_estoque": 1,
            "detalhes": "",
        }],
    )
    def test_preview_and_confirmation_keep_direct_image_url_when_cloudinary_fails(
        self, _extract, _find_and_upload_image, _emit
    ):
        self.authenticate()

        preview = self.prepare_preview()

        self.assertEqual(preview.status_code, 200)
        self.assertEqual(
            preview.get_json()["produtos"][0]["imagem"],
            "https://images.example.test/produto.jpg",
        )
        response = self.client.post(
            "/api/produtos/importacao/confirmar",
            json={"batch_id": preview.get_json()["batch_id"]},
        )

        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            product = db.session.query(Registrar_produto).one()
            self.assertEqual(
                product.url_imagem_produto,
                "https://images.example.test/produto.jpg",
            )
            self.assertEqual(product.preco_produto, "1100")
            self.assertEqual(product.quantidade_estoque, 1)

    @patch("routes.api_importar_produtos_pdf.cloudinary.uploader.destroy")
    @patch(
        "routes.api_importar_produtos_pdf.find_and_upload_product_image",
        return_value={
            "url": "https://res.cloudinary.com/demo/produto.jpg",
            "public_id": "produto-cancelado",
            "image_url": "https://images.example.test/produto.jpg",
            "source_url": None,
            "creator": None,
        },
    )
    @patch(
        "routes.api_importar_produtos_pdf._extract_and_enrich_products",
        return_value=[{
            "nome": "Camisa azul",
            "descricao": "Camisa de algodão",
            "tipo": "Moda",
            "preco_original": "1000",
            "preco": "1100",
            "quantidade_estoque": None,
            "detalhes": "",
        }],
    )
    def test_cancel_removes_temporary_image_without_registering_product(
        self, _extract, _find_and_upload_image, destroy_image
    ):
        self.authenticate()
        preview = self.prepare_preview()
        lote_id = preview.get_json()["batch_id"]

        canceled = self.client.post(
            "/api/produtos/importacao/cancelar",
            json={"batch_id": lote_id},
        )

        self.assertEqual(canceled.status_code, 200)
        destroy_image.assert_called_once_with("produto-cancelado", resource_type="image")
        with self.app.app_context():
            self.assertEqual(db.session.query(Registrar_produto).count(), 0)
            self.assertEqual(db.session.get(ImportacaoProdutos, lote_id).estado, "cancelado")

    def test_import_registers_every_product_beyond_thirty(self):
        produtos = [{
            "nome": f"Produto {indice}",
            "descricao": f"Descrição do produto {indice}",
            "tipo": "Geral",
            "preco_original": "100",
            "preco": "110",
            "quantidade_estoque": indice,
            "detalhes": "",
        } for indice in range(35)]

        def find_and_upload_image(_api_key, produto):
            image_name = f"{produto['nome']}.jpg"
            return {
                "url": f"https://res.cloudinary.com/demo/{image_name}",
                "public_id": image_name,
                "image_url": f"https://images.example.test/{image_name}",
                "source_url": None,
                "creator": None,
            }

        self.authenticate()
        with (
            patch("routes.api_importar_produtos_pdf._extract_and_enrich_products", return_value=produtos),
            patch("routes.api_importar_produtos_pdf.find_and_upload_product_image", side_effect=find_and_upload_image),
            patch("routes.api_importar_produtos_pdf.socketio.emit") as emit_product_registered,
        ):
            preview = self.prepare_preview()
            self.assertEqual(preview.status_code, 200)
            self.assertEqual(len(preview.get_json()["produtos"]), 35)
            lote_id = preview.get_json()["batch_id"]
            confirmed = self.client.post(
                "/api/produtos/importacao/confirmar",
                json={"batch_id": lote_id},
            )

        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.get_json()["quantidade"], 35)
        emit_product_registered.assert_called_once_with(
            "produto_registrado",
            {
                "id_usuario": 1,
                "quantidade": 35,
                "origem": "importacao_pdf",
            },
            namespace="/",
        )
        with self.app.app_context():
            self.assertEqual(db.session.query(Registrar_produto).count(), 35)


if __name__ == "__main__":
    unittest.main()
