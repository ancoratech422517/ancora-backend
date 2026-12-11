import json
import uuid
from datetime import datetime

from service.chat_message_queue import enfileirar_mensagem_chat


def build_product_card_message(product, seller):
    image_url = product.url_imagem_produto or ""
    if image_url.strip().lower() in {"none", "null", "undefined"}:
        image_url = ""
    card = {
        "type": "product_card",
        "productId": product.id,
        "nome": product.nome_produto,
        "descricao": product.descricao_produto,
        "preco": product.preco_produto,
        "preco_antigo": product.valor_antigo_produto,
        "tipo": product.tipo_produto,
        "quantidade_estoque": product.quantidade_estoque,
        "imagem": image_url,
        "url_imagem_produto": image_url,
        "url_imagem_produto_blurhash": product.url_imagem_produto_blurhash,
        "image_source_url": product.image_source_url,
        "image_creator": product.image_creator,
        "image_license": product.image_license,
        "id_usuario": product.id_usuario,
        "nome_vendedor": product.nome_vendedor or seller.nome,
        "foto_vendedor": seller.foto_usuario,
        "avalicao_produto_estrela": product.avalicao_produto_estrela,
        "visualizacao_produto": product.visualizacao_produto,
        "quantidade_encomenda_produto": product.quantidade_encomenda_produto,
        "quantidade_adoro_produto": product.quantidade_adoro_produto,
    }
    return json.dumps(
        {
            "mimeType": "product/card",
            "fileName": product.nome_produto or "Produto",
            "fileUrl": image_url,
            "data": json.dumps(card, ensure_ascii=False, separators=(",", ":")),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def enqueue_product_card_message(product, sender, recipient, room):
    message = build_product_card_message(product, recipient)
    if len(message) > 10_000:
        raise ValueError("Os dados do produto excedem o limite permitido para uma mensagem.")

    queued_message = {
        "client_message_id": uuid.uuid4().hex,
        "nossa_sala": room,
        "menssagem": message,
        "id_remitente": sender.id,
        "nome_remitente": sender.nome,
        "id_destinatario": recipient.id,
        "nome_destinatario": recipient.nome,
        "data_envio": datetime.now().strftime("%H:%M"),
        "lida": False,
        "tipo": "texto",
    }
    message_id = enfileirar_mensagem_chat(queued_message)
    return {**queued_message, "message_id": message_id}
