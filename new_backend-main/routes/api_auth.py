from flask import Blueprint, current_app, request, jsonify, make_response
from service.auth_service import AuthService
from ancorashield.exceptions import AuthenticationError
from models.database import Usuario, db
from service.email_verification import (
    EmailDeliveryError,
    VerificationAttemptsExceeded,
    VerificationError,
    VerificationRateLimit,
    send_verification_code,
    verify_code,
)
from service.password_security import hash_password
from service.security_audit import record_security_event
from service.refresh_sessions import issue_and_store_refresh_token, rotate_refresh_token
from service.security_tokens import (
    issue_access_token,
    refresh_token_manager,
    request_origin_is_allowed,
)

login_bp = Blueprint("login", __name__)

FRONTEND_URL = "https://ancora-oficial-ao.netlify.app"


def _official_store_email():
    return current_app.config["OFFICIAL_STORE_EMAIL"].strip().lower()


@login_bp.route("/api/auth/official-store/request-code", methods=["POST"])
def request_official_store_login_code():
    dados = request.get_json(silent=True)
    email_value = dados.get("email") if isinstance(dados, dict) else None
    email = email_value.strip().lower() if isinstance(email_value, str) else ""
    if email != _official_store_email():
        return jsonify({"status": False, "message": "Email não autorizado."}), 403

    usuario = Usuario.query.filter(
        db.func.lower(Usuario.email) == email
    ).first()
    if not usuario:
        return jsonify({"status": False, "message": "Conta oficial não encontrada."}), 503

    try:
        send_verification_code(email, "official_store_login")
    except VerificationRateLimit as error:
        return jsonify({"status": False, "message": str(error)}), 429
    except EmailDeliveryError:
        current_app.logger.warning("Falha ao enviar código de acesso da loja oficial.")
        return jsonify({
            "status": False,
            "message": "Não foi possível enviar o código. Tente novamente mais tarde.",
        }), 503
    except Exception:
        current_app.logger.exception("Falha ao iniciar acesso à loja oficial")
        return jsonify({
            "status": False,
            "message": "Não foi possível enviar o código. Tente novamente mais tarde.",
        }), 503

    return jsonify({
        "status": True,
        "message": "Enviámos um código de 6 dígitos para o email oficial.",
    }), 200


@login_bp.route("/api/auth/official-store/confirm", methods=["POST"])
def confirm_official_store_login():
    dados = request.get_json(silent=True)
    email_value = dados.get("email") if isinstance(dados, dict) else None
    codigo_value = dados.get("codigo") if isinstance(dados, dict) else None
    email = email_value.strip().lower() if isinstance(email_value, str) else ""
    codigo = codigo_value.strip() if isinstance(codigo_value, str) else ""
    if (
        email != _official_store_email()
        or not codigo.isdigit()
        or len(codigo) != 6
    ):
        return jsonify({"status": False, "message": "Email ou código inválido."}), 400

    try:
        challenge = verify_code(email, "official_store_login", codigo)
        usuario = Usuario.query.filter(
            db.func.lower(Usuario.email) == email
        ).first()
        if not usuario:
            return jsonify({"status": False, "message": "Código inválido ou expirado."}), 400

        access_token = issue_access_token(usuario.id)
        refresh_token = issue_and_store_refresh_token(usuario.id)
        db.session.delete(challenge)
        db.session.commit()
        record_security_event("auth.official_store.login.succeeded", {
            "user_id": usuario.id,
        })

        response = make_response(jsonify({
            "status": "True",
            "menssagem": "Conta Âncora Ecommerce autenticada.",
            "access_token": access_token,
            "expires_in": 900,
            "id": usuario.id,
            "nome": usuario.nome,
            "telefone": usuario.telefone,
            "foto_usuario": usuario.foto_usuario,
            "foto_usuario_blurhash": usuario.foto_usuario_blurhash,
            "email": usuario.email,
            "pais": usuario.pais,
            "provincia": usuario.provincia,
            "capital": usuario.capital,
            "bairro": usuario.bairro,
        }))
        response.delete_cookie(
            "token_sessao",
            secure=True,
            httponly=True,
            samesite="None",
            path="/",
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        response.set_cookie(
            "refresh_token",
            refresh_token,
            max_age=60 * 60 * 24 * 7,
            httponly=True,
            secure=True,
            samesite="None",
            path="/",
        )
        return response
    except VerificationAttemptsExceeded as error:
        return jsonify({"status": False, "message": str(error)}), 429
    except VerificationError as error:
        record_security_event("auth.official_store.login.failed", {})
        return jsonify({"status": False, "message": str(error)}), 400
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Falha ao confirmar acesso à loja oficial")
        return jsonify({
            "status": False,
            "message": "Não foi possível iniciar sessão.",
        }), 500


@login_bp.route("/api/auth/password-reset/request", methods=["POST"])
def request_password_reset():
    dados = request.get_json(silent=True)
    email_value = dados.get("email") if isinstance(dados, dict) else None
    email = email_value.strip().lower() if isinstance(email_value, str) else ""
    if not email or len(email) > 254:
        return jsonify({"status": False, "message": "Informe um email válido."}), 400

    usuario = db.session.query(Usuario.id).filter(
        db.func.lower(Usuario.email) == email
    ).first()
    if usuario:
        try:
            send_verification_code(email, "password_reset")
        except VerificationRateLimit:
            pass
        except EmailDeliveryError as error:
            current_app.logger.warning("Falha ao enviar código de recuperação: %s", error)
            return jsonify({
                "status": False,
                "message": "Não foi possível enviar o código. Tente novamente mais tarde.",
            }), 503
        except Exception:
            current_app.logger.exception("Falha ao iniciar recuperação de senha")
            return jsonify({
                "status": False,
                "message": "Não foi possível enviar o código. Tente novamente mais tarde.",
            }), 503

    return jsonify({
        "status": True,
        "message": "Se existir uma conta com este email, enviaremos um código de confirmação.",
    }), 200


@login_bp.route("/api/auth/password-reset/confirm", methods=["POST"])
def confirm_password_reset():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"status": False, "message": "Dados inválidos."}), 400
    email_value = dados.get("email")
    codigo_value = dados.get("codigo")
    email = email_value.strip().lower() if isinstance(email_value, str) else ""
    codigo = codigo_value.strip() if isinstance(codigo_value, str) else ""
    senha = dados.get("senha")
    if (
        not isinstance(email, str)
        or not email
        or len(email) > 254
        or not isinstance(codigo, str)
        or not codigo.isdigit()
        or len(codigo) != 6
        or not isinstance(senha, str)
        or len(senha) < 6
        or len(senha) > 128
    ):
        return jsonify({
            "status": False,
            "message": "Informe um código válido e uma senha com pelo menos 6 caracteres.",
        }), 400

    try:
        challenge = verify_code(email, "password_reset", codigo)
        usuario = Usuario.query.filter(
            db.func.lower(Usuario.email) == email
        ).first()
        if not usuario:
            return jsonify({"status": False, "message": "Código inválido ou expirado."}), 400
        usuario.senha_hash = hash_password(senha)
        db.session.delete(challenge)
        db.session.commit()
        return jsonify({
            "status": True,
            "message": "Senha atualizada. Já pode iniciar sessão.",
        }), 200
    except VerificationAttemptsExceeded as error:
        return jsonify({"status": False, "message": str(error)}), 429
    except VerificationError as error:
        return jsonify({"status": False, "message": str(error)}), 400
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Falha ao redefinir senha")
        return jsonify({"status": False, "message": "Não foi possível atualizar a senha."}), 500


# =========================
# 🔐 LOGIN
# =========================
@login_bp.route("/Login", methods=["POST"])
def Login():
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({
                "status": "False",
                "menssagem": "Dados de login inválidos",
            }), 400
        telefone = dados.get("telefone")
        senha = dados.get("senha")
        if (
            not isinstance(telefone, str)
            or not telefone.strip()
            or len(telefone) > 32
            or not isinstance(senha, str)
            or not senha
            or len(senha) > 128
        ):
            return jsonify({
                "status": "False",
                "menssagem": "Telefone ou senha inválidos",
            }), 400

        resultado = AuthService.validar_login(telefone, senha)

        if not resultado:
            record_security_event("auth.login.failed", {})
            return jsonify({
                "menssagem": "Telefone ou senha inválidos",
                "status": "False"
            }), 401

        usuario = resultado["usuario"]
        user_id = usuario["id"]
        record_security_event("auth.login.succeeded", {"user_id": user_id})
        

        access_token = issue_access_token(user_id)
        refresh_token = issue_and_store_refresh_token(user_id)

        resp = make_response(jsonify({
            "status": "True",
            "menssagem": "usuario logado!",
            "access_token": access_token,
            "expires_in": 900,
            "id": user_id,
            "nome": usuario["nome"],
            "telefone": usuario["telefone"],
            "foto_usuario":usuario["foto_usuario"],
            "foto_usuario_blurhash":usuario["foto_usuario_blurhash"],
            "email":usuario["email"],
            "pais":usuario["pais"],
            "provincia":usuario["provincia"],
            "capital":usuario["capital"],
            "bairro":usuario["bairro"],

        }))
        resp.delete_cookie(
            "token_sessao",
            secure=True,
            httponly=True,
            samesite="None",
            path="/",
        )
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["Pragma"] = "no-cache"

        resp.set_cookie(
            "refresh_token",
            refresh_token,
            max_age=60 * 60 * 24 * 7,
            httponly=True,
            secure=True,
            samesite="None",
            path="/"
        )

        return resp

    except Exception:
        current_app.logger.exception("Erro no login")
        return jsonify({
            "status": "False",
            "menssagem": "Erro interno"
        }), 500


# =========================
# 🔄 REFRESH TOKEN (MESMO BLUEPRINT)
# =========================
@login_bp.route("/refresh", methods=["POST"])
def refresh():
    if not request_origin_is_allowed():
        return jsonify({"erro": "Origem não autorizada"}), 403

    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        return jsonify({"erro": "Sem refresh token"}), 401

    try:
        payload = refresh_token_manager().verify(refresh_token)
    except AuthenticationError:
        return jsonify({"erro": "Token inválido ou expirado"}), 401

    roles = payload.get("roles")
    if (
        payload.get("token_type") != "refresh"
        or not isinstance(roles, (list, tuple, set, frozenset))
        or "refresh" not in roles
    ):
        return jsonify({"erro": "Token inválido"}), 401

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return jsonify({"erro": "Token inválido"}), 401

    usuario = db.session.get(Usuario, user_id)
    if not usuario:
        return jsonify({"erro": "Utilizador não encontrado"}), 401

    try:
        rotated_refresh_token = rotate_refresh_token(refresh_token, user_id)
    except Exception:
        current_app.logger.exception("Erro ao rodar refresh token")
        return jsonify({"erro": "Erro interno"}), 500
    if not rotated_refresh_token:
        return jsonify({"erro": "Refresh token revogado ou já utilizado"}), 401

    record_security_event("auth.token.refreshed", {"user_id": user_id})
    response = make_response(jsonify({
        "access_token": issue_access_token(usuario.id),
        "expires_in": 900,
    }))
    response.set_cookie(
        "refresh_token",
        rotated_refresh_token,
        max_age=60 * 60 * 24 * 7,
        httponly=True,
        secure=True,
        samesite="None",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return response, 200
