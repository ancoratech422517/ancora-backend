import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask
from sqlalchemy import create_engine, inspect
from alembic.migration import MigrationContext
from alembic.operations import Operations

from models.database import (
    Amigo,
    MenssagemReacao,
    Menssagens,
    Turma_Aula,
    Usuario,
    db,
)
from routes.websocket import socketio
import routes.websocket_entrar_na_sala
from routes.websocket_reagir_menssagem import reagir_menssagem
from routes.websocket_buscar_menssagens import buscar_menssagens
from service.message_reactions import obter_reacoes_mensagens


MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "2a7c9e4b1d60_add_message_reactions.py"
)
MIGRATION_SPEC = importlib.util.spec_from_file_location(
    "message_reactions_migration",
    MIGRATION_PATH,
)
message_reactions_migration = importlib.util.module_from_spec(MIGRATION_SPEC)
MIGRATION_SPEC.loader.exec_module(message_reactions_migration)


class MessageReactionTests(unittest.TestCase):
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
                    codigo_convite=f"REACTION{user_id}",
                )
                for user_id in (1, 2, 3)
            ])
            db.session.add_all([
                Amigo(
                    id_usuario=1,
                    id_amigo=2,
                    nossa_sala="friend-room",
                    foto_amigo="none",
                ),
                Amigo(
                    id_usuario=2,
                    id_amigo=1,
                    nossa_sala="friend-room",
                    foto_amigo="none",
                ),
                Menssagens(
                    id=1,
                    id_remitente=1,
                    id_destinatario=2,
                    nome_remitente="Pessoa 1",
                    nome_destinatario="Pessoa 2",
                    nossa_sala="friend-room",
                    menssagem="Mensagem minha",
                    data_envio="12:00",
                ),
                Menssagens(
                    id=2,
                    id_remitente=2,
                    id_destinatario=1,
                    nome_remitente="Pessoa 2",
                    nome_destinatario="Pessoa 1",
                    nossa_sala="friend-room",
                    menssagem="Mensagem do amigo",
                    data_envio="12:01",
                ),
                Menssagens(
                    id=3,
                    id_remitente=1,
                    id_destinatario=2,
                    nome_remitente="Pessoa 1",
                    nome_destinatario="Turma",
                    nossa_sala="class-room",
                    menssagem="Mensagem da turma",
                    data_envio="12:02",
                ),
            ])
            db.session.add_all([
                Turma_Aula(
                    id_admin_Turma=1,
                    nome_Turma="Turma de teste",
                    tipo_usuario_Turma="admin",
                    id_aluno_Turma="1",
                    sala_Turma="class-room",
                ),
                Turma_Aula(
                    id_admin_Turma=1,
                    nome_Turma="Turma de teste",
                    tipo_usuario_Turma="aluno",
                    id_aluno_Turma="2",
                    sala_Turma="class-room",
                ),
            ])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def _react(self, user_id, message_id, emoji, room="friend-room"):
        with self.app.app_context(), patch(
            "routes.websocket_reagir_menssagem.get_user_id_from_cookie",
            return_value=str(user_id),
        ), patch(
            "routes.websocket_reagir_menssagem.emit"
        ) as emit, patch(
            "routes.websocket_reagir_menssagem.invalidate_chat_history"
        ):
            result = reagir_menssagem({
                "id_mensagem": message_id,
                "nossa_sala": room,
                "emoji": emoji,
            })
        return result, emit

    def _get_reactions(self, message_ids):
        with self.app.app_context():
            return obter_reacoes_mensagens(message_ids)

    def test_users_can_react_to_either_message_toggle_and_replace_reactions(self):
        own_result, _ = self._react(1, 1, "❤️")
        friend_result, _ = self._react(1, 2, "👍")
        self.assertTrue(own_result["ok"])
        self.assertTrue(friend_result["ok"])

        self._react(2, 1, "❤️")
        self.assertEqual(
            self._get_reactions([1])[1],
            [{"emoji": "❤️", "count": 2, "user_ids": [1, 2]}],
        )

        changed, _ = self._react(1, 1, "👍")
        self.assertTrue(changed["ok"])
        self.assertCountEqual(
            self._get_reactions([1])[1],
            [
                {"emoji": "❤️", "count": 1, "user_ids": [2]},
                {"emoji": "👍", "count": 1, "user_ids": [1]},
            ],
        )

        removed, _ = self._react(1, 1, "👍")
        self.assertTrue(removed["ok"])
        self.assertEqual(
            self._get_reactions([1])[1],
            [{"emoji": "❤️", "count": 1, "user_ids": [2]}],
        )

    def test_reaction_requires_chat_membership_and_an_allowed_emoji(self):
        outsider, _ = self._react(3, 1, "👍")
        invalid_emoji, _ = self._react(1, 1, "not-an-emoji")
        wrong_room, _ = self._react(1, 1, "👍", room="another-room")

        self.assertFalse(outsider["ok"])
        self.assertFalse(invalid_emoji["ok"])
        self.assertFalse(wrong_room["ok"])
        with self.app.app_context():
            self.assertEqual(MenssagemReacao.query.count(), 0)

    def test_class_member_can_react_to_a_group_message(self):
        result, _ = self._react(2, 3, "😂", room="class-room")

        self.assertTrue(result["ok"])
        self.assertEqual(result["reacoes"][0]["emoji"], "😂")

    def test_reaction_accepts_emojis_from_the_full_picker(self):
        result, _ = self._react(1, 1, "🥳")

        self.assertTrue(result["ok"])
        self.assertEqual(result["reacoes"][0]["emoji"], "🥳")

    def test_socket_event_persists_and_broadcasts_reaction(self):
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
            client = socketio.test_client(self.app, auth={"token": "1"})
            try:
                self.assertTrue(client.is_connected())
                self.assertEqual(
                    client.emit(
                        "Entrar_na_sala",
                        {"nossa_sala": "friend-room"},
                        callback=True,
                    ),
                    {"ok": True},
                )
                client.get_received()

                response = client.emit(
                    "reagir_menssagem",
                    {
                        "id_mensagem": 1,
                        "nossa_sala": "friend-room",
                        "emoji": "👍",
                    },
                    callback=True,
                )
                self.assertTrue(response["ok"])
                self.assertTrue(any(
                    event["name"] == "reacao_mensagem_atualizada"
                    for event in client.get_received()
                ))
                with self.app.app_context():
                    self.assertEqual(
                        MenssagemReacao.query.filter_by(
                            mensagem_id=1,
                            usuario_id=1,
                            emoji="👍",
                        ).count(),
                        1,
                    )
            finally:
                client.disconnect()

    def test_chat_history_includes_persisted_reactions(self):
        with self.app.app_context():
            db.session.add(MenssagemReacao(
                mensagem_id=1,
                usuario_id=2,
                emoji="❤️",
            ))
            db.session.commit()

            with patch(
                "routes.websocket_buscar_menssagens.get_user_id_from_cookie",
                return_value="1",
            ), patch(
                "routes.websocket_buscar_menssagens.request",
                SimpleNamespace(sid="socket-1"),
            ), patch(
                "routes.websocket_buscar_menssagens.get_chat_history",
                return_value=None,
            ), patch(
                "routes.websocket_buscar_menssagens.set_chat_history"
            ), patch(
                "routes.websocket_buscar_menssagens.emit"
            ) as emit:
                buscar_menssagens({"nossa_sala": "friend-room"})

        history = next(
            call.args[1]
            for call in emit.call_args_list
            if call.args[0] == "minhas_menssagens"
        )
        self.assertEqual(
            history[0]["reacoes"],
            [{"emoji": "❤️", "count": 1, "user_ids": [2]}],
        )

    def test_migration_creates_and_drops_reaction_table(self):
        engine = create_engine("sqlite://")
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE usuarios (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql("CREATE TABLE menssagens (id INTEGER PRIMARY KEY)")
            with Operations.context(MigrationContext.configure(connection)):
                message_reactions_migration.upgrade()

            inspector = inspect(connection)
            self.assertIn(
                "menssagem_reacoes",
                inspector.get_table_names(),
            )
            unique_constraints = inspector.get_unique_constraints("menssagem_reacoes")
            self.assertTrue(any(
                constraint["column_names"] == ["mensagem_id", "usuario_id"]
                for constraint in unique_constraints
            ))

            with Operations.context(MigrationContext.configure(connection)):
                message_reactions_migration.downgrade()
            self.assertNotIn(
                "menssagem_reacoes",
                inspect(connection).get_table_names(),
            )
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
