from datetime import datetime, timezone
from email.policy import default
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import cast
from sqlalchemy.orm import foreign

db = SQLAlchemy()


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Usuario(db.Model):
    __tablename__ = 'usuarios'
    __table_args__ = (
        db.Index("uq_usuarios_codigo_convite", "codigo_convite", unique=True),
        db.Index("ix_usuarios_convidado_por_id", "convidado_por_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    telefone = db.Column(db.String(20), unique=True, nullable=False)
    senha_hash = db.Column(db.String(255), nullable=False)
    foto_usuario = db.Column(db.Text, nullable=False, default="none")
    foto_usuario_blurhash = db.Column(db.String(100), nullable=True)
    email = db.Column(db.Text, nullable=False)
    data_nascimento = db.Column(db.Text, nullable=False)
    continente = db.Column(db.Text, nullable=False, default="none")
    pais = db.Column(db.Text, nullable=False, default="none")
    provincia = db.Column(db.Text, nullable=False, default="none")
    capital = db.Column(db.Text, nullable=False, default="none")
    bairro = db.Column(db.Text, nullable=False, default="none")
    id_app_usuario_pushy = db.Column(db.Text, nullable=True)
    codigo_convite = db.Column(db.String(16), nullable=False)
    convidado_por_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", name="fk_usuarios_convidado_por_id", ondelete="SET NULL"),
        nullable=True,
    )

    # Criptografia assimétrica
    chave_publica = db.Column(db.Text, nullable=True) 
    data_criacao = db.Column(db.DateTime, default=datetime.utcnow, server_default=db.func.current_timestamp())


class EmailVerificationCode(db.Model):
    __tablename__ = "email_verification_codes"
    __table_args__ = (
        db.UniqueConstraint("email", "purpose", name="uq_email_verification_email_purpose"),
        db.Index("ix_email_verification_expires_at", "expires_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), nullable=False)
    purpose = db.Column(db.String(32), nullable=False)
    code_digest = db.Column(db.String(64), nullable=False)
    payload = db.Column(db.Text, nullable=True)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)


class Amizade(db.Model):
    __tablename__ = 'amizades'
    id = db.Column(db.Integer, primary_key=True)
    remetente_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)
    destinatario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    status = db.Column(db.String(20), default='pendente')
    data_criacao = db.Column(db.DateTime, server_default=db.func.current_timestamp())
    visualizada = db.Column(db.Boolean, default=False)
    foto_usuario = db.Column(db.Text, nullable=False, default="none")
    tipo_notificacao = db.Column(db.Text, nullable=False)
    imagem_produto = db.Column(db.Text, nullable=False, default="none")
    preco_produto = db.Column(db.Text, nullable=False, default="none")
    nome_produto = db.Column(db.Text, nullable=False, default="none")
    id_produto = db.Column(db.Text, nullable=False, default="none")
    valor_deposito = db.Column(db.Text  , default = "none")
    conta_deposito = db.Column(db.Text  , default = "none")
    id_turma_convite = db.Column(db.Text  , default = "none")
    nome_Turma = db.Column(db.Text  , default = "none")
    remetente = db.relationship('Usuario', foreign_keys=[remetente_id])
    destinatario = db.relationship('Usuario', foreign_keys=[destinatario_id])

class Amigo(db.Model):
    __tablename__ = "meus_amigos"
    id = db.Column(db.Integer, primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    id_amigo = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    nossa_sala = db.Column(db.String(100))
    foto_amigo = db.Column(db.Text, nullable=False, default="none")
    condicao_estado_Trancar1 = db.Column(db.Text, default="normal")
    condicao_estado_Trancar2 = db.Column(db.Text, default="normal")

    condicao_estado_Bloqueado1 = db.Column(db.Text , default = "none")
    condicao_estado_Bloqueado2 = db.Column(db.Text , default = "none")
    
    dados_amigo = db.relationship("Usuario", foreign_keys=[id_amigo])
    dados_usuario = db.relationship("Usuario", foreign_keys=[id_usuario])


class Menssagens(db.Model):
    __tablename__ = "menssagens"
    id = db.Column(db.Integer, primary_key=True)
    id_remitente = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    id_destinatario = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    nome_remitente = db.Column(db.String(100), nullable=False)
    nome_destinatario = db.Column(db.String(100), nullable=False)
    nossa_sala = db.Column(db.String(100), nullable=False, index=True)
    lida = db.Column(db.Boolean, default=False)
    tipo = db.Column(db.String(50))
    data_envio = db.Column(db.Text, default="")
    menssagem = db.Column(db.Text, nullable=False)
    file_url = db.Column(db.Text, nullable=True)
    public_id = db.Column(db.Text, nullable=True)
    file_name = db.Column(db.Text, nullable=True)
    mime_type = db.Column(db.Text, nullable=True)
    file_size = db.Column(db.Integer, nullable=True)
    reply_to_id = db.Column(db.Integer, nullable=True)
    reply_to_menssagem = db.Column(db.Text, nullable=True)
    reply_to_nome = db.Column(db.String(100), nullable=True)
    client_message_id = db.Column(db.String(80), nullable=True, unique=True, index=True)

    dados_remitente = db.relationship("Usuario", foreign_keys=[id_remitente])
    dados_destinatario = db.relationship("Usuario", foreign_keys=[id_destinatario])
    reacoes = db.relationship(
        "MenssagemReacao",
        back_populates="mensagem",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class MenssagemReacao(db.Model):
    __tablename__ = "menssagem_reacoes"
    __table_args__ = (
        db.UniqueConstraint(
            "mensagem_id",
            "usuario_id",
            name="uq_reacoes_mensagem_usuario",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    mensagem_id = db.Column(
        db.Integer,
        db.ForeignKey("menssagens.id", ondelete="CASCADE"),
        nullable=False,
    )
    usuario_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
    )
    emoji = db.Column(db.String(32), nullable=False)

    mensagem = db.relationship("Menssagens", back_populates="reacoes")
    usuario = db.relationship("Usuario")

class Registrar_produto(db.Model):
    __tablename__ = "Produto_usuario"
    id = db.Column(db.Integer, primary_key=True)
    nome_produto = db.Column(db.Text, nullable=False)
    descricao_produto = db.Column(db.Text, nullable=False)
    tipo_produto = db.Column(db.Text, nullable=False)
    preco_produto = db.Column(db.Text, nullable=False)
    quantidade_estoque = db.Column(db.Integer, nullable=True)
    url_imagem_produto = db.Column(db.Text, nullable=False)
    image_source_url = db.Column(db.Text, nullable=True)
    image_creator = db.Column(db.String(200), nullable=True)
    image_license = db.Column(db.String(120), nullable=True)
    seed_source = db.Column(db.String(255), nullable=True)
    nome_vendedor = db.Column(db.Text, nullable=False)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    preferencia_usuario = db.Column(db.Text, nullable=False, default="todos")
    avalicao_produto_estrela = db.Column(db.Text, nullable=False, default="0")
    visualizacao_produto = db.Column(db.Text, nullable=False, default="0")
    quantidade_encomenda_produto = db.Column(db.Text, nullable=False, default="0")
    quantidade_adoro_produto = db.Column(db.Text, nullable=False, default="0")
    url_imagem_produto_blurhash = db.Column(db.String(100), nullable=True)
    valor_antigo_produto = db.Column(db.Text, nullable=False, default="none")
    comentario_produto = db.Column(db.Text, nullable=False, default="none")
    Trafego_Pago = db.Column(db.Text, nullable=False, default="False")

    dados_usuario = db.relationship("Usuario", foreign_keys=[id_usuario])


class ImportacaoProdutos(db.Model):
    __tablename__ = "importacao_produtos"

    id = db.Column(db.String(36), primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False, index=True)
    produtos = db.Column(db.JSON, nullable=False)
    estado = db.Column(db.String(16), nullable=False, default="pendente")
    criado_em = db.Column(
        db.DateTime,
        nullable=False,
        default=_utcnow_naive,
        server_default=db.func.current_timestamp(),
    )


class Pedidos_Produto(db.Model):
    __tablename__ = "Pedidos_produtos"
    id = db.Column(db.Integer, primary_key=True)
    nome_produto = db.Column(db.Text, nullable=False)
    nome_cliente = db.Column(db.Text, nullable=False)
    preco_produto = db.Column(db.Text, nullable=False)
    id_cliente = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    id_vendedor = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    data_envio = db.Column(db.Text, default="")
    telefone_conta_cliente = db.Column(db.String(100), nullable=False)
    imagem_produto = db.Column(db.Text, nullable=False)
    estado_entraga = db.Column(db.Text, nullable=False, default="Pendente")
    pedido = db.Column(db.Text, nullable=False)

class Tabel_Reacao_Produto(db.Model):
    __tablename__ = "reacao_produto"
    id = db.Column(db.Integer, primary_key=True)
    
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    id_produto = db.Column(db.Text, nullable=False)  
    
    estado_visualizacao = db.Column(db.String(10), nullable=False, default="0")
    estado_adoro = db.Column(db.String(10), nullable=False, default="0")
    dados_usuario = db.relationship("Usuario", foreign_keys=[id_usuario])

class Sistema_Trafego_Pago(db.Model):
    __tablename__ = "sistema_trafego_pago"
    id = db.Column(db.Integer, primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    id_produto = db.Column(db.Integer, db.ForeignKey("Produto_usuario.id"), nullable=False)
    nome_produto = db.Column(db.Text, nullable=False)
    preco_produto = db.Column(db.Integer, nullable=False)
    url_imagem_produto = db.Column(db.Text, nullable=False)
    valor_envestido = db.Column(db.Integer, nullable=False)
    publico_alvo = db.Column(db.Text, nullable=False)
    meta_visualizacao = db.Column(db.Integer, nullable=False)
    menus_view_ativa = db.Column(db.Text, nullable=False, default="0")
    estado_propaganda = db.Column(db.Text, nullable=False, default="ativo")
    status_trafego = db.Column(db.Text, nullable=False, default="pendente")
    pais = db.Column(db.Text, nullable=False, default="none")
    provincia = db.Column(db.Text, nullable=False, default="none")
    capital = db.Column(db.Text, nullable=False, default="none")
    bairro = db.Column(db.Text, nullable=False, default="none")
    tipo_produto = db.Column(db.Text, nullable=False)
    nome_usuario = db.Column(db.Text, nullable=False)
    telefone_usuario = db.Column(db.Text, nullable=False)
    satisfacao_cliente = db.Column(db.Text, nullable=False, default="none")
    tipo_trafego = db.Column(db.Text, nullable=False, default="none")
    data_registro_trafego = db.Column(db.DateTime, server_default=db.func.current_timestamp())

class Carteira_Digital_Depositar(db.Model):
    __tablename__ = "carteira_digital"
    id = db.Column(db.Integer, primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    numero_conta = db.Column(db.Integer, nullable=False)
    valor_sacar_conta = db.Column(db.Integer, nullable=False)
class Cliente_vendedor(db.Model):
    __tablename__ = "Tabela_cliente_vendedor"
    id = db.Column(db.Integer , primary_key = True)
    id_vendedor = db.Column(db.Text  , default = "none")
    id_cliente = db.Column(db.Text  , default = "none")
    nome_cliente = db.Column(db.Text  , default = "none")
    nome_produto = db.Column(db.Text  , default = "none")
    data_registro = db.Column(db.DateTime , server_default = db.func.current_timestamp())
    #esta tabela serve para registrar os clientes de cada vendedor com base nas compras realizadas


class CRMRegistro(db.Model):
    """Registos do CRM, isolados por conta autenticada."""
    __tablename__ = "crm_registros"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
    )
    recurso = db.Column(db.String(32), nullable=False)
    dados = db.Column(db.JSON, nullable=False)
    criado_em = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        server_default=db.func.current_timestamp(),
    )
    atualizado_em = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        server_default=db.func.current_timestamp(),
    )

    __table_args__ = (
        db.Index("ix_crm_registros_user_recurso", "user_id", "recurso"),
    )


class AssistantActionExecution(db.Model):
    """Idempotency record for confirmed assistant actions."""
    __tablename__ = "assistant_action_executions"

    action_id = db.Column(db.String(32), primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    result = db.Column(db.JSON, nullable=False)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        server_default=db.func.current_timestamp(),
    )


class Turma_Aula (db.Model):
    __tablename__ = "Turma_Aula"
    id = db.Column(db.Integer , primary_key = True)
    id_admin_Turma = db.Column(db.Integer , db.ForeignKey("usuarios.id"), nullable=False)
    nome_Turma = db.Column(db.Text  , default = "None")
    tipo_usuario_Turma = db.Column(db.Text  , default = "None")
    id_aluno_Turma = db.Column(db.Text  , default = 0)
    sala_Turma = db.Column(db.Text ,  )
    imagem_perfil_Turma = db.Column(db.Text  , default = "None")
    imagem_perfil_Turma_blurhash = db.Column(db.String(100), nullable=True)
    data_criacao_Turma = db.Column(db.DateTime, default=datetime.utcnow, server_default=db.func.current_timestamp())
    url_video_Turma = db.Column(db.Text  , default = "None")
    Titulo_video_Turma = db.Column(db.Text  , default = "None")
    licao_video_Turma = db.Column(db.Text  , default = "None")
    adoro_video_Turma = db.Column(db.Text  , default = "0")
    visto_video_Turma = db.Column(db.Text  , default = "0")
    comentario_video_Turma = db.Column(db.Text  , default = "None")
    avaliacao_video_Turma = db.Column(db.Text  , default = "0")
    descricao_video_Turma = db.Column(db.Text  , default = "None")
    
    dados_usuario = db.relationship(
        "Usuario",
        primaryjoin=lambda: foreign(Turma_Aula.id_aluno_Turma) == cast(Usuario.id, db.Text),
        foreign_keys=lambda: [Turma_Aula.id_aluno_Turma],
    )


class Agendar_Live_Turma(db.Model):
    __tablename__ = "Agendar_Live_Turma"
    id = db.Column(db.Integer , primary_key = True)
    nome_turma_agenda = db.Column(db.Text  , default = "none")
    sala_turma_agenda = db.Column(db.Text  , default = "none")
    data_hora_agenda_live = db.Column(db.Text  , default = "none")
    id_aluno_turma_agenda_live = db.Column(db.Text  , default = "none")
    status_agenda_live = db.Column(db.Text ,  default = "pendente")
    tema_agenda_live = db.Column(db.Text , default = "none")
    live_vazia_em = db.Column(db.DateTime, nullable=True, index=True)


class Adicionar_Nova_Aula(db.Model):
    __tablename__ = "adicionar_nova_aula"
    id = db.Column(db.Integer , primary_key = True)
    nome_Turma = db.Column(db.Text , default = "none")
    id_admin_Turma = db.Column(db.Text ,  default = "none")
    tema_video = db.Column(db.Text , default = "none")
    video = db.Column(db.Text ,  default = "none")
    numero_aula = db.Column(db.Integer, nullable=True)
    modulo_aula = db.Column(db.Text, nullable=False, default="")
    descricao_aula = db.Column(db.Text, nullable=False, default="")
    objetivos_aula = db.Column(db.Text, nullable=False, default="")
    codigo_aula = db.Column(db.Text, nullable=False, default="")
    duracao_segundos = db.Column(db.Integer, nullable=True)
    quantidade_visualização_video = db.Column(db.Text , default = "none")
    quantidade_adoro_video = db.Column(db.Text , default = "none")


class AulaVideoVisualizacao(db.Model):
    __tablename__ = "aula_video_visualizacoes"
    __table_args__ = (
        db.UniqueConstraint(
            "aula_id",
            "usuario_id",
            name="uq_aula_video_visualizacao_usuario",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    aula_id = db.Column(
        db.Integer,
        db.ForeignKey("adicionar_nova_aula.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    usuario_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    criado_em = db.Column(
        db.DateTime,
        nullable=False,
        default=_utcnow_naive,
        server_default=db.func.current_timestamp(),
    )


class AulaVideoAdoro(db.Model):
    __tablename__ = "aula_video_adoros"
    __table_args__ = (
        db.UniqueConstraint("aula_id", "usuario_id", name="uq_aula_video_adoro_usuario"),
    )

    id = db.Column(db.Integer, primary_key=True)
    aula_id = db.Column(
        db.Integer,
        db.ForeignKey("adicionar_nova_aula.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    usuario_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    criado_em = db.Column(
        db.DateTime,
        nullable=False,
        default=_utcnow_naive,
        server_default=db.func.current_timestamp(),
    )


class AulaVideoComentario(db.Model):
    __tablename__ = "aula_video_comentarios"

    id = db.Column(db.Integer, primary_key=True)
    aula_id = db.Column(
        db.Integer,
        db.ForeignKey("adicionar_nova_aula.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    usuario_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    texto = db.Column(db.String(1000), nullable=False)
    criado_em = db.Column(
        db.DateTime,
        nullable=False,
        default=_utcnow_naive,
        server_default=db.func.current_timestamp(),
        index=True,
    )


class Adicionar_dados_estado(db.Model):
    __tablename__ = "Dados_Estado"
    id = db.Column(db.Integer , primary_key = True)
    id_usuario = db.Column(db.Integer , nullable = False)
    dados_estado = db.Column(db.Text , nullable = False)
    descricao_dados = db.Column(db.Text , default = "none")
    visualizacao_dados = db.Column(db.Integer , default = 0)
    adoro_dados = db.Column(db.Integer , default = 0)
    tipo_estado = db.Column(db.Text , default = "none")
    nome_usuario_estado = db.Column(db.Text , default = "none")
    foto_usuario_estado = db.Column(db.Text , default = "none")
    media_blurhash = db.Column(db.String(100), nullable=True)
    criado_em = db.Column(
        db.DateTime,
        nullable=True,
        default=_utcnow_naive,
        server_default=db.func.current_timestamp(),
        index=True,
    )


class SocialPost(db.Model):
    __tablename__ = "social_posts"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    texto = db.Column(db.Text, nullable=False, default="")
    media_url = db.Column(db.Text, nullable=True)
    media_type = db.Column(db.String(16), nullable=True)
    media_blurhash = db.Column(db.String(100), nullable=True)
    localizacao = db.Column(db.String(120), nullable=True)
    criado_em = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, server_default=db.func.current_timestamp(), index=True)


class SocialLike(db.Model):
    __tablename__ = "social_likes"

    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey("social_posts.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    criado_em = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, server_default=db.func.current_timestamp())

    __table_args__ = (db.UniqueConstraint("post_id", "user_id", name="uq_social_like_post_user"),)


class SocialComment(db.Model):
    __tablename__ = "social_comments"

    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey("social_posts.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    texto = db.Column(db.String(1000), nullable=False)
    criado_em = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, server_default=db.func.current_timestamp())


class SocialBookmark(db.Model):
    __tablename__ = "social_bookmarks"

    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey("social_posts.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    criado_em = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, server_default=db.func.current_timestamp())

    __table_args__ = (db.UniqueConstraint("post_id", "user_id", name="uq_social_bookmark_post_user"),)


class SocialFollow(db.Model):
    __tablename__ = "social_follows"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    followed_user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    criado_em = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, server_default=db.func.current_timestamp())

    __table_args__ = (
        db.UniqueConstraint("user_id", "followed_user_id", name="uq_social_follow_user_target"),
        db.CheckConstraint("user_id != followed_user_id", name="ck_social_follow_not_self"),
    )


class SocialStory(db.Model):
    __tablename__ = "social_stories"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    texto = db.Column(db.String(500), nullable=False, default="")
    media_url = db.Column(db.Text, nullable=True)
    media_type = db.Column(db.String(16), nullable=True)
    media_blurhash = db.Column(db.String(100), nullable=True)
    criado_em = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, server_default=db.func.current_timestamp(), index=True)
    expira_em = db.Column(db.DateTime, nullable=False, index=True)


class SocialStoryView(db.Model):
    __tablename__ = "social_story_views"

    id = db.Column(db.Integer, primary_key=True)
    story_id = db.Column(db.Integer, db.ForeignKey("social_stories.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    visto_em = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, server_default=db.func.current_timestamp())

    __table_args__ = (db.UniqueConstraint("story_id", "user_id", name="uq_social_story_view_user"),)
    

class RefreshSession(db.Model):
    __tablename__ = "refresh_sessions"

    jti = db.Column(db.String(80), primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    revoked_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=_utcnow_naive,
        server_default=db.func.current_timestamp(),
    )


class WalletDeposit(db.Model):
    __tablename__ = "wallet_deposits"
    __table_args__ = (
        db.UniqueConstraint("reference_id", name="uq_wallet_deposit_reference"),
        db.UniqueConstraint("provider_transaction_id", name="uq_wallet_deposit_provider_transaction"),
        db.Index("ix_wallet_deposit_user_created", "user_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
    )
    reference_id = db.Column(db.String(80), nullable=False)
    provider_transaction_id = db.Column(db.String(120), nullable=True)
    amount = db.Column(db.Numeric(18, 2), nullable=False)
    currency = db.Column(db.String(3), nullable=False, default="AOA")
    payment_method = db.Column(db.String(32), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="PENDING")
    checkout_url = db.Column(db.Text, nullable=True)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=_utcnow_naive,
        server_default=db.func.current_timestamp(),
    )
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=_utcnow_naive,
        onupdate=_utcnow_naive,
        server_default=db.func.current_timestamp(),
    )


class WalletLedgerEntry(db.Model):
    __tablename__ = "wallet_ledger_entries"
    __table_args__ = (
        db.UniqueConstraint("deposit_id", name="uq_wallet_ledger_deposit"),
        db.Index("ix_wallet_ledger_user_created", "user_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
    )
    deposit_id = db.Column(
        db.Integer,
        db.ForeignKey("wallet_deposits.id", ondelete="CASCADE"),
        nullable=False,
    )
    entry_type = db.Column(db.String(20), nullable=False, default="DEPOSIT")
    amount = db.Column(db.Numeric(18, 2), nullable=False)
    currency = db.Column(db.String(3), nullable=False, default="AOA")
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=_utcnow_naive,
        server_default=db.func.current_timestamp(),
    )


class WalletMovement(db.Model):
    __tablename__ = "wallet_movements"
    __table_args__ = (
        db.UniqueConstraint("reference_id", name="uq_wallet_movement_reference"),
        db.Index("ix_wallet_movement_users_created", "sender_id", "recipient_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    reference_id = db.Column(db.String(80), nullable=False)
    sender_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
    )
    recipient_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="SET NULL"),
        nullable=True,
    )
    account_phone = db.Column(db.String(20), nullable=False)
    movement_type = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Numeric(18, 2), nullable=False)
    currency = db.Column(db.String(3), nullable=False, default="AOA")
    status = db.Column(db.String(20), nullable=False, default="COMPLETED")
    processed_by = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id", ondelete="SET NULL"),
        nullable=True,
    )
    processed_at = db.Column(db.DateTime, nullable=True)
    payout_reference = db.Column(db.String(120), nullable=True)
    admin_note = db.Column(db.String(500), nullable=True)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=_utcnow_naive,
        server_default=db.func.current_timestamp(),
    )
