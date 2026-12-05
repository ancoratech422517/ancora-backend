import logging
import os
import redis

_redis_clients = {}
logger = logging.getLogger(__name__)


def get_redis(socket_timeout=1):
    redis_url = os.getenv("REDIS_URL")
    if not redis_url:
        return None

    if socket_timeout in _redis_clients:
        return _redis_clients[socket_timeout]

    try:
        client = redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=socket_timeout,
        )
        client.ping()
        _redis_clients[socket_timeout] = client
    except (redis.RedisError, ValueError) as error:
        logger.warning("Redis indisponível (%s).", type(error).__name__)
        return None

    return client