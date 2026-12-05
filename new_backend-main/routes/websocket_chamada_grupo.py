from urllib.parse import urlencode
from uuid import UUID

from flask import request
from routes.websocket import socketio
from flask_socketio import join_room, leave_room
from routes.websoket_conectUser import (
    get_user_id_from_cookie,
    usuario_esta_na_sala,
    usuarios_online,
)
from models.database import Agendar_Live_Turma, Amigo, Turma_Aula, Usuario, db
from service.pushy_service import FRONTEND_PUBLIC_URL, enviar_notificacao_pushy
from service.lifecycle_cleanup import registrar_entrada_live, registrar_saida_live
from service.chat_room_access import user_can_access_turma_chat_room


def _sala_live(sala_turma):
    return f"live_turma:{sala_turma}"


def _normalizar_id_usuario(valor):
    if isinstance(valor, bool):
        return None
    try:
        usuario_id = int(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    return usuario_id if usuario_id > 0 else None


def _amizade_ativa(id_usuario, id_amigo):
    id_usuario = _normalizar_id_usuario(id_usuario)
    id_amigo = _normalizar_id_usuario(id_amigo)
    if id_usuario is None or id_amigo is None or id_usuario == id_amigo:
        return None

    amizade = Amigo.query.filter(
        ((Amigo.id_usuario == id_usuario) & (Amigo.id_amigo == id_amigo))
        | ((Amigo.id_usuario == id_amigo) & (Amigo.id_amigo == id_usuario))
    ).first()
    if not amizade:
        return None

    bloqueios = {
        f"bloquear_usuario_{id_usuario}",
        f"bloquear_usuario_{id_amigo}",
    }
    if bloqueios.intersection({
        amizade.condicao_estado_Bloqueado1,
        amizade.condicao_estado_Bloqueado2,
    }):
        return None
    return amizade


def _identificar_sala_chamada(data):
    if not isinstance(data, dict):
        return None, None
    try:
        call_id = str(UUID(str(data.get("call_id"))))
    except (TypeError, ValueError, AttributeError):
        return None, None

    room_name = f"voice-{call_id}"
    if data.get("room_name") != room_name:
        return None, None
    return call_id, room_name


def _identificar_sala_chamada_grupo(data):
    if not isinstance(data, dict):
        return None, None
    try:
        call_id = str(UUID(str(data.get("call_id"))))
    except (TypeError, ValueError, AttributeError):
        return None, None

    room_name = f"group-call-{call_id}"
    if data.get("room_name") != room_name:
        return None, None
    return call_id, room_name


@socketio.on("entrar_live_turma")
def entrar_live_turma(data):
    sala_turma = data.get("sala") if isinstance(data, dict) else None
    usuario_id = get_user_id_from_cookie()
    if not sala_turma or not usuario_id:
        return {"ok": False, "erro": "Sala ou utilizador não informado"}

    membros_turma = Turma_Aula.query.filter(
        Turma_Aula.sala_Turma == sala_turma
    ).all()
    eh_membro = any(
        str(membro.id_aluno_Turma) == str(usuario_id)
        or str(membro.id_admin_Turma) == str(usuario_id)
        for membro in membros_turma
    )
    if not eh_membro:
        return {"ok": False, "erro": "Utilizador não pertence a esta turma"}

    agenda_id = data.get("agenda_id") if isinstance(data, dict) else None
    join_room(_sala_live(sala_turma))
    if not registrar_entrada_live(request.sid, sala_turma, agenda_id):
        leave_room(_sala_live(sala_turma))
        return {"ok": False, "erro": "Agendamento da live inválido"}
    return {"ok": True}


@socketio.on("sair_live_turma")
def sair_live_turma(data):
    sala_turma = data.get("sala") if isinstance(data, dict) else None
    if not sala_turma or not get_user_id_from_cookie():
        return {"ok": False, "erro": "Sala ou utilizador não informado"}

    sala_live = _sala_live(sala_turma)
    was_member = sala_live in socketio.server.rooms(request.sid, namespace="/")
    leave_room(sala_live)
    agenda_id = data.get("agenda_id") if isinstance(data, dict) else None
    registrar_saida_live(request.sid, sala_turma, was_member=was_member, agenda_id=agenda_id)
    return {"ok": True}


@socketio.on("chamada_grupo")
def chamada_grupo(data):
    try:
        salaTurma = data.get("sala")
        idRemitente = get_user_id_from_cookie()
        if not salaTurma or not idRemitente:
            return {"ok": False, "erro": "Sala ou remetente não informado"}

        agenda_id = data.get("agenda_id") if isinstance(data, dict) else None
        if agenda_id is not None:
            try:
                agenda_id = int(agenda_id)
            except (TypeError, ValueError):
                return {"ok": False, "erro": "Agendamento inválido"}
            agenda = Agendar_Live_Turma.query.filter_by(
                id=agenda_id,
                sala_turma_agenda=salaTurma,
                id_aluno_turma_agenda_live=str(idRemitente),
            ).first()
            if agenda is None:
                return {"ok": False, "erro": "Agendamento não pertence a esta live"}

        nossa_sala = Turma_Aula.query.filter(
            Turma_Aula.sala_Turma == salaTurma
        ).all()
        if not nossa_sala:
            return {"ok": False, "erro": "Turma não encontrada"}

        eh_administrador = any(
            str(aluno.id_admin_Turma) == str(idRemitente)
            for aluno in nossa_sala
        )
        if not eh_administrador:
            return {"ok": True, "ignorada": True, "alunos_notificados": 0}

        sala_live = _sala_live(salaTurma)
        alunos_notificados = 0
        alunos_online = 0
        destinatarios_notificados = set()
        for aluno in nossa_sala:
            id_aluno = str(aluno.id_aluno_Turma or "").strip()
            if (
                not id_aluno
                or id_aluno.lower() == "none"
                or id_aluno == str(idRemitente)
                or id_aluno in destinatarios_notificados
            ):
                continue

            if usuario_esta_na_sala(id_aluno, sala_live):
                destinatarios_notificados.add(id_aluno)
                continue

            dados_sala = {
                "nome_turma": aluno.nome_Turma,
                "imagem_perfil_Turma": aluno.imagem_perfil_Turma,
                "sala_Turma": aluno.sala_Turma,
                "id_agenda_live": agenda_id,
            }
            online = bool(usuarios_online.get(id_aluno))
            if online:
                socketio.emit("turma_ligar_aluno", dados_sala, room=id_aluno)
                alunos_online += 1

            push_enviado = enviar_notificacao_pushy(
                id_aluno,
                f"Live iniciada: {aluno.nome_Turma}",
                f"Uma live começou na turma {aluno.nome_Turma}.",
                {
                    "type": "live_started",
                    "notification_type": "live_turma",
                    "room": salaTurma,
                    "sala_Turma": salaTurma,
                    "nome_turma": aluno.nome_Turma,
                    "id_agenda_live": agenda_id,
                },
                sala_ativa=sala_live
            )
            destinatarios_notificados.add(id_aluno)
            if online or push_enviado:
                alunos_notificados += 1
        return {
            "ok": True,
            "alunos_online": alunos_online,
            "alunos_notificados": alunos_notificados
        }
    except Exception as erro:
        print(f"ouve um erro ao emitir a chamada para os alunos:{erro}")
        return {"ok": False, "erro": "Erro interno ao emitir a chamada"}


@socketio.on("chamada_voz_iniciar")
def chamada_voz_iniciar(data):
    id_remetente = _normalizar_id_usuario(get_user_id_from_cookie())
    if id_remetente is None:
        return {"ok": False, "erro": "Sessão expirada"}

    call_id, room_name = _identificar_sala_chamada(data)
    id_destinatario = _normalizar_id_usuario(
        data.get("recipient_id") if isinstance(data, dict) else None
    )
    if not call_id or id_destinatario is None or id_destinatario == id_remetente:
        return {"ok": False, "erro": "Destinatário ou chamada inválidos"}

    if not _amizade_ativa(id_remetente, id_destinatario):
        return {"ok": False, "erro": "Não é possível ligar para este usuário"}

    remetente = db.session.get(Usuario, id_remetente)
    destinatario = db.session.get(Usuario, id_destinatario)
    if not remetente or not destinatario:
        return {"ok": False, "erro": "Usuário não encontrado"}

    call_type = str(data.get("call_type") or data.get("callType") or "voice").lower()
    convite = {
        "call_id": call_id,
        "room_name": room_name,
        "caller_id": str(id_remetente),
        "caller_name": remetente.nome,
        "caller_photo": remetente.foto_usuario,
        "call_type": "video" if call_type == "video" else "voice",
        "sound": "default",
    }
    if usuarios_online.get(str(id_destinatario)):
        socketio.emit("chamada_voz_recebida", convite, room=str(id_destinatario))
        return {"ok": True, "delivery": "socket"}

    query = urlencode({
        "voice_call_id": call_id,
        "voice_room": room_name,
        "voice_caller": str(id_remetente),
        "voice_caller_name": remetente.nome,
    })
    push_enviado = enviar_notificacao_pushy(
        id_destinatario,
        f"{remetente.nome} está ligando",
        "Toque para atender à chamada de voz.",
        {
            "type": "voice_call",
            "notification_type": "chamada_voz",
            "sender_id": str(id_remetente),
            **convite,
            "call_type": convite["call_type"],
            "sound": "default",
            "url": f"{FRONTEND_PUBLIC_URL.rstrip('/')}/?{query}",
        },
    )
    if not push_enviado:
        return {
            "ok": False,
            "erro": "O usuário está offline e não foi possível enviar a notificação de chamada",
        }
    return {"ok": True, "delivery": "push"}


@socketio.on("chamada_voz_grupo_iniciar")
def chamada_voz_grupo_iniciar(data):
    id_remetente = _normalizar_id_usuario(get_user_id_from_cookie())
    if id_remetente is None:
        return {"ok": False, "erro": "Sessão expirada"}

    call_id, room_name = _identificar_sala_chamada_grupo(data)
    group_room = data.get("group_room") if isinstance(data, dict) else None
    if (
        not call_id
        or not isinstance(group_room, str)
        or not group_room.strip()
        or not user_can_access_turma_chat_room(id_remetente, group_room.strip())
    ):
        return {"ok": False, "erro": "Sala ou participante inválido"}

    turma = Turma_Aula.query.filter_by(
        sala_Turma=group_room.strip(),
        tipo_usuario_Turma="admin",
    ).first()
    remetente = db.session.get(Usuario, id_remetente)
    if turma is None or remetente is None:
        return {"ok": False, "erro": "Turma ou utilizador não encontrado"}

    call_type = str(data.get("call_type") or data.get("callType") or "voice").lower()
    convite = {
        "call_id": call_id,
        "room_name": room_name,
        "group_room": group_room.strip(),
        "group_name": turma.nome_Turma,
        "call_scope": "group",
        "caller_id": str(id_remetente),
        "caller_name": remetente.nome,
        "caller_photo": remetente.foto_usuario,
        "call_type": "video" if call_type == "video" else "voice",
        "sound": "default",
    }

    membros = Turma_Aula.query.filter_by(sala_Turma=group_room.strip()).all()
    destinatarios = set()
    online_notificados = 0
    push_notificados = 0
    for membro in membros:
        for valor_id in (membro.id_admin_Turma, membro.id_aluno_Turma):
            id_destinatario = _normalizar_id_usuario(valor_id)
            if (
                id_destinatario is None
                or id_destinatario == id_remetente
                or id_destinatario in destinatarios
            ):
                continue
            destinatarios.add(id_destinatario)
            id_destinatario_str = str(id_destinatario)
            if usuarios_online.get(id_destinatario_str):
                socketio.emit(
                    "chamada_voz_grupo_recebida",
                    convite,
                    room=id_destinatario_str,
                )
                online_notificados += 1
                continue

            query = urlencode({
                "voice_call_id": call_id,
                "voice_room": room_name,
                "voice_caller": str(id_remetente),
                "voice_caller_name": remetente.nome,
                "voice_call_scope": "group",
                "voice_group_room": group_room.strip(),
                "voice_group_name": turma.nome_Turma,
                "voice_call_type": convite["call_type"],
            })
            if enviar_notificacao_pushy(
                id_destinatario_str,
                f"Chamada na turma {turma.nome_Turma}",
                f"{remetente.nome} iniciou uma chamada de {convite['call_type']} na turma.",
                {
                    "type": "voice_call",
                    "notification_type": "chamada_voz",
                    "sender_id": str(id_remetente),
                    **convite,
                    "url": f"{FRONTEND_PUBLIC_URL.rstrip('/')}/?{query}",
                },
            ):
                push_notificados += 1

    return {
        "ok": True,
        "online_recipients": online_notificados,
        "push_recipients": push_notificados,
    }


@socketio.on("chamada_voz_grupo_encerrar")
def chamada_voz_grupo_encerrar(data):
    id_remetente = _normalizar_id_usuario(get_user_id_from_cookie())
    call_id, _ = _identificar_sala_chamada_grupo(data)
    group_room = data.get("group_room") if isinstance(data, dict) else None
    if (
        id_remetente is None
        or not call_id
        or not isinstance(group_room, str)
        or not user_can_access_turma_chat_room(id_remetente, group_room.strip())
    ):
        return {"ok": False, "erro": "Encerramento de chamada inválido"}

    membros = Turma_Aula.query.filter_by(sala_Turma=group_room.strip()).all()
    destinatarios = set()
    for membro in membros:
        for valor_id in (membro.id_admin_Turma, membro.id_aluno_Turma):
            id_destinatario = _normalizar_id_usuario(valor_id)
            if (
                id_destinatario is None
                or id_destinatario == id_remetente
                or id_destinatario in destinatarios
            ):
                continue
            destinatarios.add(id_destinatario)
            id_destinatario_str = str(id_destinatario)
            if usuarios_online.get(id_destinatario_str):
                socketio.emit(
                    "chamada_voz_grupo_encerrada",
                    {"call_id": call_id, "caller_id": str(id_remetente)},
                    room=id_destinatario_str,
                )
    return {"ok": True}


@socketio.on("responder_chamada_voz")
def responder_chamada_voz(data):
    id_destinatario = _normalizar_id_usuario(get_user_id_from_cookie())
    if id_destinatario is None:
        return {"ok": False, "erro": "Sessão expirada"}

    call_id, room_name = _identificar_sala_chamada(data)
    id_remetente = _normalizar_id_usuario(
        data.get("caller_id") if isinstance(data, dict) else None
    )
    resposta = data.get("response") if isinstance(data, dict) else None
    if (
        not call_id
        or id_remetente is None
        or resposta not in {"accepted", "rejected"}
        or not _amizade_ativa(id_remetente, id_destinatario)
    ):
        return {"ok": False, "erro": "Resposta de chamada inválida"}

    if usuarios_online.get(str(id_remetente)):
        outro_usuario = db.session.get(Usuario, id_destinatario)
        socketio.emit(
            "chamada_voz_status",
            {
                "call_id": call_id,
                "room_name": room_name,
                "status": resposta,
                "call_type": "video" if data.get("call_type") == "video" or data.get("callType") == "video" else "voice",
                "peer_id": str(id_destinatario),
                "peer_name": outro_usuario.nome if outro_usuario else "Usuário",
            },
            room=str(id_remetente),
        )
    return {"ok": True}


@socketio.on("encerrar_chamada_voz")
def encerrar_chamada_voz(data):
    id_remetente = _normalizar_id_usuario(get_user_id_from_cookie())
    call_id, room_name = _identificar_sala_chamada(data)
    id_destinatario = _normalizar_id_usuario(
        data.get("peer_id") if isinstance(data, dict) else None
    )
    if (
        id_remetente is None
        or not call_id
        or id_destinatario is None
        or not _amizade_ativa(id_remetente, id_destinatario)
    ):
        return {"ok": False, "erro": "Encerramento de chamada inválido"}

    if usuarios_online.get(str(id_destinatario)):
        socketio.emit(
            "chamada_voz_status",
            {
                "call_id": call_id,
                "room_name": room_name,
                "status": "ended",
                "peer_id": str(id_remetente),
            },
            room=str(id_destinatario),
        )
    return {"ok": True}
