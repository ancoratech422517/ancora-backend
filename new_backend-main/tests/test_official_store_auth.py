import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from flask import Flask

from models.database import EmailVerificationCode, Usuario, db
from routes.api_auth import login_bp


class OfficialStoreAuthTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SECRET_KEY="official-store-auth-test-secret-with-at-least-32-bytes",
            OFFICIAL_STORE_EMAIL="ancoranew18@gmail.com",
            TESTING=True,
        )
        db.init_app(self.app)
        self.app.register_blueprint(login_bp)
        with self.app.app_context():
            db.create_all()
            db.session.add(Usuario(
                nome="Âncora Ecommerce",
                telefone="store-test",
                senha_hash="not-used",
                email="ancoranew18@gmail.com",
                data_nascimento="none",
                codigo_convite="STORETESTCODE01",
            ))
            db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    @patch("routes.api_auth.send_verification_code")
    def test_request_code_is_restricted_to_the_configured_store_email(self, send_code):
        response = self.client.post(
            "/api/auth/official-store/request-code",
            json={"email": "someone@example.com"},
        )

        self.assertEqual(response.status_code, 403)
        send_code.assert_not_called()

    @patch("routes.api_auth.send_verification_code")
    def test_request_code_sends_only_to_the_official_account(self, send_code):
        response = self.client.post(
            "/api/auth/official-store/request-code",
            json={"email": "ANCORANEW18@GMAIL.COM"},
        )

        self.assertEqual(response.status_code, 200)
        send_code.assert_called_once_with(
            "ancoranew18@gmail.com",
            "official_store_login",
        )

    @patch("routes.api_auth.record_security_event")
    @patch("routes.api_auth.issue_and_store_refresh_token", return_value="refresh-token")
    @patch("routes.api_auth.issue_access_token", return_value="access-token")
    @patch("routes.api_auth.verify_code")
    def test_valid_code_logs_in_and_is_consumed(
        self,
        verify_code,
        _issue_access_token,
        _issue_refresh_token,
        _record_event,
    ):
        with self.app.app_context():
            challenge = EmailVerificationCode(
                email="ancoranew18@gmail.com",
                purpose="official_store_login",
                code_digest="test",
                attempts=0,
                created_at=datetime.utcnow(),
                expires_at=datetime.utcnow() + timedelta(minutes=10),
            )
            db.session.add(challenge)
            db.session.commit()
            verify_code.side_effect = lambda *_args: EmailVerificationCode.query.filter_by(
                email="ancoranew18@gmail.com",
                purpose="official_store_login",
            ).one()

        response = self.client.post(
            "/api/auth/official-store/confirm",
            json={"email": "ancoranew18@gmail.com", "codigo": "123456"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["access_token"], "access-token")
        self.assertEqual(response.get_json()["nome"], "Âncora Ecommerce")
        verify_code.assert_called_once_with(
            "ancoranew18@gmail.com",
            "official_store_login",
            "123456",
        )
        with self.app.app_context():
            self.assertEqual(EmailVerificationCode.query.count(), 0)


if __name__ == "__main__":
    unittest.main()
