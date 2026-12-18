import unittest
from types import SimpleNamespace
from unittest.mock import ANY, patch

from flask import Flask

from models.database import Amigo, Amizade, Menssagens, Registrar_produto, Usuario, db
from routes.websocket import socketio
from routes.websocket_aceitar_pedido_amizade import Aceitar_pedido_amizade
from routes.websoket_conectUser import (
    enviar_pedido_de_amizade,
    iniciar_conversa_produto,
)
from service.api_meus_amigos_service import Meus_amigos


class FriendRequestSocketDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            TESTING=True,
        )
        db.init_app(self.app)
        socketio.init_app(self.app, message_queue=None)
        with self.app.app_context():
            db.create_all()
            db.session.add_all([
                Usuario(
                    id=user_id,
                    nome=f"Pessoa {user_id}",
                    telefone=str(user_id),
                    senha_hash="hash",
                    email=f"pessoa{user_id}@example.test",
                    data_nascimento="1990-01-01",
                    codigo_convite=f"SOCKET{user_id}",
                )
                for user_id in (1, 2)
            ])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_authenticated_sender_request_is_delivered_to_recipient_room(self):
        class TestTokenManager:
            def verify(self, token):
                return {
                    "sub": token,
                    "token_type": "access",
                    "roles": ["user"],
                    "exp": 4102444800,
                }

        with patch(
            "routes.websoket_conectUser.access_token_manager",
            return_value=TestTokenManager(),
        ), patch("routes.websoket_conectUser.record_security_event"):
            recipient = socketio.test_client(
                self.app,
                auth={"token": "2"},
            )
            sender = socketio.test_client(
                self.app,
                auth={"token": "1"},
            )
            try:
                self.assertTrue(sender.is_connected())
                self.assertTrue(recipient.is_connected())
                sender.get_received()
                recipient.get_received()
                self.assertEqual(
                    sender.emit("autenticar", callback=True),
                    {"ok": True, "usuario_id": "1"},
                )

                sender.emit("enviar_pedido_de_amizade", {"id_destinatario": 2})

                recipient_events = recipient.get_received()
                notification = next(
                    event for event in recipient_events
                    if event["name"] == "receber_notificacao"
                )
                self.assertEqual(
                    notification["args"][0]["tipo_notificacao"],
                    "pedido_amizade",
                )
                self.assertEqual(notification["args"][0]["de_id"], 1)
                self.assertTrue(any(
                    event["name"] == "sucesso_operacao"
                    for event in sender.get_received()
                ))
            finally:
                sender.disconnect()
                recipient.disconnect()


class FriendshipAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
        )
        db.init_app(self.app)
        with self.app.app_context():
            db.create_all()
            db.session.add_all([
                Usuario(
                    nome="Pessoa que enviou",
                    telefone="100",
                    senha_hash="hash",
                    email="remetente@example.test",
                    data_nascimento="1990-01-01",
                    codigo_convite="TEST100",
                ),
                Usuario(
                    nome="Pessoa que aceitou",
                    telefone="200",
                    senha_hash="hash",
                    email="destinatario@example.test",
                    data_nascimento="1990-01-01",
                    codigo_convite="TEST200",
                ),
            ])
            db.session.add(Amigo(
                id_usuario=1,
                id_amigo=2,
                foto_amigo="none",
                nossa_sala="sala_1_2",
            ))
            db.session.add(Amizade(
                remetente_id=1,
                destinatario_id=2,
                tipo_notificacao="pedido_amizade",
                status="pendente",
            ))
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_acceptance_creates_missing_direction_for_accepting_user(self):
        payload = {
            "ID_destinatario": 1,
            "ID_remitente": 1,
            "nome_remitente": "Pessoa que aceitou",
            "foto_remitente": "foto-2",
            "foto_destinatario": "foto-1",
        }

        with self.app.app_context(), patch(
            "routes.websocket_aceitar_pedido_amizade.emit"
        ), patch(
            "routes.websocket_aceitar_pedido_amizade.get_user_id_from_cookie",
            return_value="2",
        ):
            Aceitar_pedido_amizade(payload)

            amigos = Meus_amigos.Listar_todos_meus_amigos(2)

            self.assertEqual([amigo["id_amigo"] for amigo in amigos], [1])
            self.assertEqual(
                Amigo.query.filter_by(id_usuario=1, id_amigo=2).count(),
                1,
            )
            self.assertEqual(
                Amigo.query.filter_by(id_usuario=2, id_amigo=1).count(),
                1,
            )
            self.assertEqual(
                Amizade.query.filter_by(
                    remetente_id=1,
                    destinatario_id=2,
                    tipo_notificacao="pedido_amizade",
                ).count(),
                0,
            )

    def test_friend_list_keeps_latest_persisted_conversation_first(self):
        with self.app.app_context():
            amigo_novo = Usuario(
                id=3,
                nome="Pessoa 3",
                telefone="300",
                senha_hash="hash",
                email="pessoa3@example.test",
                data_nascimento="1990-01-01",
                codigo_convite="TEST300",
            )
            db.session.add(amigo_novo)
            db.session.add(Amigo(
                id_usuario=1,
                id_amigo=3,
                foto_amigo="none",
                nossa_sala="sala_1_3",
            ))
            db.session.add_all([
                Menssagens(
                    id_remitente=2,
                    id_destinatario=1,
                    nome_remitente="Pessoa 2",
                    nome_destinatario="Pessoa 1",
                    nossa_sala="sala_1_2",
                    menssagem="Conversa anterior",
                    data_envio="23:59",
                ),
                Menssagens(
                    id_remitente=3,
                    id_destinatario=1,
                    nome_remitente="Pessoa 3",
                    nome_destinatario="Pessoa 1",
                    nossa_sala="sala_1_3",
                    menssagem="Conversa mais recente",
                    data_envio="00:01",
                ),
            ])
            db.session.commit()

            amigos = Meus_amigos.Listar_todos_meus_amigos(1)

            self.assertEqual([amigo["id_amigo"] for amigo in amigos], [3, 2])
            self.assertGreater(
                amigos[0]["ultima_menssagem_id"],
                amigos[1]["ultima_menssagem_id"],
            )

    def test_friend_request_reaches_recipient_when_push_delivery_fails(self):
        with self.app.app_context():
            Amigo.query.delete()
            Amizade.query.delete()

            with patch(
                "routes.websoket_conectUser.get_user_id_from_cookie",
                return_value="1",
            ), patch(
                "routes.websoket_conectUser.request",
                SimpleNamespace(sid="sender-socket"),
            ), patch(
                "routes.websoket_conectUser.emit"
            ) as emit, patch(
                "routes.websoket_conectUser.enviar_notificacao_pushy",
                side_effect=RuntimeError("push provider unavailable"),
            ):
                enviar_pedido_de_amizade({"id_destinatario": 2})

            self.assertEqual(
                Amizade.query.filter_by(
                    remetente_id=1,
                    destinatario_id=2,
                    tipo_notificacao="pedido_amizade",
                    status="pendente",
                ).count(),
                1,
            )
            emit.assert_any_call(
                "receber_notificacao",
                ANY,
                room="2",
            )

    def test_accepting_product_contact_enqueues_product_card_from_buyer(self):
        with self.app.app_context():
            product = Registrar_produto(
                nome_produto="Produto de teste",
                descricao_produto="Descrição breve",
                tipo_produto="Categoria",
                preco_produto="1500",
                url_imagem_produto="https://images.example.test/product.jpg",
                nome_vendedor="Pessoa que aceitou",
                id_usuario=2,
            )
            db.session.add(product)
            db.session.flush()
            pedido = Amizade.query.filter_by(
                remetente_id=1,
                destinatario_id=2,
                tipo_notificacao="pedido_amizade",
            ).first()
            pedido.id_produto = str(product.id)
            db.session.commit()

            payload = {
                "ID_destinatario": 1,
                "ID_remitente": 1,
                "nome_remitente": "Pessoa que aceitou",
                "foto_remitente": "foto-2",
                "foto_destinatario": "foto-1",
            }

            with patch(
                "routes.websocket_aceitar_pedido_amizade.emit"
            ), patch(
                "routes.websocket_aceitar_pedido_amizade.get_user_id_from_cookie",
                return_value="2",
            ), patch(
                "routes.websocket_aceitar_pedido_amizade.enqueue_product_card_message"
            ) as enqueue:
                Aceitar_pedido_amizade(payload)

            enqueue.assert_called_once_with(
                product,
                db.session.get(Usuario, 1),
                db.session.get(Usuario, 2),
                "sala_1_2",
            )

    def test_existing_friend_receives_product_card_in_their_chat(self):
        with self.app.app_context():
            product = Registrar_produto(
                nome_produto="Produto de teste",
                descricao_produto="Descrição breve",
                tipo_produto="Categoria",
                preco_produto="1500",
                url_imagem_produto="product.jpg",
                nome_vendedor="Pessoa que aceitou",
                id_usuario=2,
            )
            db.session.add(product)
            db.session.commit()

            with patch(
                "routes.websoket_conectUser.get_user_id_from_cookie",
                return_value="1",
            ), patch(
                "routes.websoket_conectUser.enqueue_product_card_message"
            ) as enqueue:
                enqueue.return_value = {
                    "client_message_id": "product-message-1",
                    "menssagem": '{"mimeType":"product/card"}',
                    "message_id": None,
                }
                response = iniciar_conversa_produto({"id_produto": product.id})

            self.assertEqual(response["status"], "sent")
            self.assertEqual(response["nossa_sala"], "sala_1_2")
            self.assertEqual(
                response["mensagem"]["client_message_id"],
                "product-message-1",
            )
            enqueue.assert_called_once_with(
                product,
                db.session.get(Usuario, 1),
                db.session.get(Usuario, 2),
                "sala_1_2",
            )

    def test_non_friend_product_contact_attaches_product_to_friend_request(self):
        with self.app.app_context():
            Amigo.query.delete()
            product = Registrar_produto(
                nome_produto="Produto de teste",
                descricao_produto="Descrição breve",
                tipo_produto="Categoria",
                preco_produto="1500",
                url_imagem_produto="product.jpg",
                nome_vendedor="Pessoa que aceitou",
                id_usuario=2,
            )
            db.session.add(product)
            db.session.commit()

            with patch(
                "routes.websoket_conectUser.get_user_id_from_cookie",
                return_value="1",
            ), patch(
                "routes.websoket_conectUser.emit"
            ), patch(
                "routes.websoket_conectUser.enviar_notificacao_pushy"
            ):
                response = iniciar_conversa_produto({"id_produto": product.id})

            pedido = Amizade.query.filter_by(
                remetente_id=1,
                destinatario_id=2,
                tipo_notificacao="pedido_amizade",
            ).first()
            self.assertEqual(response["status"], "request_pending")
            self.assertEqual(pedido.id_produto, str(product.id))


if __name__ == "__main__":
    unittest.main()
