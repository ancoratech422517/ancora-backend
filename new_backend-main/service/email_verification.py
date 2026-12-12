import hashlib
import hmac
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path

from flask import current_app
from dotenv import load_dotenv
import requests

from models.database import EmailVerificationCode, db


CODE_LIFETIME = timedelta(minutes=10)
CODE_RESEND_DELAY = timedelta(seconds=60)
MAX_CODE_ATTEMPTS = 5

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


class VerificationError(Exception):
    pass


class VerificationRateLimit(VerificationError):
    pass


class VerificationAttemptsExceeded(VerificationError):
    pass


class EmailDeliveryError(Exception):
    pass


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _code_digest(email, purpose, code):
    secret = current_app.config["SECRET_KEY"]
    if isinstance(secret, str):
        secret = secret.encode("utf-8")
    message = f"{email}:{purpose}:{code}".encode("utf-8")
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


def _smtp_config():
    host = (os.getenv("SMTP_HOST") or os.getenv("SMTP_SERVER") or "").strip()
    username = (os.getenv("SMTP_USERNAME") or os.getenv("SMTP_USER") or "").strip()
    password = (os.getenv("SMTP_PASSWORD") or "").strip()
    sender = (
        os.getenv("SMTP_FROM")
        or os.getenv("SMTP_FROM_EMAIL")
        or username
    ).strip()
    missing = smtp_missing_variables()
    if missing:
        raise EmailDeliveryError(
            "O serviço de email não está configurado. Variáveis ausentes: "
            + ", ".join(missing)
            + "."
        )

    try:
        port = int(os.getenv("SMTP_PORT", "587"))
    except (TypeError, ValueError):
        raise EmailDeliveryError("A porta SMTP configurada é inválida.") from None
    if port < 1 or port > 65535:
        raise EmailDeliveryError("A porta SMTP configurada é inválida.")

    use_tls = os.getenv("SMTP_USE_TLS", "true").strip().lower() in {
        "1", "true", "yes",
    }
    use_ssl = os.getenv("SMTP_USE_SSL", "false").strip().lower() in {
        "1", "true", "yes",
    }
    return host, username, password, sender, port, use_tls, use_ssl


def smtp_is_configured():
    try:
        _smtp_config()
        return True
    except EmailDeliveryError:
        return False


def smtp_missing_variables():
    missing = []
    if not (os.getenv("SMTP_HOST") or os.getenv("SMTP_SERVER") or "").strip():
        missing.append("SMTP_HOST (ou SMTP_SERVER)")
    if not (os.getenv("SMTP_USERNAME") or os.getenv("SMTP_USER") or "").strip():
        missing.append("SMTP_USERNAME (ou SMTP_USER)")
    if not (os.getenv("SMTP_PASSWORD") or "").strip():
        missing.append("SMTP_PASSWORD")
    if not (
        os.getenv("SMTP_FROM")
        or os.getenv("SMTP_FROM_EMAIL")
        or os.getenv("SMTP_USERNAME")
        or os.getenv("SMTP_USER")
        or ""
    ).strip():
        missing.append("SMTP_FROM (ou SMTP_FROM_EMAIL)")
    return missing


def _send_email(email, purpose, code):
    brevo_api_key = os.getenv("BREVO_API_KEY", "").strip()
    if brevo_api_key:
        sender = (
            os.getenv("SMTP_FROM")
            or os.getenv("SMTP_FROM_EMAIL")
            or os.getenv("SMTP_USERNAME")
            or os.getenv("SMTP_USER")
            or ""
        ).strip()
        if not sender:
            raise EmailDeliveryError(
                "Defina SMTP_FROM ou SMTP_FROM_EMAIL para enviar emails pela Brevo."
            )
    else:
        host, username, password, sender, port, use_tls, use_ssl = _smtp_config()

    purpose_text = {
        "registration": "confirmar o seu registo",
        "password_reset": "redefinir a sua senha",
        "official_store_login": "iniciar sessão na conta Âncora Ecommerce",
    }.get(purpose, "confirmar a sua conta")
    message = EmailMessage()
    message["Subject"] = (
        "Código de acesso Âncora Ecommerce"
        if purpose == "official_store_login"
        else "Código de confirmação Âncora"
    )
    message["From"] = sender
    message["To"] = email
    message.set_content(
        f"Use o código {code} para {purpose_text}. "
        "O código expira em 10 minutos. Se não fez este pedido, ignore este email."
    )

    if brevo_api_key:
        sender_email = parseaddr(sender)[1] or sender
        try:
            response = requests.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "accept": "application/json",
                    "api-key": brevo_api_key,
                    "content-type": "application/json",
                },
                json={
                    "sender": {"email": sender_email},
                    "to": [{"email": email}],
                    "subject": message["Subject"],
                    "textContent": message.get_content(),
                },
                timeout=15,
            )
            response.raise_for_status()
        except requests.RequestException as error:
            current_app.logger.warning(
                "Falha ao enviar código pela API HTTPS da Brevo (%s)",
                type(error).__name__,
            )
            raise EmailDeliveryError(
                "Não foi possível enviar o email. Tente novamente mais tarde."
            ) from error
        return

    stage = "connect"
    try:
        smtp_connection = (
            smtplib.SMTP_SSL(host, port, timeout=10)
            if use_ssl
            else smtplib.SMTP(host, port, timeout=10)
        )
        with smtp_connection as smtp:
            if use_tls and not use_ssl:
                stage = "starttls"
                smtp.starttls()
            stage = "login"
            smtp.login(username, password)
            stage = "send"
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        current_app.logger.warning(
            "Falha SMTP ao enviar código (%s:%s, etapa=%s, %s)",
            host,
            port,
            stage,
            type(error).__name__,
        )
        raise EmailDeliveryError(
            "Não foi possível enviar o email. Tente novamente mais tarde."
        ) from error


def send_verification_code(email, purpose, payload=None):
    now = _utcnow()
    challenge = EmailVerificationCode.query.filter_by(
        email=email,
        purpose=purpose,
    ).first()
    if challenge and now - challenge.created_at < CODE_RESEND_DELAY:
        raise VerificationRateLimit(
            "Aguarde um minuto antes de pedir outro código."
        )

    code = f"{secrets.randbelow(1_000_000):06d}"
    if challenge is None:
        challenge = EmailVerificationCode(
            email=email,
            purpose=purpose,
            created_at=now,
        )
        db.session.add(challenge)
    challenge.code_digest = _code_digest(email, purpose, code)
    challenge.payload = payload
    challenge.attempts = 0
    challenge.created_at = now
    challenge.expires_at = now + CODE_LIFETIME

    try:
        _send_email(email, purpose, code)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise


def verify_code(email, purpose, code):
    challenge = EmailVerificationCode.query.filter_by(
        email=email,
        purpose=purpose,
    ).first()
    if not challenge or challenge.expires_at <= _utcnow():
        if challenge:
            db.session.delete(challenge)
            db.session.commit()
        raise VerificationError("Código inválido ou expirado.")
    if challenge.attempts >= MAX_CODE_ATTEMPTS:
        raise VerificationAttemptsExceeded(
            "Limite de tentativas atingido. Peça um novo código."
        )

    expected_digest = _code_digest(email, purpose, code)
    if not hmac.compare_digest(challenge.code_digest, expected_digest):
        challenge.attempts += 1
        db.session.commit()
        if challenge.attempts >= MAX_CODE_ATTEMPTS:
            raise VerificationAttemptsExceeded(
                "Limite de tentativas atingido. Peça um novo código."
            )
        raise VerificationError("Código inválido ou expirado.")
    return challenge
