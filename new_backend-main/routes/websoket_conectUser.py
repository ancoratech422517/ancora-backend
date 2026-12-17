import time

from flask import current_app, request
from flask_socketio import join_room, emit, disconnect
from sqlalchemy import and_, or_
from routes.websocket import socketio
from models.database import Amizade, db, Amigo, Registrar_produto, Usuario
from service.chat_message_queue import ChatQueueUnavailable
from service.friend_access import users_are_unblocked_friends
from service.product_chat import enqueue_product_card_message
from service.pushy_service import enviar_notificacao_pushy
from ancorashield.exceptions import AuthenticationError
from service.security_audit import record_security_event
from service.security_tokens import access_token_manager
from service.lifecycle_cleanup import registrar_saida_socket

# Dicionário global: { usuario_id: socket_sid }
usuarios_online = {}
usuarios_por_sid = {}


def usuario_esta_na_sala(usuario_id, sala):
    sid = usuarios_online.get(str(usuario_id))
    return bool(
        sid
        and str(sala) in socketio.server.rooms(sid, namespace="/")
    )


def get_user_id_from_cookie():
    return usuarios_por_sid.get(request.sid)


def disconnect_expired_socket(sid, expires_at):
    socketio.sleep(max(0, expires_at - time.time()))
    socketio.server.disconnect(sid, namespace="/")

@socketio.on('connect')
def handle_connect(auth=None):
    token = auth.get("token") if isinstance(auth, dict) else None
    try:
        claims = access_token_manager().verify(token)
        usuario_id = int(claims["sub"])
        if claims.get("token_type") != "access" or "user" not in claims["roles"]:
            raise AuthenticationError("Token não autorizado para sockets.")
    except (AuthenticationError, KeyError, TypeError, ValueError):
        record_security_event("socket.access_denied", {})
        return False

    usuario = db.session.get(Usuario, usuario_id)
    if not usuario:
        record_security_event("socket.access_denied", {"user_id": usuario_id})
        return False

    usuario_id_str = str(usuario_id)
    usuarios_por_sid[request.sid] = usuario_id_str
    usuarios_online[usuario_id_str] = request.sid
    join_room(usuario_id_str)
    record_security_event("socket.connected", {"user_id": usuario_id})
    emit("usuario_status_alterado", {
        "usuario_id": usuario_id_str,
        "status": "online"
    }, broadcast=True)

    socketio.start_background_task(
        disconnect_expired_socket,
        request.sid,
        claims["exp"],
    )
    return True

@socketio.on('autenticar')
def handle_autenticar():
    usuario_id = get_user_id_from_cookie()
    if not usuario_id:
        return {"ok": False, "erro": "Sessão não autenticada"}
    return {"ok": True, "usuario_id": usuario_id}

@socketio.on('disconnect')
def handle_disconnect(reason=None):
    registrar_saida_socket(request.sid)
    usuario_id_desconectado = usuarios_por_sid.pop(request.sid, None)
    if usuario_id_desconectado:
        era_ultima_sessao = usuarios_online.get(usuario_id_desconectado) == request.sid
        if era_ultima_sessao:
            del usuarios_online[usuario_id_desconectado]
        record_security_event(
            "socket.disconnected",
            {"user_id": int(usuario_id_desconectado)},
        )
        if era_ultima_sessao:
            emit("usuario_status_alterado", {
                "usuario_id": usuario_id_desconectado,
                "status": "offline",
            }, broadcast=True)

@socketio.on("enviar_pedido_de_amizade")
def enviar_pedido_de_amizade(data):
    id_remitente = get_user_id_from_cookie()
    if not id_remitente:
        emit("erro_operacao", {"msg": "Sessão expirada"}, room=request.sid)
        return disconnect()
    
    if not isinstance(data, dict):
        return emit("erro_operacao", {"msg": "Dados inválidos"}, room=request.sid)
    try:
        id_destinatario = int(data.get("id_destinatario"))
        id_remitente_int = int(id_remitente)
    except (TypeError, ValueError):
        return emit("erro_operacao", {"msg": "Destinatário inválido"}, room=request.sid)

    remetente = db.session.get(Usuario, id_remitente_int)
    destinatario = db.session.get(Usuario, id_destinatario)
    if not remetente or not destinatario:
        return emit("erro_operacao", {"msg": "Utilizador não encontrado"}, room=request.sid)
    nome_remitente = remetente.nome
    foto_usuario = remetente.foto_usuario

    if id_remitente_int == id_destinatario:
        return emit("erro_operacao", {"msg": "Não pode add a si mesmo"}, room=request.sid)

    try:
        amigo_existente = Amigo.query.filter(
            ((Amigo.id_amigo == id_destinatario) & (Amigo.id_usuario == id_remitente_int)) |
            ((Amigo.id_amigo == id_remitente_int) & (Amigo.id_usuario == id_destinatario))
        ).first()

        if amigo_existente:
            return emit("erro_operacao", {"msg": "Vocês já são amigos"}, room=request.sid)

        existente = Amizade.query.filter(
            ((Amizade.remetente_id == id_remitente_int) & (Amizade.destinatario_id == id_destinatario)) |
            ((Amizade.remetente_id == id_destinatario) & (Amizade.destinatario_id == id_remitente_int)),
            Amizade.tipo_notificacao == "pedido_amizade",
            Amizade.status == "pendente"
        ).first()

        if existente:
            return emit("erro_operacao", {"msg": "Já existe uma solicitação"}, room=request.sid)

        novo_pedido = Amizade(
            remetente_id=id_remitente_int,
            destinatario_id=id_destinatario,
            status='pendente',
            foto_usuario=foto_usuario,
            tipo_notificacao="pedido_amizade"
        )
        db.session.add(novo_pedido)
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Falha ao processar pedido de amizade")
        return emit(
            "erro_operacao",
            {"msg": "Não foi possível enviar o pedido de amizade. Tente novamente."},
            room=request.sid,
        )

    emit("receber_notificacao", {
        "id": novo_pedido.id,
        "de_id": id_remitente_int,
        "nome_remetente": nome_remitente,
        "mensagem": f"{nome_remitente} quer ser seu amigo",
        "tipo_notificacao": "pedido_amizade",
        "foto_usuario": foto_usuario,
        "status": "pendente"
    }, room=str(id_destinatario))

    try:
        enviar_notificacao_pushy(
            id_destinatario,
            "Novo pedido de amizade",
            f"{nome_remitente} quer ser seu amigo",
            {
                "type": "notification",
                "notification_type": "pedido_amizade",
                "sender_id": id_remitente_int
            },
            enviar_para_online=True
        )
    except Exception:
        current_app.logger.exception(
            "Falha ao enviar notificação push do pedido de amizade"
        )
    
    emit("sucesso_operacao", {"msg": "Pedido enviado"}, room=request.sid)


@socketio.on("iniciar_conversa_produto")
def iniciar_conversa_produto(data):
    buyer_id = get_user_id_from_cookie()
    if not buyer_id or not isinstance(data, dict):
        return {"success": False, "error": "Dados de contacto inválidos."}

    try:
        buyer_id = int(buyer_id)
        product_id = int(data.get("id_produto"))
    except (TypeError, ValueError):
        return {"success": False, "error": "Produto inválido."}

    product = db.session.get(Registrar_produto, product_id)
    buyer = db.session.get(Usuario, buyer_id)
    if not product or not buyer:
        return {"success": False, "error": "Produto ou utilizador não encontrado."}
    if product.id_usuario == buyer_id:
        return {"success": False, "error": "Não pode iniciar uma conversa consigo mesmo."}

    seller = db.session.get(Usuario, product.id_usuario)
    if not seller:
        return {"success": False, "error": "Vendedor do produto não encontrado."}

    friendship = Amigo.query.filter_by(
        id_usuario=buyer_id,
        id_amigo=seller.id,
    ).first() or Amigo.query.filter_by(
        id_usuario=seller.id,
        id_amigo=buyer_id,
    ).first()

    if friendship:
        if not users_are_unblocked_friends(buyer_id, seller.id):
            return {"success": False, "error": "Esta conversa está bloqueada."}
        if not friendship.nossa_sala:
            return {"success": False, "error": "A conversa com o vendedor não está disponível."}
        try:
            queued_message = enqueue_product_card_message(
                product,
                buyer,
                seller,
                friendship.nossa_sala,
            )
        except (ChatQueueUnavailable, ValueError) as error:
            return {"success": False, "error": str(error)}
        return {
            "success": True,
            "status": "sent",
            "nossa_sala": friendship.nossa_sala,
            "id_amigo": seller.id,
            "nome_amigo": seller.nome,
            "foto_amigo": seller.foto_usuario,
            "mensagem": queued_message,
        }

    pending_request = Amizade.query.filter(
        Amizade.tipo_notificacao == "pedido_amizade",
        Amizade.status == "pendente",
        or_(
            and_(
                Amizade.remetente_id == buyer_id,
                Amizade.destinatario_id == seller.id,
            ),
            and_(
                Amizade.remetente_id == seller.id,
                Amizade.destinatario_id == buyer_id,
            ),
        ),
    ).first()

    is_new_request = pending_request is None
    if pending_request is None:
        pending_request = Amizade(
            remetente_id=buyer_id,
            destinatario_id=seller.id,
            status="pendente",
            foto_usuario=buyer.foto_usuario or "none",
            tipo_notificacao="pedido_amizade",
        )
        db.session.add(pending_request)
    elif pending_request.id_produto not in (None, "", "none", str(product.id)):
        return {
            "success": False,
            "error": "Já existe um pedido pendente associado a outro produto.",
        }

    pending_request.id_produto = str(product.id)
    pending_request.nome_produto = product.nome_produto
    pending_request.preco_produto = product.preco_produto
    pending_request.imagem_produto = product.url_imagem_produto or "none"

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Falha ao iniciar conversa sobre produto")
        return {
            "success": False,
            "error": "Não foi possível enviar o pedido ao vendedor.",
        }

    if is_new_request:
        mensagem = f"{buyer.nome} quer conversar sobre o produto {product.nome_produto}"
        enviar_notificacao_pushy(
            seller.id,
            "Interesse num produto",
            mensagem,
            {
                "type": "notification",
                "notification_type": "pedido_amizade",
                "sender_id": buyer_id,
                "product_id": product.id,
            },
            enviar_para_online=True,
        )
        emit(
            "receber_notificacao",
            {
                "id": pending_request.id,
                "de_id": buyer_id,
                "nome_remetente": buyer.nome,
                "mensagem": mensagem,
                "tipo_notificacao": "pedido_amizade",
                "foto_usuario": buyer.foto_usuario or "none",
                "status": "pendente",
                "id_produto": product.id,
                "nome_produto": product.nome_produto,
                "preco_produto": product.preco_produto,
                "imagem_produto": product.url_imagem_produto,
            },
            room=str(seller.id),
        )

    return {
        "success": True,
        "status": "request_pending",
        "message": "Pedido enviado. O cartão será partilhado quando o vendedor aceitar.",
    }
