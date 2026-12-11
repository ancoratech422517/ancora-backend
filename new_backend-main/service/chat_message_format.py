import json


def format_chat_message_preview(message):
    if not isinstance(message, str):
        return ""
    try:
        envelope = json.loads(message)
    except (TypeError, ValueError):
        return message

    if not isinstance(envelope, dict) or envelope.get("mimeType") != "product/card":
        return message

    try:
        product = json.loads(envelope.get("data") or "{}")
    except (TypeError, ValueError):
        product = {}
    if not isinstance(product, dict):
        product = {}

    return f"Produto: {product.get('nome') or envelope.get('fileName') or 'Produto'}"
