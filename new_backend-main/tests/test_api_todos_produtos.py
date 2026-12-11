import unittest

from flask import Flask, g, request

from models.database import Registrar_produto, Usuario, db
from routes.api_todos_produtos import Todos_produtos


class TodosProdutosPaginationTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            TESTING=True,
        )
        db.init_app(self.app)
        self.app.register_blueprint(Todos_produtos)

        @self.app.before_request
        def set_test_principal():
            g.principal = {"sub": request.headers.get("X-Test-User-ID", "1")}

        with self.app.app_context():
            db.create_all()
            vendedor = Usuario(
                nome="Vendedor de teste",
                telefone="244900000001",
                senha_hash="hash-de-teste",
                email="vendedor@example.test",
                data_nascimento="1990-01-01",
                codigo_convite="TESTPAGINATION01",
            )
            db.session.add(vendedor)
            db.session.flush()
            db.session.add_all([
                Registrar_produto(
                    nome_produto=f"Produto {index}",
                    descricao_produto="Descrição",
                    tipo_produto="Geral",
                    preco_produto="100",
                    url_imagem_produto="none",
                    nome_vendedor=vendedor.nome,
                    id_usuario=vendedor.id,
                )
                for index in range(105)
            ])
            db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_keyset_pages_return_every_product_without_duplicates(self):
        produtos = []
        cursor = None
        while True:
            query = "?limit=40"
            if cursor is not None:
                query += f"&cursor={cursor}"
            response = self.client.get(f"/buscar_todos_produtos/1{query}")
            self.assertEqual(response.status_code, 200)

            page = response.get_json()
            produtos.extend(page["produtos"])
            self.assertEqual(page["total"], 105)
            self.assertEqual(
                page["categorias"],
                [{"tipo_produto": "Geral", "quantidade": 105}],
            )
            self.assertLessEqual(len(page["produtos"]), 40)
            if not page["has_more"]:
                self.assertIsNone(page["next_cursor"])
                break
            cursor = page["next_cursor"]

        product_ids = [product["id"] for product in produtos]
        self.assertEqual(len(product_ids), 105)
        self.assertEqual(len(set(product_ids)), 105)
        self.assertEqual(product_ids, sorted(product_ids, reverse=True))

    def test_legacy_request_still_returns_a_list(self):
        response = self.client.get("/buscar_todos_produtos/1")

        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.get_json(), list)
        self.assertEqual(len(response.get_json()), 105)

    def test_rejects_page_sizes_above_the_server_cap(self):
        response = self.client.get("/buscar_todos_produtos/1?limit=101")

        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
