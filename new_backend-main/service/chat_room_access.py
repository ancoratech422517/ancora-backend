from sqlalchemy import or_

from models.database import Turma_Aula


def user_can_access_turma_chat_room(user_id: int, room: str) -> bool:
    return Turma_Aula.query.filter(
        Turma_Aula.sala_Turma == room,
        or_(
            Turma_Aula.id_admin_Turma == user_id,
            Turma_Aula.id_aluno_Turma == str(user_id),
        ),
    ).first() is not None
