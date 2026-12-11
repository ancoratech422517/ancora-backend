from datetime import datetime
from models.database import Amigo, Menssagens, Usuario
from service.chat_message_format import format_chat_message_preview
from routes.websoket_conectUser import usuarios_online


class Meus_amigos:

  @staticmethod
  def Listar_todos_meus_amigos(usuario_id):
    meus_amigos = Amigo.query.filter(Amigo.id_usuario == usuario_id).all()

    lista_amigo = []

    for amigo in meus_amigos:
      estado_privado_usuario = False
      estado_bloqueado_usuario = False
      
      if amigo.condicao_estado_Trancar1 == f"Trancar_id_usuario_{usuario_id}" or amigo.condicao_estado_Trancar2 == f"Trancar_id_usuario_{usuario_id}":
          estado_privado_usuario = True
      
      if amigo.condicao_estado_Bloqueado1 == f"bloquear_usuario_{usuario_id}" or amigo.condicao_estado_Bloqueado2 == f"bloquear_usuario_{usuario_id}":
         estado_bloqueado_usuario = True
        

      # 1. Busca mensagens não lidas
      quantidade_menssagem_nao_lida = Menssagens.query.filter_by(
          id_remitente=amigo.id_amigo,
          nossa_sala=amigo.nossa_sala,
          lida=False,
      ).count()
      

      lastMensssage = ""
      HoraMenssagem = None  # Inicializa como None por segurança
      ultima_menssagem_remitente_id = None
      ultima_menssagem_lida = False

      try:
        ultima_menssagem = (
            Menssagens.query.filter(Menssagens.nossa_sala == amigo.nossa_sala)
            .order_by(Menssagens.id.desc())
            .first()
        )
        if ultima_menssagem:
          lastMensssage = format_chat_message_preview(ultima_menssagem.menssagem)
          HoraMenssagem = ultima_menssagem.data_envio
          ultima_menssagem_remitente_id = ultima_menssagem.id_remitente
          ultima_menssagem_lida = bool(ultima_menssagem.lida)
      except Exception as erro:
        print(f"ainda não foram criadas nenhuma menssagem nesta sala: {erro}")

      # 2. LÓGICA DE STATUS
      status = (
          "online" if str(amigo.id_amigo) in usuarios_online else "offline"
      )

      # BUSCAR A IMAGEM ACTUAL DO BANCO DE DADOS
      foto_amigo_actual = Usuario.query.filter(
          Usuario.id == amigo.id_amigo
      ).first()
      if foto_amigo_actual:
        amigo.foto_amigo = foto_amigo_actual.foto_usuario
      else:
        amigo.foto_amigo = ""

      lista_amigo.append({
          "id_amigo": amigo.id_amigo,
          "nossa_sala": amigo.nossa_sala,
          "nome": amigo.dados_amigo.nome,
          "foto_amigo": amigo.foto_amigo,
          "quantidade_menssagem_nao_lida": quantidade_menssagem_nao_lida,
          "status": status,
          "ultima_menssagem": lastMensssage,
          "ultima_menssagem_remitente_id": ultima_menssagem_remitente_id,
          "ultima_menssagem_lida": ultima_menssagem_lida,
          "HoraMenssagem": HoraMenssagem,
          "estado_privado_usuario":estado_privado_usuario,
          "estado_bloqueado_usuario":estado_bloqueado_usuario,
          "estado_excluido_usuario":False , 
          "telefone_amigo":amigo.dados_amigo.telefone
      })

    # --- ORDENAÇÃO PELO MAIS RECENTE (SEGURA) ---
    def parse_data(item):
      val = item["HoraMenssagem"]
      if val is None:
        return datetime.min
      # Se por acaso vier como string, converte para datetime de forma segura
      if isinstance(val, str):
        try:
          return datetime.fromisoformat(val.replace("Z", "+00:00"))
        except ValueError:
          return datetime.min
      return val

    lista_amigo.sort(key=parse_data, reverse=True)

    return lista_amigo
