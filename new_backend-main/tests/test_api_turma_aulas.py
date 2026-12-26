import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask

from models.database import (
    Adicionar_Nova_Aula,
    AulaVideoAdoro,
    AulaVideoComentario,
    AulaVideoVisualizacao,
    Turma_Aula,
    Usuario,
    db,
)
from routes.api_adicionar_nova_aula import adicionar_nova_aula
from routes.api_buscar_video_turma import Buscar_Video_Turma
from routes.api_turma_aulas import turma_aulas_bp
from service.security_tokens import ACCESS_TOKEN_MANAGER_KEY, protect_private_routes
from tests.security_test_utils import configure_test_security


class TurmaAulasApiTests(unittest.TestCase):
    def setUp(self):
        self.audit_directory = tempfile.TemporaryDirectory()
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SECRET_KEY="turma-aulas-test-secret-with-at-least-32-bytes",
            TESTING=True,
        )
        configure_test_security(self.app, f"{self.audit_directory.name}/audit.jsonl")
        db.init_app(self.app)
        self.app.register_blueprint(adicionar_nova_aula)
        self.app.register_blueprint(Buscar_Video_Turma)
        self.app.register_blueprint(turma_aulas_bp)
        protect_private_routes(self.app)
        with self.app.app_context():
            db.create_all()
            db.session.add_all([
                Usuario(
                    id=user_id,
                    nome=name,
                    telefone=str(user_id),
                    senha_hash="hash",
                    email=f"user{user_id}@example.test",
                    data_nascimento="1990-01-01",
                    codigo_convite=f"invite-{user_id}",
                )
                for user_id, name in ((1, "Professora"), (2, "Aluno"), (3, "Visitante"))
            ])
            db.session.flush()
            db.session.add_all([
                Turma_Aula(
                    id_admin_Turma=1,
                    nome_Turma="Matematica",
                    tipo_usuario_Turma="admin",
                    id_aluno_Turma="1",
                    sala_Turma="room-1",
                ),
                Turma_Aula(
                    id_admin_Turma=1,
                    nome_Turma="Matematica",
                    tipo_usuario_Turma="aluno",
                    id_aluno_Turma="2",
                    sala_Turma="room-1",
                ),
            ])
            self.lesson = Adicionar_Nova_Aula(
                nome_Turma="Matematica",
                id_admin_Turma="1",
                tema_video="Aula inicial",
                video="https://res.cloudinary.com/test/video/upload/video_aulas/aula.mp4",
                numero_aula=1,
                modulo_aula="Fundamentos",
                descricao_aula="Descrição",
                objetivos_aula="Objetivo 1\nObjetivo 2",
                codigo_aula="console.log('Olá')",
                duracao_segundos=120,
            )
            db.session.add(self.lesson)
            db.session.commit()
            self.lesson_id = self.lesson.id
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
        self.audit_directory.cleanup()

    def authenticate(self, user_id):
        token = self.app.extensions[ACCESS_TOKEN_MANAGER_KEY].issue(
            str(user_id),
            roles=("user",),
            claims={"token_type": "access"},
        )
        self.client.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {token}"

    def test_member_can_record_views_like_and_comments(self):
        self.authenticate(2)
        base_url = f"/api/turma/aulas/{self.lesson_id}"

        self.assertEqual(self.client.post(f"{base_url}/visualizacoes").status_code, 200)
        self.assertEqual(self.client.post(f"{base_url}/visualizacoes").get_json()["views"], 1)

        like_url = f"{base_url}/adoro"
        self.assertEqual(
            self.client.put(like_url, json={"liked": True}).get_json(),
            {"liked": True, "likes": 1},
        )
        self.assertEqual(
            self.client.put(like_url, json={"liked": True}).get_json(),
            {"liked": True, "likes": 1},
        )
        self.assertEqual(
            self.client.put(like_url, json={"liked": False}).get_json(),
            {"liked": False, "likes": 0},
        )

        comment_response = self.client.post(
            f"{base_url}/comentarios",
            json={"body": "Tenho uma dúvida sobre este ponto."},
        )
        self.assertEqual(comment_response.status_code, 201)
        self.assertEqual(comment_response.get_json()["author"], "Aluno")
        comments = self.client.get(f"{base_url}/comentarios").get_json()
        self.assertEqual(comments["total"], 1)
        self.assertEqual(comments["items"][0]["body"], "Tenho uma dúvida sobre este ponto.")

        engagement = self.client.get(f"{base_url}/interacoes").get_json()
        self.assertEqual(engagement, {"views": 1, "likes": 0, "liked": False, "comments": 1})
        with self.app.app_context():
            self.assertEqual(AulaVideoVisualizacao.query.count(), 1)
            self.assertEqual(AulaVideoAdoro.query.count(), 0)
            self.assertEqual(AulaVideoComentario.query.count(), 1)

    def test_non_member_cannot_read_or_change_lesson_engagement(self):
        self.authenticate(3)
        response = self.client.get(f"/api/turma/aulas/{self.lesson_id}/interacoes")
        self.assertEqual(response.status_code, 403)
        response = self.client.post(
            f"/api/turma/aulas/{self.lesson_id}/comentarios",
            json={"body": "Acesso indevido"},
        )
        self.assertEqual(response.status_code, 403)

    def test_turma_catalog_returns_lesson_metadata_to_members(self):
        self.authenticate(2)
        with self.app.app_context():
            db.session.add_all([
                AulaVideoVisualizacao(aula_id=self.lesson_id, usuario_id=2),
                AulaVideoVisualizacao(aula_id=self.lesson_id, usuario_id=1),
            ])
            db.session.commit()
        response = self.client.get("/buscar_video_turma/Matematica/1")

        self.assertEqual(response.status_code, 200)
        lesson = response.get_json()[0]
        self.assertEqual(lesson["id_aula"], self.lesson_id)
        self.assertEqual(lesson["numero_aula"], 1)
        self.assertEqual(lesson["modulo_aula"], "Fundamentos")
        self.assertEqual(lesson["descricao_aula"], "Descrição")
        self.assertEqual(lesson["objetivos_aula"], "Objetivo 1\nObjetivo 2")
        self.assertEqual(lesson["codigo_aula"], "console.log('Olá')")
        self.assertEqual(lesson["duracao_segundos"], 120)
        self.assertEqual(lesson["visualizacoes"], 2)

    def test_turma_progress_is_calculated_from_student_interactions_and_presence(self):
        self.authenticate(2)
        with patch("routes.api_turma_aulas.usuarios_online", {"2": "sid"}):
            response = self.client.get("/api/turma/turmas/1/Matematica/progresso")

        self.assertEqual(response.status_code, 200)
        progress = response.get_json()
        self.assertEqual(progress["total_lessons"], 1)
        self.assertEqual(progress["total_students"], 1)
        self.assertEqual(progress["online_students"], 1)
        self.assertGreater(progress["progress"], 0)
        self.assertGreater(progress["engagement"], 0)

    def test_admin_can_register_lesson_metadata(self):
        self.authenticate(1)
        payload = {
            "nome_turma": "Matematica",
            "tema_video": "Aula com detalhes",
            "video_url": "https://res.cloudinary.com/test/video/upload/video_aulas/nova.mp4",
            "numero_aula": 2,
            "modulo_aula": "Prática",
            "descricao_aula": "Descrição detalhada",
            "objetivos_aula": "Ponto 1\nPonto 2",
            "codigo_aula": "console.log('Teste')",
            "duracao_segundos": 240,
        }
        with patch(
            "routes.api_adicionar_nova_aula.cloudinary.config",
            return_value=SimpleNamespace(cloud_name="test"),
        ):
            response = self.client.post("/registrar_aula", json=payload)

        self.assertEqual(response.status_code, 201, response.get_json())
        with self.app.app_context():
            lesson = Adicionar_Nova_Aula.query.filter_by(tema_video="Aula com detalhes").one()
            self.assertEqual(lesson.numero_aula, 2)
            self.assertEqual(lesson.modulo_aula, "Prática")
            self.assertEqual(lesson.descricao_aula, "Descrição detalhada")
            self.assertEqual(lesson.objetivos_aula, "Ponto 1\nPonto 2")
            self.assertEqual(lesson.codigo_aula, "console.log('Teste')")
            self.assertEqual(lesson.duracao_segundos, 240)


if __name__ == "__main__":
    unittest.main()
