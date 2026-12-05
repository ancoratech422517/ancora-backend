import { useUserStore } from "../../../useUseSotore";

export async function iniciarChamadaVoz({ socket, dadosUsuario, destinatario, tipo = "voice" }) {
  const store = useUserStore.getState();
  if (store.chamadaVozAtiva) return;

  if (!socket?.connected || !dadosUsuario?.id || !destinatario?.id_amigo) {
    store.setChamadaVozAtiva({
      direction: "outgoing",
      status: "error",
      type: tipo,
      error: "Não foi possível iniciar a chamada. Verifique a conexão e o usuário selecionado.",
    });
    return;
  }

  const callId = crypto.randomUUID();
  const call = {
    callId,
    roomName: `voice-${callId}`,
    direction: "outgoing",
    status: "ringing",
    type: tipo === "video" ? "video" : "voice",
    peerId: String(destinatario.id_amigo),
    authorizationPeerId: String(destinatario.id_amigo),
    pendingPeerIds: [String(destinatario.id_amigo)],
    acceptedPeerIds: [],
    remoteParticipantIdentities: [],
    peerName: destinatario.nome_amigo || "Usuário",
    peerPhoto: destinatario.foto_amigo,
  };
  store.setChamadaVozAtiva(call);

  try {
    const resposta = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error("Tempo esgotado ao iniciar a chamada.")), 10000);
      socket.emit("chamada_voz_iniciar", {
        call_id: callId,
        room_name: call.roomName,
        recipient_id: call.peerId,
        call_type: call.type,
      }, (resultado) => {
        clearTimeout(timeout);
        if (!resultado?.ok) {
          reject(new Error(resultado?.erro || "Não foi possível iniciar a chamada."));
          return;
        }
        resolve(resultado);
      });
    });

    if (!resposta?.ok) throw new Error("O servidor não confirmou a chamada.");
  } catch (erro) {
    const atual = useUserStore.getState().chamadaVozAtiva;
    if (atual?.callId === callId) {
      store.setChamadaVozAtiva({ ...atual, status: "error", error: erro.message });
    }
  }
}

export async function iniciarChamadaGrupo({ socket, dadosUsuario, turma, tipo = "voice" }) {
  const store = useUserStore.getState();
  if (store.chamadaVozAtiva) return;

  if (!socket?.connected || !dadosUsuario?.id || !turma?.nossa_sala) {
    store.setChamadaVozAtiva({
      direction: "outgoing",
      status: "error",
      type: tipo,
      error: "Não foi possível iniciar a chamada. Verifique a conexão e a turma selecionada.",
    });
    return;
  }

  const callId = crypto.randomUUID();
  const call = {
    callId,
    roomName: `group-call-${callId}`,
    groupRoom: turma.nossa_sala,
    isGroupCall: true,
    direction: "outgoing",
    status: "ringing",
    type: tipo === "video" ? "video" : "voice",
    peerId: null,
    authorizationPeerId: null,
    pendingPeerIds: [],
    acceptedPeerIds: [],
    remoteParticipantIdentities: [],
    peerName: turma.nome_amigo || "Turma",
    peerPhoto: turma.foto_amigo,
  };
  store.setChamadaVozAtiva(call);

  try {
    await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error("Tempo esgotado ao iniciar a chamada.")), 10000);
      socket.emit("chamada_voz_grupo_iniciar", {
        call_id: callId,
        room_name: call.roomName,
        group_room: call.groupRoom,
        call_type: call.type,
      }, (resposta) => {
        clearTimeout(timeout);
        if (!resposta?.ok) {
          reject(new Error(resposta?.erro || "Não foi possível iniciar a chamada da turma."));
          return;
        }
        resolve(resposta);
      });
    });

    const atual = useUserStore.getState().chamadaVozAtiva;
    if (atual?.callId === callId) {
      store.setChamadaVozAtiva({ ...atual, status: "connecting" });
    }
  } catch (erro) {
    const atual = useUserStore.getState().chamadaVozAtiva;
    if (atual?.callId === callId) {
      store.setChamadaVozAtiva({ ...atual, status: "error", error: erro.message });
    }
  }
}

export function chamadaRecebidaDePush(notificacao) {
  const payload = notificacao?.data && typeof notificacao.data === "object"
    ? { ...notificacao, ...notificacao.data }
    : notificacao;
  if (!payload || (
    payload.type !== "voice_call"
    && payload.notification_type !== "chamada_voz"
  )) return false;

  const callId = payload.call_id || payload.voice_call_id;
  const roomName = payload.room_name || payload.voice_room;
  const callerId = payload.caller_id || payload.sender_id || payload.voice_caller;
  const callType = payload.call_type || payload.callType || "voice";
  const groupRoom = payload.group_room || payload.voice_group_room;
  const isGroupCall = payload.call_scope === "group" && Boolean(groupRoom);
  if (!callId || !roomName || !callerId) {
    console.error("Notificação de chamada de voz incompleta:", payload);
    return false;
  }

  const store = useUserStore.getState();
  store.setChamadaVozAtiva({
    callId,
    roomName,
    direction: "incoming",
    status: "ringing",
    type: callType === "video" ? "video" : "voice",
    isGroupCall,
    groupRoom: isGroupCall ? groupRoom : undefined,
    peerId: String(callerId),
    authorizationPeerId: isGroupCall ? null : String(callerId),
    pendingPeerIds: isGroupCall ? [] : [String(callerId)],
    acceptedPeerIds: [],
    remoteParticipantIdentities: [],
    peerName: isGroupCall
      ? payload.group_name || payload.voice_group_name || "Turma"
      : payload.caller_name || payload.voice_caller_name || "Usuário",
    peerPhoto: payload.caller_photo,
  });
  store.tocarSomChamada();
  return true;
}
