import unittest

from flask import Flask

from models.database import Turma_Aula, Usuario, db
from service.chat_room_access import user_can_access_turma_chat_room


class ChatRoomAccessTests(unittest.TestCase):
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
                    nome=f"Utilizador {user_id}",
                    telefone=str(user_id),
                    senha_hash="hash",
                    email=f"user{user_id}@example.test",
                    data_nascimento="1990-01-01",
                    codigo_convite=f"user-{user_id}",
                )
                for user_id in range(1, 4)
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
                for user_id in (1, 2)
            ])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_only_turma_members_can_access_its_chat_room(self):
        with self.app.app_context():
            self.assertTrue(user_can_access_turma_chat_room(1, "turma-room"))
            self.assertTrue(user_can_access_turma_chat_room(2, "turma-room"))
            self.assertFalse(user_can_access_turma_chat_room(3, "turma-room"))
            self.assertFalse(user_can_access_turma_chat_room(2, "other-room"))


if __name__ == "__main__":
    unittest.main()
