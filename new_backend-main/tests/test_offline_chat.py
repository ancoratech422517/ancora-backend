import importlib.util
import unittest
from unittest.mock import patch
from pathlib import Path

from flask import Flask
from sqlalchemy import create_engine, inspect
from alembic.migration import MigrationContext
from alembic.operations import Operations

from models.database import Amigo, Menssagens, Turma_Aula, Usuario, db
from routes.websocket_enviar_menssagem import enviar_menssagem_na_sala
from service.chat_message_queue import (
    ChatQueueUnavailable,
    enfileirar_mensagem_chat,
    persistir_mensagem_chat,
)

MIGRATION_PATH = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "47b19d2a6f03_add_client_message_id.py"
MIGRATION_SPEC = importlib.util.spec_from_file_location("offline_chat_migration", MIGRATION_PATH)
add_client_message_id = importlib.util.module_from_spec(MIGRATION_SPEC)
MIGRATION_SPEC.loader.exec_module(add_client_message_id)


class OfflineChatTests(unittest.TestCase):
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
                    nome="Remetente",
                    telefone="100",
                    senha_hash="hash",
                    email="remetente@example.test",
                    data_nascimento="1990-01-01",
                    codigo_convite="remetente",
                ),
                Usuario(
                    nome="Destinatário",
                    telefone="200",
                    senha_hash="hash",
                    email="destinatario@example.test",
                    data_nascimento="1990-01-01",
                    codigo_convite="destinatario",
                ),
                Usuario(
                    nome="Utilizador externo",
                    telefone="300",
                    senha_hash="hash",
                    email="externo@example.test",
                    data_nascimento="1990-01-01",
                    codigo_convite="externo",
                ),
            ])
            db.session.add(Amigo(
                id_usuario=1,
                id_amigo=2,
                nossa_sala="room-1",
            ))
            db.session.add_all([
                Turma_Aula(
                    id_admin_Turma=1,
                    nome_Turma="Turma de teste",
                    tipo_usuario_Turma="admin",
                    id_aluno_Turma="1",
                    sala_Turma="turma-room",
                ),
                Turma_Aula(
                    id_admin_Turma=1,
                    nome_Turma="Turma de teste",
                    tipo_usuario_Turma="aluno",
                    id_aluno_Turma="2",
                    sala_Turma="turma-room",
                ),
            ])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_replayed_client_message_id_persists_only_one_message(self):
        ordem_de_entrega = []
        payload = {
            "client_message_id": "offline-client-message-1",
            "nossa_sala": "room-1",
            "id_remitente": 2,
            "id_amigo": 2,
            "nome_remitente": "Remetente",
            "nome_amigo": "Destinatário",
            "menssagem": "Mensagem criada offline",
        }
        with self.app.app_context(), \
             patch(
                 "routes.websocket_enviar_menssagem.emit",
                 side_effect=lambda *args, **kwargs: ordem_de_entrega.append(
                     ("entrega", kwargs.get("room"))
                 ),
             ) as emit_message, \
             patch(
                 "routes.websocket_enviar_menssagem.enfileirar_mensagem_chat",
                 side_effect=lambda _: (
                     ordem_de_entrega.append(("redis", None)) or None
                 ),
             ) as enqueue, \
             patch("service.chat_message_queue.get_redis", return_value=_FakeRedis()), \
             patch("service.chat_message_queue.invalidate_chat_history"), \
             patch("service.chat_message_queue.socketio.emit"), \
             patch(
                 "routes.websocket_enviar_menssagem.get_user_id_from_cookie",
                 return_value="1",
             ):
            queued = enviar_menssagem_na_sala(payload)

            self.assertTrue(queued["success"])
            self.assertTrue(queued["queued"])
            self.assertEqual(Menssagens.query.count(), 0)
            enqueue.assert_called_once()
            emit_message.assert_called_once()
            self.assertEqual(
                [etapa[0] for etapa in ordem_de_entrega],
                ["entrega", "redis"],
            )
            evento, mensagem_enviada = emit_message.call_args.args
            self.assertEqual(evento, "receber_menssagem")
            self.assertEqual(emit_message.call_args.kwargs["room"], "2")
            self.assertTrue(mensagem_enviada["pending_persistence"])
            self.assertEqual(mensagem_enviada["deliveryState"], "pending")
            self.assertEqual(
                mensagem_enviada["id"],
                f"pending:{queued['client_message_id']}",
            )
            persisted_payload = {
                "client_message_id": queued["client_message_id"],
                "nossa_sala": "room-1",
                "menssagem": "Mensagem criada offline",
                "id_remitente": 1,
                "nome_remitente": "Remetente",
                "id_destinatario": 2,
                "nome_destinatario": "Destinatário",
                "data_envio": "12:00",
                "lida": False,
                "tipo": "texto",
                "reply_to_id": None,
                "reply_to_menssagem": None,
                "reply_to_nome": None,
            }
            first = persistir_mensagem_chat(persisted_payload)
            replay = persistir_mensagem_chat(persisted_payload)

            self.assertEqual(first["id"], replay["id"])
            stored_message = db.session.get(Menssagens, first["id"])
            self.assertEqual(stored_message.id_remitente, 1)
            self.assertEqual(
                Menssagens.query.filter_by(
                    client_message_id=queued["client_message_id"]
                ).count(),
                1,
            )

    def test_migration_adds_unique_client_message_id_index(self):
        engine = create_engine("sqlite://")
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE menssagens (id INTEGER PRIMARY KEY)")
            with Operations.context(MigrationContext.configure(connection)):
                add_client_message_id.upgrade()

            columns = {column["name"] for column in inspect(connection).get_columns("menssagens")}
            indexes = {index["name"]: index for index in inspect(connection).get_indexes("menssagens")}
            self.assertIn("client_message_id", columns)
            self.assertTrue(indexes["ix_menssagens_client_message_id"]["unique"])
        engine.dispose()

    def test_queue_rejects_message_when_redis_is_unavailable(self):
        with patch("service.chat_message_queue.get_redis", return_value=None):
            with self.assertRaises(ChatQueueUnavailable):
                enfileirar_mensagem_chat({"client_message_id": "unavailable"})

    def test_group_message_is_broadcast_to_the_turma_room(self):
        payload = {
            "client_message_id": "group-client-message-1",
            "nossa_sala": "turma-room",
            "id_amigo": 2,
            "nome_amigo": "Turma de teste",
            "id_remitente": 2,
            "nome_remitente": "Destinatário",
            "menssagem": "Mensagem para a turma",
        }
        with self.app.app_context(), \
             patch(
                 "routes.websocket_enviar_menssagem.emit"
             ) as emit_message, \
             patch(
                 "routes.websocket_enviar_menssagem.enfileirar_mensagem_chat",
                 return_value=None,
             ) as enqueue, \
             patch(
                 "routes.websocket_enviar_menssagem.get_user_id_from_cookie",
                 return_value="2",
             ):
            result = enviar_menssagem_na_sala(payload)

        self.assertTrue(result["success"])
        self.assertTrue(result["queued"])
        enqueue.assert_called_once()
        emit_message.assert_called_once()
        self.assertEqual(emit_message.call_args.kwargs["room"], "turma-room")
        mensagem_enviada = emit_message.call_args.args[1]
        self.assertEqual(mensagem_enviada["id_remitente"], 2)
        self.assertEqual(mensagem_enviada["id_destinatario"], 1)
        self.assertEqual(mensagem_enviada["nome_destinatario"], "Turma de teste")

    def test_non_member_cannot_send_to_turma_room(self):
        payload = {
            "client_message_id": "group-client-message-outsider",
            "nossa_sala": "turma-room",
            "id_amigo": 1,
            "nome_amigo": "Turma de teste",
            "menssagem": "Mensagem não autorizada",
        }
        with self.app.app_context(), \
             patch(
                 "routes.websocket_enviar_menssagem.emit"
             ) as emit_message, \
             patch(
                 "routes.websocket_enviar_menssagem.enfileirar_mensagem_chat"
             ) as enqueue, \
             patch(
                 "routes.websocket_enviar_menssagem.get_user_id_from_cookie",
                 return_value="3",
             ):
            result = enviar_menssagem_na_sala(payload)

        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Sem acesso a esta conversa")
        enqueue.assert_not_called()
        emit_message.assert_not_called()


class _FakeRedis:
    def __init__(self):
        self.values = {}

    def setex(self, key, ttl, value):
        self.values[key] = value

    def delete(self, key):
        self.values.pop(key, None)
