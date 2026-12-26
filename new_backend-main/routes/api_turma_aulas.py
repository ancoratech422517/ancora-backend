from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import cast, func
from sqlalchemy.exc import IntegrityError

from models.database import (
    Adicionar_Nova_Aula,
    AulaVideoAdoro,
    AulaVideoComentario,
    AulaVideoVisualizacao,
    Usuario,
    Turma_Aula,
    db,
)
from service.turma_access import user_is_turma_member
from routes.websoket_conectUser import usuarios_online


turma_aulas_bp = Blueprint("turma_aulas", __name__, url_prefix="/api/turma")


@turma_aulas_bp.route(
    "/turmas/<int:id_admin_turma>/<path:nome_turma>/progresso",
    methods=["GET"],
)
def progresso_turma(id_admin_turma, nome_turma):
    try:
        usuario_id = int(g.principal["sub"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return jsonify({"error": "Sessão inválida"}), 401

    if not user_is_turma_member(usuario_id, id_admin_turma, nome_turma):
        return jsonify({"error": "Sem acesso a esta turma"}), 403

    memberships = Turma_Aula.query.filter(
        Turma_Aula.id_admin_Turma == id_admin_turma,
        Turma_Aula.nome_Turma == nome_turma,
    ).all()
    student_ids = {
        int(row.id_aluno_Turma)
        for row in memberships
        if str(row.id_aluno_Turma).isdigit()
        and int(row.id_aluno_Turma) != id_admin_turma
    }
    lessons = Adicionar_Nova_Aula.query.filter(
        Adicionar_Nova_Aula.nome_Turma == nome_turma,
        cast(Adicionar_Nova_Aula.id_admin_Turma, db.Text) == str(id_admin_turma),
    ).all()
    lesson_ids = [lesson.id for lesson in lessons]

    if not student_ids or not lesson_ids:
        return jsonify({
            "engagement": 0,
            "progress": 0,
            "completed_lessons": 0,
            "total_lessons": len(lesson_ids),
            "total_students": len(student_ids),
            "online_students": sum(str(student_id) in usuarios_online for student_id in student_ids),
        })

    capacity = len(student_ids) * len(lesson_ids)
    views = AulaVideoVisualizacao.query.filter(
        AulaVideoVisualizacao.aula_id.in_(lesson_ids),
        AulaVideoVisualizacao.usuario_id.in_(student_ids),
    ).all()
    likes = AulaVideoAdoro.query.filter(
        AulaVideoAdoro.aula_id.in_(lesson_ids),
        AulaVideoAdoro.usuario_id.in_(student_ids),
    ).all()
    comments = AulaVideoComentario.query.filter(
        AulaVideoComentario.aula_id.in_(lesson_ids),
        AulaVideoComentario.usuario_id.in_(student_ids),
    ).all()

    view_pairs = {(row.aula_id, row.usuario_id) for row in views}
    like_pairs = {(row.aula_id, row.usuario_id) for row in likes}
    comment_pairs = {(row.aula_id, row.usuario_id) for row in comments}
    online_students = sum(str(student_id) in usuarios_online for student_id in student_ids)

    view_ratio = len(view_pairs) / capacity
    like_ratio = len(like_pairs) / capacity
    comment_ratio = len(comment_pairs) / capacity
    presence_ratio = online_students / len(student_ids)
    progress = round(
        (view_ratio * 50 + like_ratio * 20 + comment_ratio * 20 + presence_ratio * 10) * 100
    )
    engagement = round(
        (view_ratio * 35 + like_ratio * 30 + comment_ratio * 25 + presence_ratio * 10) * 100
    )
    completed_lessons = sum(
        all((lesson_id, student_id) in view_pairs for student_id in student_ids)
        for lesson_id in lesson_ids
    )

    return jsonify({
        "engagement": min(100, engagement),
        "progress": min(100, progress),
        "completed_lessons": completed_lessons,
        "total_lessons": len(lesson_ids),
        "total_students": len(student_ids),
        "online_students": online_students,
    })


def _aula_autorizada(aula_id):
    try:
        usuario_id = int(g.principal["sub"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return None, None, (jsonify({"error": "Sessão inválida"}), 401)

    usuario = db.session.get(Usuario, usuario_id)
    if usuario is None:
        return None, None, (jsonify({"error": "Sessão inválida"}), 401)

    aula = db.session.get(Adicionar_Nova_Aula, aula_id)
    if aula is None:
        return None, None, (jsonify({"error": "Aula não encontrada"}), 404)

    try:
        admin_id = int(aula.id_admin_Turma)
    except (TypeError, ValueError):
        return None, None, (jsonify({"error": "Turma da aula inválida"}), 404)

    if not user_is_turma_member(usuario_id, admin_id, aula.nome_Turma or ""):
        return None, None, (jsonify({"error": "Sem acesso a esta aula"}), 403)

    return aula, usuario, None


def _engagement(aula, usuario_id):
    try:
        legacy_views = max(0, int(aula.quantidade_visualização_video or 0))
    except (TypeError, ValueError):
        legacy_views = 0
    try:
        legacy_likes = max(0, int(aula.quantidade_adoro_video or 0))
    except (TypeError, ValueError):
        legacy_likes = 0
    return {
        "views": legacy_views + AulaVideoVisualizacao.query.filter_by(aula_id=aula.id).count(),
        "likes": legacy_likes + AulaVideoAdoro.query.filter_by(aula_id=aula.id).count(),
        "liked": AulaVideoAdoro.query.filter_by(
            aula_id=aula.id,
            usuario_id=usuario_id,
        ).first() is not None,
        "comments": AulaVideoComentario.query.filter_by(aula_id=aula.id).count(),
    }


def _comentario_payload(comentario, usuario):
    return {
        "id": comentario.id,
        "author": usuario.nome,
        "photo": usuario.foto_usuario or "",
        "body": comentario.texto,
        "created_at": comentario.criado_em.isoformat() + "Z",
    }


@turma_aulas_bp.route("/aulas/<int:aula_id>/interacoes", methods=["GET"])
def buscar_interacoes_aula(aula_id):
    aula, usuario, error = _aula_autorizada(aula_id)
    if error:
        return error
    return jsonify(_engagement(aula, usuario.id))


@turma_aulas_bp.route("/aulas/<int:aula_id>/visualizacoes", methods=["POST"])
def registar_visualizacao_aula(aula_id):
    aula, usuario, error = _aula_autorizada(aula_id)
    if error:
        return error

    visualizacao = AulaVideoVisualizacao.query.filter_by(
        aula_id=aula.id,
        usuario_id=usuario.id,
    ).first()
    if visualizacao is None:
        try:
            db.session.add(
                AulaVideoVisualizacao(aula_id=aula.id, usuario_id=usuario.id)
            )
            db.session.commit()
        except IntegrityError:
            # Outra requisição pode ter registado a mesma visualização em simultâneo.
            db.session.rollback()
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Falha ao registar visualização da aula")
            return jsonify({"error": "Não foi possível registar a visualização"}), 500

    return jsonify({"views": _engagement(aula, usuario.id)["views"]})


@turma_aulas_bp.route("/aulas/<int:aula_id>/adoro", methods=["PUT"])
def atualizar_adoro_aula(aula_id):
    aula, usuario, error = _aula_autorizada(aula_id)
    if error:
        return error

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("liked"), bool):
        return jsonify({"error": "Estado do adoro inválido"}), 400

    adoracao = AulaVideoAdoro.query.filter_by(
        aula_id=aula.id,
        usuario_id=usuario.id,
    ).first()
    try:
        if data["liked"] and adoracao is None:
            db.session.add(AulaVideoAdoro(aula_id=aula.id, usuario_id=usuario.id))
        elif not data["liked"] and adoracao is not None:
            db.session.delete(adoracao)
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Falha ao atualizar adoro da aula")
        return jsonify({"error": "Não foi possível guardar o adoro"}), 500

    return jsonify({
        "liked": data["liked"],
        "likes": _engagement(aula, usuario.id)["likes"],
    })


@turma_aulas_bp.route("/aulas/<int:aula_id>/comentarios", methods=["GET", "POST"])
def comentarios_aula(aula_id):
    aula, usuario, error = _aula_autorizada(aula_id)
    if error:
        return error

    if request.method == "POST":
        data = request.get_json(silent=True)
        texto = data.get("body") if isinstance(data, dict) else None
        if not isinstance(texto, str) or not texto.strip() or len(texto.strip()) > 1000:
            return jsonify({"error": "O comentário deve ter entre 1 e 1000 caracteres"}), 400

        comentario = AulaVideoComentario(
            aula_id=aula.id,
            usuario_id=usuario.id,
            texto=texto.strip(),
        )
        try:
            db.session.add(comentario)
            db.session.commit()
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Falha ao publicar comentário na aula")
            return jsonify({"error": "Não foi possível publicar o comentário"}), 500

        return jsonify(_comentario_payload(comentario, usuario)), 201

    try:
        offset = max(0, int(request.args.get("offset", "0")))
        limit = min(100, max(1, int(request.args.get("limit", "50"))))
    except (TypeError, ValueError):
        return jsonify({"error": "Paginação inválida"}), 400

    comentarios = (
        db.session.query(AulaVideoComentario, Usuario)
        .join(Usuario, Usuario.id == AulaVideoComentario.usuario_id)
        .filter(AulaVideoComentario.aula_id == aula.id)
        .order_by(AulaVideoComentario.criado_em.desc(), AulaVideoComentario.id.desc())
        .offset(offset)
        .limit(limit + 1)
        .all()
    )
    has_more = len(comentarios) > limit
    comentarios = comentarios[:limit]
    return jsonify({
        "items": [_comentario_payload(comentario, autor) for comentario, autor in comentarios],
        "has_more": has_more,
        "next_offset": offset + len(comentarios),
        "total": AulaVideoComentario.query.filter_by(aula_id=aula.id).with_entities(
            func.count(AulaVideoComentario.id)
        ).scalar(),
    })
