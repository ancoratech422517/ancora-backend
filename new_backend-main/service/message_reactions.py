from collections import defaultdict

from models.database import MenssagemReacao


def obter_reacoes_mensagens(mensagem_ids):
    ids_validos = {int(mensagem_id) for mensagem_id in mensagem_ids}
    if not ids_validos:
        return {}

    agrupadas = defaultdict(dict)
    reacoes = MenssagemReacao.query.filter(
        MenssagemReacao.mensagem_id.in_(ids_validos)
    ).order_by(
        MenssagemReacao.id.asc()
    ).all()

    for reacao in reacoes:
        por_emoji = agrupadas[reacao.mensagem_id]
        resumo = por_emoji.setdefault(
            reacao.emoji,
            {"emoji": reacao.emoji, "count": 0, "user_ids": []},
        )
        resumo["count"] += 1
        resumo["user_ids"].append(reacao.usuario_id)

    return {
        mensagem_id: list(resumo.values())
        for mensagem_id, resumo in agrupadas.items()
    }
