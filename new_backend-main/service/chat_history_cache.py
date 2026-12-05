import json
import logging

from redis.exceptions import RedisError

from redis_client import get_redis


logger = logging.getLogger(__name__)
CHAT_HISTORY_CACHE_TTL = 60


def _cache_key(room_id):
    return f"ancora:chat:history:{room_id}"


def get_chat_history(room_id):
    client = get_redis()
    if client is None:
        return None

    try:
        cached = client.get(_cache_key(room_id))
    except RedisError:
        logger.warning("Redis indisponível ao ler cache do histórico de chat.")
        return None

    if cached is None:
        return None

    try:
        messages = json.loads(cached)
    except (TypeError, ValueError):
        logger.warning("Cache de histórico inválido para a conversa %s.", room_id)
        return None

    return messages if isinstance(messages, list) else None


def set_chat_history(room_id, messages):
    client = get_redis()
    if client is None:
        return

    try:
        serialized = json.dumps(messages, ensure_ascii=False, separators=(",", ":"))
        if len(serialized.encode("utf-8")) <= 1_000_000:
            client.setex(_cache_key(room_id), CHAT_HISTORY_CACHE_TTL, serialized)
    except (RedisError, TypeError, ValueError):
        logger.warning("Não foi possível guardar o histórico de chat no Redis.")


def invalidate_chat_history(room_id):
    client = get_redis()
    if client is None:
        return

    try:
        client.delete(_cache_key(room_id))
    except RedisError:
        logger.warning("Não foi possível invalidar o cache da conversa %s.", room_id)
