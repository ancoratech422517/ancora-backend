import json
import logging
import uuid

from flask import current_app
from redis.exceptions import RedisError, ResponseError
from sqlalchemy.exc import IntegrityError

from models.database import Menssagens, db
from redis_client import get_redis
from routes.websocket import socketio
from service.chat_history_cache import invalidate_chat_history
from service.chat_message_format import format_chat_message_preview


logger = logging.getLogger(__name__)
CHAT_MESSAGE_STREAM = "ancora:{chat}:messages:v1"
CHAT_MESSAGE_DEAD_LETTER_STREAM = "ancora:{chat}:messages:dead:v1"
CHAT_MESSAGE_CONSUMER_GROUP = "chat-database-writers"
CHAT_MESSAGE_RESULT_TTL = 7 * 24 * 60 * 60
CHAT_MESSAGE_RECLAIM_IDLE_MS = 30_000
CHAT_MESSAGE_READ_BLOCK_MS = 5_000
CHAT_MESSAGE_READ_SOCKET_TIMEOUT_SECONDS = 10


class ChatQueueUnavailable(Exception):
    pass


def _result_key(client_message_id):
    return f"ancora:{{chat}}:message:result:{client_message_id}"


def _pending_key(client_message_id):
    return f"ancora:{{chat}}:message:pending:{client_message_id}"


def enfileirar_mensagem_chat(payload):
    client = get_redis()
    if client is None:
        raise ChatQueueUnavailable("Redis não está disponível para receber a mensagem.")

    try:
        result = client.eval(
            """
            local result = redis.call('GET', KEYS[1])
            if result then return {'persisted', result} end
            local pending = redis.call('GET', KEYS[2])
            if pending then
                if pending == ARGV[2] then return {'queued', ''} end
                return {'conflict', ''}
            end
            redis.call('XADD', KEYS[3], '*', 'payload', ARGV[3])
            redis.call('SET', KEYS[2], ARGV[2], 'EX', ARGV[1])
            return {'queued', ''}
            """,
            3,
            _result_key(payload["client_message_id"]),
            _pending_key(payload["client_message_id"]),
            CHAT_MESSAGE_STREAM,
            CHAT_MESSAGE_RESULT_TTL,
            f'{payload["id_remitente"]}:{payload["nossa_sala"]}',
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        )
    except (RedisError, TypeError, ValueError) as error:
        raise ChatQueueUnavailable("Não foi possível enfileirar a mensagem.") from error
    status, mensagem_id = result
    if status == "conflict":
        raise ValueError("Identificador de mensagem já utilizado.")
    if status == "persisted":
        return int(mensagem_id)
    return None


def _validar_payload(payload):
    if not isinstance(payload, dict):
        raise ValueError("Payload de mensagem inválido.")

    required = (
        "nossa_sala",
        "menssagem",
        "id_remitente",
        "id_destinatario",
        "nome_remitente",
        "nome_destinatario",
        "client_message_id",
    )
    if any(key not in payload for key in required):
        raise ValueError("Payload de mensagem incompleto.")

    return payload


def _emitir_mensagem_persistida(payload, mensagem_id):
    mensagem = {**payload, "id": mensagem_id, "pending_persistence": False}
    socketio.emit("receber_menssagem", mensagem, room=str(payload["nossa_sala"]))
    socketio.emit(
        "mensagem_persistida",
        mensagem,
        room=str(payload["id_remitente"]),
    )

    quantidade = Menssagens.query.filter_by(
        id_destinatario=payload["id_destinatario"],
        nossa_sala=payload["nossa_sala"],
        lida=False,
    ).count()
    socketio.emit(
        "responsta_nova_quantidade_de_menssagem",
        {
            "quantidade": quantidade,
            "id_amigo": payload["id_remitente"],
            "nossa_sala": payload["nossa_sala"],
            "nova_menssagem": format_chat_message_preview(payload["menssagem"]),
            "horario_formatado": payload["data_envio"],
            "ultima_menssagem_remitente_id": payload["id_remitente"],
            "ultima_menssagem_lida": False,
        },
        room=str(payload["id_destinatario"]),
    )
    return mensagem


def persistir_mensagem_chat(payload):
    payload = _validar_payload(payload)
    existing = Menssagens.query.filter_by(
        client_message_id=payload["client_message_id"]
    ).first()
    if existing:
        if (
            str(existing.id_remitente) != str(payload["id_remitente"])
            or str(existing.nossa_sala) != str(payload["nossa_sala"])
        ):
            raise ValueError("Identificador de mensagem já utilizado.")
        mensagem_id = existing.id
    else:
        stored = Menssagens(**payload)
        db.session.add(stored)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            existing = Menssagens.query.filter_by(
                client_message_id=payload["client_message_id"]
            ).first()
            if (
                not existing
                or str(existing.id_remitente) != str(payload["id_remitente"])
                or str(existing.nossa_sala) != str(payload["nossa_sala"])
            ):
                raise
            mensagem_id = existing.id
        else:
            mensagem_id = stored.id

    client = get_redis()
    if client is None:
        raise ChatQueueUnavailable("Redis ficou indisponível após gravar a mensagem.")
    client.setex(
        _result_key(payload["client_message_id"]),
        CHAT_MESSAGE_RESULT_TTL,
        str(mensagem_id),
    )
    client.delete(_pending_key(payload["client_message_id"]))
    invalidate_chat_history(payload["nossa_sala"])
    mensagem = _emitir_mensagem_persistida(payload, mensagem_id)
    return mensagem


def _processar_entrada(app, client, stream_id, fields):
    try:
        payload = _validar_payload(json.loads(fields["payload"]))
        with app.app_context():
            mensagem = persistir_mensagem_chat(payload)
            db.session.remove()
        _acknowledge_entry(client, stream_id)
        socketio.start_background_task(_enviar_push, app, mensagem)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        db.session.rollback()
        db.session.remove()
        logger.exception("Entrada inválida na fila de mensagens; movendo para dead letter.")
        client.xadd(CHAT_MESSAGE_DEAD_LETTER_STREAM, fields)
        _acknowledge_entry(client, stream_id)
    except Exception:
        db.session.rollback()
        db.session.remove()
        logger.exception("Falha ao persistir mensagem da fila Redis; será tentada novamente.")


def _acknowledge_entry(client, stream_id):
    client.eval(
        """
        local acknowledged = redis.call('XACK', KEYS[1], ARGV[1], ARGV[2])
        if acknowledged > 0 then redis.call('XDEL', KEYS[1], ARGV[2]) end
        return acknowledged
        """,
        1,
        CHAT_MESSAGE_STREAM,
        CHAT_MESSAGE_CONSUMER_GROUP,
        stream_id,
    )


def _enviar_push(app, mensagem):
    from service.pushy_service import enviar_notificacao_pushy

    with app.app_context():
        try:
            enviar_notificacao_pushy(
                mensagem["id_destinatario"],
                mensagem["nome_remitente"] or "Nova mensagem",
                format_chat_message_preview(
                    mensagem.get("menssagem") or "Você recebeu uma nova mensagem."
                )[:160],
                {
                    "type": "new_message",
                    "sender_id": mensagem["id_remitente"],
                    "room": mensagem["nossa_sala"],
                    "message_type": mensagem.get("tipo", "texto"),
                    "file_name": mensagem.get("file_name"),
                    "mime_type": mensagem.get("mime_type"),
                },
                sala_ativa=mensagem["nossa_sala"],
            )
        except Exception:
            current_app.logger.exception("Falha ao enviar push de uma mensagem persistida.")
        finally:
            db.session.remove()


def _ensure_consumer_group(client):
    try:
        client.xgroup_create(
            CHAT_MESSAGE_STREAM,
            CHAT_MESSAGE_CONSUMER_GROUP,
            id="0",
            mkstream=True,
        )
    except ResponseError as error:
        if "BUSYGROUP" not in str(error):
            raise


def _worker(app):
    consumer = f"{app.name}-{uuid.uuid4().hex}"
    while True:
        client = get_redis(
            socket_timeout=CHAT_MESSAGE_READ_SOCKET_TIMEOUT_SECONDS
        )
        if client is None:
            socketio.sleep(1)
            continue

        try:
            _ensure_consumer_group(client)
            claimed = client.xautoclaim(
                CHAT_MESSAGE_STREAM,
                CHAT_MESSAGE_CONSUMER_GROUP,
                consumer,
                min_idle_time=CHAT_MESSAGE_RECLAIM_IDLE_MS,
                start_id="0-0",
                count=10,
            )
            entries = claimed[1] if claimed else []
            if not entries:
                responses = client.xreadgroup(
                    CHAT_MESSAGE_CONSUMER_GROUP,
                    consumer,
                    {CHAT_MESSAGE_STREAM: ">"},
                    count=10,
                    block=CHAT_MESSAGE_READ_BLOCK_MS,
                )
                entries = [
                    entry
                    for _, stream_entries in responses
                    for entry in stream_entries
                ]

            for stream_id, fields in entries:
                _processar_entrada(app, client, stream_id, fields)
        except RedisError:
            logger.exception("Falha de comunicação com Redis no worker de mensagens.")
            socketio.sleep(1)


def iniciar_worker_persistencia_mensagens(app):
    if app.config.get("TESTING") or app.extensions.get("chat_message_worker_started"):
        return
    app.extensions["chat_message_worker_started"] = True
    socketio.start_background_task(_worker, app)
