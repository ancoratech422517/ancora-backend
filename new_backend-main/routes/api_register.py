import json
import re

from flask import Blueprint, current_app, request, jsonify
import cloudinary.uploader
from service.api_register import register_user
from service.email_verification import (
    EmailDeliveryError,
    VerificationAttemptsExceeded,
    VerificationError,
    VerificationRateLimit,
    send_verification_code,
    verify_code,
)
from service.media_metadata import validate_blurhash
from service.password_security import hash_password
from service.upload_validation import upload_size, validate_extension
from models.database import EmailVerificationCode, Usuario, db
from routes.websocket import socketio

registrar = Blueprint("registrar", __name__)

@registrar.route("/api/Registrar", methods=["POST"])
def registro():
    try:
        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha")
        confirmar_senha = request.form.get("confirmar_senha")
        telefone = request.form.get("telefone", "").strip()
        data_nascimento = request.form.get("data_nascimento")
        continente = request.form.get("continente")
        pais = request.form.get("pais")
        provincia = request.form.get("provincia")
        capital = request.form.get("capital")
        bairro = request.form.get("bairro")
        codigo_convite = request.form.get("codigo_convite")

        foto = request.files.get("foto")
        try:
            foto_blurhash = validate_blurhash(request.form.get("foto_blurhash"))
        except ValueError as erro:
            return jsonify({"status": "erro", "message": str(erro)}), 400

        if not nome or len(nome) > 100:
            return jsonify({"status": "erro", "message": "O nome é obrigatório e deve ter até 100 caracteres."}), 400
        if not telefone or len(telefone) > 20:
            return jsonify({"status": "erro", "message": "O telefone é obrigatório e inválido."}), 400
        if not isinstance(senha, str) or len(senha) < 6 or len(senha) > 128:
            return jsonify({"status": "erro", "message": "A senha deve ter entre 6 e 128 caracteres."}), 400
        if senha != confirmar_senha:
            return jsonify({"status": "erro", "message": "As senhas não coincidem."}), 400
        if (
            len(email) > 254
            or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        ):
            return jsonify({"status": "erro", "message": "O email é inválido."}), 400
        if Usuario.query.filter_by(telefone=telefone).first():
            return jsonify({
                "status": False,
                "message": "Este telefone já tem uma conta. Inicie sessão ou use outro número.",
            }), 409
        if db.session.query(Usuario.id).filter(
            db.func.lower(Usuario.email) == email
        ).first():
            return jsonify({
                "status": False,
                "message": "Este email já está associado a uma conta.",
            }), 409

        # URL da foto (padrão caso não envie foto)
        foto_url = None

        if foto and foto.filename != "":
            try:
                validate_extension(foto, {"jpg", "jpeg", "png", "webp", "gif"})
                upload_size(foto, 5 * 1024 * 1024)
                upload_result = cloudinary.uploader.upload(
                    foto,
                    folder="usuarios/fotos_perfil",
                    resource_type="image"
                )
                foto_url = upload_result.get("secure_url")
                if not foto_url or not foto_url.startswith("https://"):
                    raise RuntimeError("O armazenamento não confirmou a imagem.")
            except ValueError as erro:
                return jsonify({"status": "erro", "message": str(erro)}), 400
            except Exception as erro:
                current_app.logger.warning(
                    "Falha ao guardar a imagem de registo (%s)",
                    type(erro).__name__,
                )
                return jsonify({
                    "status": "erro",
                    "message": "O serviço de imagens está temporariamente indisponível.",
                }), 503
                

        payload = {
            "nome": nome,
            "telefone": telefone,
            "senha_hash": hash_password(senha),
            "email": email,
            "data_nascimento": data_nascimento,
            "foto": foto_url,
            "foto_blurhash": foto_blurhash,
            "continente": continente,
            "pais": pais,
            "provincia": provincia,
            "capital": capital,
            "bairro": bairro,
            "codigo_convite": codigo_convite,
        }
        send_verification_code(
            email,
            "registration",
            payload=json.dumps(payload),
        )
        return jsonify({
            "status": True,
            "message": "Enviámos um código de confirmação para o seu email.",
        }), 200
    except VerificationRateLimit as error:
        return jsonify({"status": False, "message": str(error)}), 429
    except EmailDeliveryError as error:
        return jsonify({"status": False, "message": str(error)}), 503
    except Exception:
        current_app.logger.exception("Falha inesperada ao iniciar registo")
        return jsonify({"status": False, "message": "Não foi possível iniciar o registo."}), 500


@registrar.route("/api/Registrar/confirmar", methods=["POST"])
def confirmar_registro():
    try:
        dados = request.get_json(silent=True)
        email_value = dados.get("email") if isinstance(dados, dict) else None
        codigo_value = dados.get("codigo") if isinstance(dados, dict) else None
        email = email_value.strip().lower() if isinstance(email_value, str) else ""
        codigo = codigo_value.strip() if isinstance(codigo_value, str) else ""
        if (
            not email
            or len(email) > 254
            or not re.fullmatch(r"\d{6}", codigo)
        ):
            return jsonify({"status": False, "message": "Email ou código inválido."}), 400

        desafio = verify_code(email, "registration", codigo)
        try:
            payload = json.loads(desafio.payload or "")
        except (TypeError, ValueError):
            current_app.logger.error("Dados pendentes de registo inválidos para %s", email)
            return jsonify({"status": False, "message": "Não foi possível confirmar o registo."}), 500
        if not isinstance(payload, dict) or payload.get("email") != email:
            return jsonify({"status": False, "message": "Não foi possível confirmar o registo."}), 500
        if db.session.query(Usuario.id).filter(
            db.func.lower(Usuario.email) == email
        ).first():
            return jsonify({
                "status": False,
                "message": "Este email já está associado a uma conta.",
            }), 409

        resultado, status_code = register_user().registrar_usuario(
            nome=payload["nome"],
            telefone=payload["telefone"],
            email=payload["email"],
            data_nascimento=payload["data_nascimento"],
            foto=payload["foto"],
            foto_blurhash=payload["foto_blurhash"],
            continente=payload["continente"],
            pais=payload["pais"],
            provincia=payload["provincia"],
            capital=payload["capital"],
            bairro=payload["bairro"],
            codigo_convite=payload["codigo_convite"],
            senha_hash=payload["senha_hash"],
        )
        if status_code != 201:
            return jsonify(resultado), status_code

        challenge = EmailVerificationCode.query.filter_by(
            email=email,
            purpose="registration",
        ).first()
        if challenge:
            db.session.delete(challenge)
            db.session.commit()

        if payload.get("codigo_convite"):
            convidador = Usuario.query.filter_by(
                codigo_convite=payload["codigo_convite"].strip().upper()
            ).first()
            if convidador:
                try:
                    socketio.emit(
                        "afiliado_registado",
                        {"id_usuario": convidador.id},
                        room=str(convidador.id),
                        namespace="/",
                    )
                except Exception:
                    current_app.logger.warning(
                        "Não foi possível emitir atualização do convite para a conta %s",
                        convidador.id,
                    )

        return jsonify({
            "status": True,
            "message": "Email confirmado. A sua conta foi criada.",
        }), 201
    except VerificationAttemptsExceeded as error:
        return jsonify({"status": False, "message": str(error)}), 429
    except VerificationError as error:
        return jsonify({"status": False, "message": str(error)}), 400
    except Exception:
        current_app.logger.exception("Falha inesperada ao confirmar registo")
        return jsonify({"status": False, "message": "Não foi possível confirmar o registo."}), 500
