from flask import Blueprint, current_app, g, jsonify
from sqlalchemy import cast, func

from models.database import Adicionar_Nova_Aula, AulaVideoVisualizacao, db
from service.turma_access import user_is_turma_member

Buscar_Video_Turma = Blueprint("buscar_video_turma" , __name__)


@Buscar_Video_Turma.route("/buscar_video_turma/<nome_turma>/<id_admin_turma>" , methods = ["GET"])
def buscar_video_turma(nome_turma , id_admin_turma):
    try:
        try:
            user_id = int(g.principal["sub"])
            admin_id = int(id_admin_turma)
        except (KeyError, TypeError, ValueError):
            return jsonify({"error": "Sessão ou turma inválida"}), 401
        if not user_is_turma_member(user_id, admin_id, nome_turma):
            return jsonify({"error": "Sem acesso a esta turma"}), 403
        videos_turma = Adicionar_Nova_Aula.query.filter(
            Adicionar_Nova_Aula.nome_Turma == nome_turma,
            cast(Adicionar_Nova_Aula.id_admin_Turma, db.Text) == str(admin_id)
        ).order_by(
            Adicionar_Nova_Aula.numero_aula.is_(None),
            Adicionar_Nova_Aula.numero_aula.asc(),
            Adicionar_Nova_Aula.id.asc(),
        ).all()
        
        if not videos_turma:
            return jsonify([])
        else:
            lesson_ids = [video.id for video in videos_turma]
            view_counts = dict(
                db.session.query(
                    AulaVideoVisualizacao.aula_id,
                    func.count(AulaVideoVisualizacao.id),
                )
                .filter(AulaVideoVisualizacao.aula_id.in_(lesson_ids))
                .group_by(AulaVideoVisualizacao.aula_id)
                .all()
            )
            videos = []
            for video in videos_turma:
                item = {
                    "id_aula": video.id,
                    "nome_turma": video.nome_Turma,
                    "id_admin_turma": video.id_admin_Turma,
                    "url_video": video.video,
                    "tema_video": video.tema_video,
                    "numero_aula": video.numero_aula,
                    "modulo_aula": video.modulo_aula or "",
                    "descricao_aula": video.descricao_aula or "",
                    "objetivos_aula": video.objetivos_aula or "",
                    "codigo_aula": video.codigo_aula or "",
                    "duracao_segundos": video.duracao_segundos,
                    "visualizacoes": view_counts.get(video.id, 0),
                }
                videos.append(item)
            return jsonify(videos)
    except Exception:
        current_app.logger.exception("Falha ao carregar aulas da turma")
        return jsonify({"error": "Erro ao carregar as aulas"}), 500
