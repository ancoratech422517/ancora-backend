import unittest

from flask import Flask, g

from models.database import Registrar_produto, Usuario, db
from routes.api_dashboard_loja import dashboard_loja


class DashboardLojaProductsTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            TESTING=True,
        )
        db.init_app(self.app)
        self.app.register_blueprint(dashboard_loja)
        self.app.before_request(self.set_authenticated_user)
        with self.app.app_context():
            db.create_all()
            store = Usuario(
                nome="Loja de teste",
                telefone="700",
                senha_hash="hash",
                email="loja@example.test",
                data_nascimento="1990-01-01",
                codigo_convite="STORETEST",
            )
            db.session.add(store)
            db.session.flush()
            db.session.add_all([
                Registrar_produto(
                    nome_produto=f"Produto {index}",
                    descricao_produto="Descrição",
                    tipo_produto="Categoria",
                    preco_produto="100",
                    url_imagem_produto="none",
                    nome_vendedor=store.nome,
                    id_usuario=store.id,
                )
                for index in range(60)
            ])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    @staticmethod
    def set_authenticated_user():
        g.principal = {"sub": "1"}

    def test_dashboard_returns_all_products_in_both_lists(self):
        response = self.app.test_client().get("/api/dashboard/loja")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["produtos"], 60)
        self.assertEqual(len(payload["produtos_detalhe"]), 60)
        self.assertEqual(len(payload["produtos_lista"]), 60)


if __name__ == "__main__":
    unittest.main()
