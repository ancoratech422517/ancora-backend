from flask import Blueprint, g, jsonify, request
from sqlalchemy import Integer, cast, func, select

from models.database import Registrar_produto, Tabel_Reacao_Produto, Usuario, db


Todos_produtos = Blueprint("Todos_produtos", __name__)
DEFAULT_PAGE_SIZE = 30
MAX_PAGE_SIZE = 100


def _produto_para_json(row):
    produto, foto_vendedor, foto_vendedor_blurhash, estado_adoro = row
    return {
        "id": produto.id,
        "nome_produto": produto.nome_produto,
        "descricao_produto": produto.descricao_produto,
        "tipo_produto": produto.tipo_produto,
        "preco_produto": produto.preco_produto,
        "quantidade_estoque": produto.quantidade_estoque,
        "url_imagem_produto": produto.url_imagem_produto,
        "url_imagem_produto_blurhash": produto.url_imagem_produto_blurhash,
        "image_source_url": produto.image_source_url,
        "image_creator": produto.image_creator,
        "image_license": produto.image_license,
        "id_usuario": produto.id_usuario,
        "nome_vendedor": produto.nome_vendedor,
        "foto_vendedor": foto_vendedor,
        "foto_vendedor_blurhash": foto_vendedor_blurhash,
        "avalicao_produto_estrela": produto.avalicao_produto_estrela,
        "visualizacao_produto": produto.visualizacao_produto,
        "quantidade_encomenda_produto": produto.quantidade_encomenda_produto,
        "quantidade_adoro_produto": produto.quantidade_adoro_produto,
        "valor_antigo_produto": produto.valor_antigo_produto,
        "estado_adoro": (
            "True" if estado_adoro not in (None, "0", 0) else "False"
        ),
    }


def _page_parameters():
    try:
        page_size = int(request.args.get("limit", DEFAULT_PAGE_SIZE))
        cursor = request.args.get("cursor")
        cursor = int(cursor) if cursor is not None else None
    except (TypeError, ValueError):
        return None, None

    if not 1 <= page_size <= MAX_PAGE_SIZE or (cursor is not None and cursor < 1):
        return None, None
    return page_size, cursor


@Todos_produtos.route("/buscar_todos_produtos/<int:id_usuario>", methods=["GET"])
def buscar_todos_produtos(id_usuario):
    if str(id_usuario) != g.principal["sub"]:
        return jsonify({"error": "Sem permissão para consultar estas reações"}), 403

    paginated = "limit" in request.args or "cursor" in request.args
    if paginated:
        page_size, cursor = _page_parameters()
        if page_size is None:
            return jsonify({"error": "Parâmetros de paginação inválidos."}), 400

    try:
        estado_adoro = (
            select(Tabel_Reacao_Produto.estado_adoro)
            .where(
                cast(Tabel_Reacao_Produto.id_produto, Integer) == Registrar_produto.id,
                Tabel_Reacao_Produto.id_usuario == id_usuario,
            )
            .order_by(Tabel_Reacao_Produto.id.desc())
            .limit(1)
            .scalar_subquery()
        )
        query = db.session.query(
            Registrar_produto,
            Usuario.foto_usuario,
            Usuario.foto_usuario_blurhash,
            estado_adoro,
        ).join(
            Usuario, Registrar_produto.id_usuario == Usuario.id
        )

        if not paginated:
            resultados = query.order_by(Registrar_produto.id.desc()).all()
            return jsonify([_produto_para_json(row) for row in resultados]), 200

        total = db.session.query(
            func.count(Registrar_produto.id)
        ).join(
            Usuario, Registrar_produto.id_usuario == Usuario.id
        ).scalar() or 0
        categories = [
            {"tipo_produto": name or "Sem categoria", "quantidade": count}
            for name, count in db.session.query(
                Registrar_produto.tipo_produto,
                func.count(Registrar_produto.id),
            ).join(
                Usuario, Registrar_produto.id_usuario == Usuario.id
            ).group_by(
                Registrar_produto.tipo_produto
            ).order_by(
                Registrar_produto.tipo_produto
            ).all()
        ]

        if cursor is not None:
            query = query.filter(Registrar_produto.id < cursor)
        resultados = query.order_by(
            Registrar_produto.id.desc()
        ).limit(page_size + 1).all()

        has_more = len(resultados) > page_size
        resultados = resultados[:page_size]
        produtos = [_produto_para_json(row) for row in resultados]
        next_cursor = resultados[-1][0].id if has_more and resultados else None
        return jsonify({
            "produtos": produtos,
            "total": total,
            "categorias": categories,
            "has_more": has_more,
            "next_cursor": next_cursor,
        }), 200
    except Exception as erro:
        db.session.rollback()
        print(f"Erro ao buscar todos os produtos: {erro}")
        return jsonify({"erro": "Erro interno no servidor"}), 500
