import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

from flask import Flask
from werkzeug.security import generate_password_hash

from models.database import Usuario, db
from routes.api_me import login_bp
from routes.api_register import registrar
from service.database_schema import ensure_columns
from service.api_register import models
from service.email_verification import EmailDeliveryError, _send_email
from service.password_security import hash_password
from service.security_tokens import access_token_manager, protect_private_routes
from tests.security_test_utils import configure_test_security


class RegistrationLoginTests(unittest.TestCase):
    def setUp(self):
        self.audit_directory = tempfile.TemporaryDirectory()
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SECRET_KEY="registration-login-test-secret-32",
            TESTING=True,
        )
        configure_test_security(
            self.app,
            f"{self.audit_directory.name}/audit.jsonl",
        )
        db.init_app(self.app)
        self.app.register_blueprint(registrar)
        self.app.register_blueprint(login_bp)
        protect_private_routes(self.app)
        with self.app.app_context():
            db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
        self.audit_directory.cleanup()

    def test_registered_user_can_log_in_without_avatar_using_formatted_phone(self):
        with patch("service.email_verification._send_email") as send_email:
            registration = self.client.post(
                "/api/Registrar",
                data={
                    "nome": "Conta de teste",
                    "telefone": "244923456789",
                    "senha": "senha-segura-123",
                    "confirmar_senha": "senha-segura-123",
                    "email": "teste@example.test",
                    "data_nascimento": "inativo temporiamente",
                },
            )
            code = send_email.call_args.args[2]
            confirmation = self.client.post(
                "/api/Registrar/confirmar",
                json={"email": "teste@example.test", "codigo": code},
            )

        self.assertEqual(registration.status_code, 200)
        self.assertIs(registration.get_json()["status"], True)
        self.assertEqual(confirmation.status_code, 201)
        self.assertIs(confirmation.get_json()["status"], True)

        with self.app.app_context():
            with db.engine.begin() as connection:
                connection.exec_driver_sql(
                    "ALTER TABLE usuarios DROP COLUMN foto_usuario_blurhash"
                )
                connection.exec_driver_sql(
                    "ALTER TABLE usuarios DROP COLUMN id_app_usuario_pushy"
                )
            ensure_columns(db.engine, "usuarios", {
                "foto_usuario_blurhash": "VARCHAR(100)",
                "id_app_usuario_pushy": "TEXT",
            })

        with patch.dict("os.environ", {}, clear=True):
            login = self.client.post(
                "/Login",
                json={
                    "telefone": "+244 923 456 789",
                    "senha": "senha-segura-123",
                },
            )
            profile = self.client.get(
                "/api/me",
                base_url="https://localhost",
                headers={
                    "Authorization": f"Bearer {login.get_json()['access_token']}"
                },
            )

        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.get_json()["status"], "True")
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.get_json()["telefone"], "244923456789")
        with self.app.app_context():
            usuario = Usuario.query.filter_by(telefone="244923456789").one()
            self.assertTrue(usuario.senha_hash.startswith("$argon2id$"))
            self.assertTrue(
                self.app.extensions["ancorashield.audit_log"].verify()
            )

    def test_successful_login_upgrades_legacy_werkzeug_hash(self):
        with self.app.app_context():
            usuario = Usuario(
                nome="Conta legada",
                telefone="244923456789",
                senha_hash=generate_password_hash("senha-legada-123"),
                email="legada@example.test",
                data_nascimento="1990-01-01",
                codigo_convite="TESTLEGACY000001",
            )
            db.session.add(usuario)
            db.session.commit()

        response = self.client.post(
            "/Login",
            json={
                "telefone": "244923456789",
                "senha": "senha-legada-123",
            },
        )

        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            usuario = Usuario.query.filter_by(telefone="244923456789").one()
            self.assertTrue(usuario.senha_hash.startswith("$argon2id$"))

    def test_refresh_returns_a_bearer_token_and_legacy_cookie_cannot_authenticate(self):
        with self.app.app_context():
            usuario = Usuario(
                nome="Conta de sessão",
                telefone="244923456789",
                senha_hash=hash_password("senha"),
                email="sessao@example.test",
                data_nascimento="1990-01-01",
                codigo_convite="TESTSESSION00001",
            )
            db.session.add(usuario)
            db.session.commit()

        login = self.client.post(
            "/Login",
            json={"telefone": "244923456789", "senha": "senha"},
        )
        self.assertEqual(login.status_code, 200)
        with self.app.app_context():
            claims = access_token_manager().verify(login.get_json()["access_token"])
        self.assertEqual(claims["roles"], ["user"])
        self.assertEqual(claims["token_type"], "access")

        unauthorized = self.client.get(
            "/api/me",
            base_url="https://localhost",
            headers={"Cookie": "token_sessao=legacy-cookie"},
        )
        self.assertEqual(unauthorized.status_code, 401)

        refreshed = self.client.post(
            "/refresh",
            base_url="https://localhost",
            headers={"Origin": "http://localhost:5173"},
        )
        self.assertEqual(refreshed.status_code, 200)
        self.assertTrue(refreshed.get_json()["access_token"])
        refreshed_profile = self.client.get(
            "/api/me",
            base_url="https://localhost",
            headers={
                "Authorization": (
                    f"Bearer {refreshed.get_json()['access_token']}"
                )
            },
        )
        self.assertEqual(refreshed_profile.status_code, 200)

        rejected_origin = self.client.post(
            "/refresh",
            base_url="https://localhost",
            headers={"Origin": "https://evil.example"},
        )
        self.assertEqual(rejected_origin.status_code, 403)

    def test_database_registration_failure_is_not_reported_as_success(self):
        with patch("service.email_verification._send_email") as send_email:
            registration = self.client.post(
                "/api/Registrar",
                data={
                    "nome": "Conta sem gravação",
                    "telefone": "244923456789",
                    "senha": "senha-segura-123",
                    "confirmar_senha": "senha-segura-123",
                    "email": "sem-gravacao@example.test",
                    "data_nascimento": "inativo temporiamente",
                },
            )
            code = send_email.call_args.args[2]
            with patch.object(
                models,
                "registrar_user_in_db",
                return_value=({"erro": "falha"}, 500),
            ):
                response = self.client.post(
                    "/api/Registrar/confirmar",
                    json={"email": "sem-gravacao@example.test", "codigo": code},
                )

        self.assertEqual(registration.status_code, 200)
        self.assertEqual(response.status_code, 500)
        self.assertIs(response.get_json()["status"], False)

    def test_registration_rejects_password_shorter_than_six_characters(self):
        response = self.client.post(
            "/api/Registrar",
            data={
                "nome": "Conta inválida",
                "telefone": "244923456789",
                "senha": "12345",
                "confirmar_senha": "12345",
                "email": "curta@example.test",
                "data_nascimento": "inativo temporiamente",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("6", response.get_json()["message"])

    def test_email_code_resets_password_and_allows_login(self):
        with self.app.app_context():
            usuario = Usuario(
                nome="Conta de recuperação",
                telefone="244923456789",
                senha_hash=hash_password("senha-antiga"),
                email="recuperar@example.test",
                data_nascimento="1990-01-01",
                codigo_convite="TESTRESET0000001",
            )
            db.session.add(usuario)
            db.session.commit()

        with patch("service.email_verification._send_email") as send_email:
            request_code = self.client.post(
                "/api/auth/password-reset/request",
                json={"email": "recuperar@example.test"},
            )
            code = send_email.call_args.args[2]
            reset = self.client.post(
                "/api/auth/password-reset/confirm",
                json={
                    "email": "recuperar@example.test",
                    "codigo": code,
                    "senha": "nova123",
                },
            )

        self.assertEqual(request_code.status_code, 200)
        self.assertEqual(reset.status_code, 200)
        login = self.client.post(
            "/Login",
            json={"telefone": "244923456789", "senha": "nova123"},
        )
        self.assertEqual(login.status_code, 200)

    def test_unknown_reset_email_returns_generic_response_without_sending_code(self):
        with patch("service.email_verification._send_email") as send_email:
            response = self.client.post(
                "/api/auth/password-reset/request",
                json={"email": "ausente@example.test"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIs(response.get_json()["status"], True)
        send_email.assert_not_called()

    def test_brevo_environment_variable_names_are_supported(self):
        smtp_variables = {
            "SMTP_SERVER": "smtp.example.test",
            "SMTP_PORT": "587",
            "SMTP_USER": "mailer@example.test",
            "SMTP_PASSWORD": "test-key-not-real",
            "SMTP_USE_TLS": "True",
            "SMTP_USE_SSL": "False",
            "SMTP_FROM_EMAIL": "mailer@example.test",
        }
        with patch.dict("os.environ", smtp_variables, clear=True):
            with patch("service.email_verification.smtplib.SMTP") as smtp_factory:
                _send_email("recipient@example.test", "registration", "123456")

        smtp_factory.assert_called_once_with(
            "smtp.example.test",
            587,
            timeout=10,
        )
        smtp = smtp_factory.return_value.__enter__.return_value
        smtp.starttls.assert_called_once_with()
        smtp.login.assert_called_once_with(
            "mailer@example.test",
            "test-key-not-real",
        )
        smtp.send_message.assert_called_once()

    def test_brevo_api_key_sends_verification_over_https_instead_of_smtp(self):
        response = Mock()
        with (
            patch.dict(
                "os.environ",
                {
                    "BREVO_API_KEY": "test-api-key",
                    "SMTP_FROM": "Ancora <mailer@example.test>",
                },
                clear=True,
            ),
            patch("service.email_verification.requests.post", return_value=response) as post,
            patch("service.email_verification.smtplib.SMTP") as smtp_factory,
        ):
            _send_email("recipient@example.test", "registration", "123456")

        post.assert_called_once_with(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "accept": "application/json",
                "api-key": "test-api-key",
                "content-type": "application/json",
            },
            json={
                "sender": {"email": "mailer@example.test"},
                "to": [{"email": "recipient@example.test"}],
                "subject": "Código de confirmação Âncora",
                "textContent": (
                    "Use o código 123456 para confirmar o seu registo. "
                    "O código expira em 10 minutos. Se não fez este pedido, "
                    "ignore este email.\n"
                ),
            },
            timeout=15,
        )
        response.raise_for_status.assert_called_once_with()
        smtp_factory.assert_not_called()

    def test_brevo_api_failure_does_not_fall_back_to_smtp(self):
        with (
            patch.dict(
                "os.environ",
                {
                    "BREVO_API_KEY": "test-api-key",
                    "SMTP_FROM": "mailer@example.test",
                },
                clear=True,
            ),
            patch(
                "service.email_verification.requests.post",
                side_effect=requests.Timeout,
            ),
            patch("service.email_verification.smtplib.SMTP") as smtp_factory,
            self.app.app_context(),
        ):
            with self.assertRaises(EmailDeliveryError):
                _send_email("recipient@example.test", "registration", "123456")

        smtp_factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
