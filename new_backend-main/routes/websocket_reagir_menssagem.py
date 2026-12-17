import unicodedata

from flask import current_app
from flask_socketio import emit
from sqlalchemy.exc import SQLAlchemyError

from models.database import Amigo, MenssagemReacao, Menssagens, db
from routes.websocket import socketio
from routes.websoket_conectUser import get_user_id_from_cookie
from service.chat_history_cache import invalidate_chat_history
from service.chat_room_access import user_can_access_turma_chat_room
from service.friend_access import users_are_unblocked_friends
from service.message_reactions import obter_reacoes_mensagens


def is_valid_reaction_emoji(value):
    if not isinstance(value, str) or not value or len(value) > 32:
        return False

    has_emoji_symbol = False
    has_digit = False
    has_keycap = False
    for character in value:
        codepoint = ord(character)
        if codepoint in {0x200D, 0xFE0E, 0xFE0F}:
            continue
        if codepoint == 0x20E3:
            has_keycap = True
            has_emoji_symbol = True
            continue
        if 0xE0020 <= codepoint <= 0xE007F:
            continue
        if 0x1F3FB <= codepoint <= 0x1F3FF:
            has_emoji_symbol = True
            continue
        if character in "#*0123456789":
            has_digit = True
            continue
        if unicodedata.category(character) in {"So", "Sk", "Sm"}:
            has_emoji_symbol = True
            continue
        return False

    return has_emoji_symbol and (not has_digit or has_keycap)


@socketio.on("reagir_menssagem")
def reagir_menssagem(data):
    if not isinstance(data, dict):
        return {"ok": False, "erro": "Dados da reação inválidos"}

    usuario_id = get_user_id_from_cookie()
    sala = data.get("nossa_sala")
    emoji = data.get("emoji")
    try:
        usuario_id = int(usuario_id)
        mensagem_id = int(data.get("id_mensagem"))
    except (TypeError, ValueError):
        return {"ok": False, "erro": "Identificadores inválidos"}

    if (
        mensagem_id <= 0
        or not isinstance(sala, str)
        or not sala
        or not is_valid_reaction_emoji(emoji)
    ):
        return {"ok": False, "erro": "Reação ou conversa inválida"}

    mensagem = db.session.get(Menssagens, mensagem_id)
    if not mensagem or mensagem.nossa_sala != sala:
        return {"ok": False, "erro": "Mensagem não encontrada"}

    amizade = Amigo.query.filter_by(
        id_usuario=usuario_id,
        nossa_sala=sala,
    ).first()
    if amizade:
        if not users_are_unblocked_friends(usuario_id, int(amizade.id_amigo)):
            return {"ok": False, "erro": "Esta conversa está bloqueada"}
    elif not user_can_access_turma_chat_room(usuario_id, sala):
        return {"ok": False, "erro": "Sem acesso a esta conversa"}

    reacao = MenssagemReacao.query.filter_by(
        mensagem_id=mensagem_id,
        usuario_id=usuario_id,
    ).first()
    if reacao and reacao.emoji == emoji:
        db.session.delete(reacao)
    elif reacao:
        reacao.emoji = emoji
    else:
        db.session.add(MenssagemReacao(
            mensagem_id=mensagem_id,
            usuario_id=usuario_id,
            emoji=emoji,
        ))

    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Falha ao guardar reação à mensagem")
        return {"ok": False, "erro": "Não foi possível guardar a reação"}

    invalidate_chat_history(sala)
    payload = {
        "id_mensagem": mensagem_id,
        "nossa_sala": sala,
        "reacoes": obter_reacoes_mensagens([mensagem_id]).get(mensagem_id, []),
    }
    emit("reacao_mensagem_atualizada", payload, room=sala)
    return {"ok": True, **payload}
