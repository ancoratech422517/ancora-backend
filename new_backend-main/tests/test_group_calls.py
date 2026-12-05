import unittest
from unittest.mock import patch
from uuid import uuid4

from flask import Flask, g, request

from models.database import Turma_Aula, Usuario, db
from routes import api_ancora_live
from routes import websocket_chamada_grupo


class GroupCallTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            TESTING=True,
        )
        db.init_app(self.app)
        self.app.register_blueprint(api_ancora_live.Ancora_Live)

        @self.app.before_request
        def set_test_principal():
            g.principal = {"sub": request.headers.get("X-Test-User", "2")}

        with self.app.app_context():
            db.create_all()
            db.session.add_all([
                Usuario(
                    id=user_id,
                    nome=f"Utilizador {user_id}",
                    telefone=str(user_id),
                    senha_hash="hash",
                    email=f"user{user_id}@example.test",
                    data_nascimento="1990-01-01",
                    codigo_convite=f"user-{user_id}",
                )
                for user_id in range(1, 5)
            ])
            db.session.flush()
            db.session.add_all([
                Turma_Aula(
                    id_admin_Turma=1,
                    nome_Turma="Turma de teste",
                    tipo_usuario_Turma="admin",
                    id_aluno_Turma=str(user_id),
                    sala_Turma="turma-room",
                )
                for user_id in (1, 2, 3)
            ])
            db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_group_call_invites_only_members_other_than_the_caller(self):
        call_id = str(uuid4())
        data = {
            "call_id": call_id,
            "room_name": f"group-call-{call_id}",
            "group_room": "turma-room",
            "call_type": "video",
        }
        with self.app.app_context(), \
                patch.object(websocket_chamada_grupo, "get_user_id_from_cookie", return_value=2), \
                patch.dict(websocket_chamada_grupo.usuarios_online, {
                    "1": "sid-1",
                    "3": "sid-3",
                }, clear=True), \
                patch.object(websocket_chamada_grupo.socketio, "emit") as emit:
            result = websocket_chamada_grupo.chamada_voz_grupo_iniciar(data)

        self.assertTrue(result["ok"])
        self.assertEqual(result["online_recipients"], 2)
        notified_users = {
            call.kwargs["room"]
            for call in emit.call_args_list
            if call.args[0] == "chamada_voz_grupo_recebida"
        }
        self.assertEqual(notified_users, {"1", "3"})
        self.assertTrue(all(
            call.args[1]["call_scope"] == "group"
            and call.args[1]["call_type"] == "video"
            for call in emit.call_args_list
        ))

    def test_non_member_cannot_start_a_group_call(self):
        call_id = str(uuid4())
        data = {
            "call_id": call_id,
            "room_name": f"group-call-{call_id}",
            "group_room": "turma-room",
            "call_type": "voice",
        }
        with self.app.app_context(), \
                patch.object(websocket_chamada_grupo, "get_user_id_from_cookie", return_value=4), \
                patch.object(websocket_chamada_grupo.socketio, "emit") as emit:
            result = websocket_chamada_grupo.chamada_voz_grupo_iniciar(data)

        self.assertFalse(result["ok"])
        emit.assert_not_called()

    def test_only_turma_members_can_get_a_group_call_token(self):
        call_id = str(uuid4())
        payload = {
            "callId": call_id,
            "roomName": f"group-call-{call_id}",
            "callMode": "group",
            "groupRoom": "turma-room",
            "callType": "video",
        }

        class FakeAccessToken:
            calls = []

            def __init__(self, api_key, api_secret):
                self.calls.append(("credentials", api_key, api_secret))

            def with_identity(self, identity):
                self.calls.append(("identity", identity))
                return self

            def with_name(self, name):
                self.calls.append(("name", name))
                return self

            def with_grants(self, grants):
                self.calls.append(("grants", grants))
                return self

            def to_jwt(self):
                self.calls.append(("to_jwt",))
                return "test-token"

        with patch.object(api_ancora_live, "_livekit_configured", return_value=True), \
                patch.object(api_ancora_live.api, "AccessToken", FakeAccessToken):
            member_response = self.client.post(
                "/api/livekit/call-token",
                json=payload,
                headers={"X-Test-User": "2"},
            )
            outsider_response = self.client.post(
                "/api/livekit/call-token",
                json=payload,
                headers={"X-Test-User": "4"},
            )

        self.assertEqual(member_response.status_code, 200)
        self.assertEqual(member_response.get_json()["token"], "test-token")
        self.assertEqual(outsider_response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
