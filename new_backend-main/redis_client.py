import logging
import os
import threading
import time
import redis

_redis_clients = {}
_redis_unavailable_until = {}
_redis_lock = threading.Lock()
_REDIS_FAILURE_COOLDOWN_SECONDS = 5
logger = logging.getLogger(__name__)


def get_redis(socket_timeout=1):
    redis_url = os.getenv("REDIS_URL")
    if not redis_url:
        return None

    with _redis_lock:
        if socket_timeout in _redis_clients:
            return _redis_clients[socket_timeout]

        now = time.monotonic()
        if now < _redis_unavailable_until.get(socket_timeout, 0):
            return None

        try:
            client = redis.from_url(
                redis_url,
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=socket_timeout,
            )
            client.ping()
        except (redis.RedisError, ValueError) as error:
            _redis_unavailable_until[socket_timeout] = (
                now + _REDIS_FAILURE_COOLDOWN_SECONDS
            )
            logger.warning("Redis indisponível (%s).", type(error).__name__)
            return None

        _redis_clients[socket_timeout] = client
        _redis_unavailable_until.pop(socket_timeout, None)
        return client