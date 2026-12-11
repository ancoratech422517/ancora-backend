import hashlib
import hmac
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from flask import current_app

from models.database import EmailVerificationCode, db


CODE_LIFETIME = timedelta(minutes=10)
CODE_RESEND_DELAY = timedelta(seconds=60)
MAX_CODE_ATTEMPTS = 5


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


def _send_email(email, purpose, code):
    host = (os.getenv("SMTP_HOST") or os.getenv("SMTP_SERVER") or "").strip()
    username = (os.getenv("SMTP_USERNAME") or os.getenv("SMTP_USER") or "").strip()
    password = os.getenv("SMTP_PASSWORD")
    sender = (
        os.getenv("SMTP_FROM")
        or os.getenv("SMTP_FROM_EMAIL")
        or username
    ).strip()
    if not all((host, username, password, sender)):
        raise EmailDeliveryError("O serviço de email não está configurado.")

    port = int(os.getenv("SMTP_PORT", "587"))
    use_tls = os.getenv("SMTP_USE_TLS", "true").strip().lower() in {
        "1", "true", "yes",
    }
    use_ssl = os.getenv("SMTP_USE_SSL", "false").strip().lower() in {
        "1", "true", "yes",
    }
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

    try:
        smtp_connection = (
            smtplib.SMTP_SSL(host, port, timeout=10)
            if use_ssl
            else smtplib.SMTP(host, port, timeout=10)
        )
        with smtp_connection as smtp:
            if use_tls and not use_ssl:
                smtp.starttls()
            smtp.login(username, password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        current_app.logger.warning(
            "Falha ao enviar código de email (%s)",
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
