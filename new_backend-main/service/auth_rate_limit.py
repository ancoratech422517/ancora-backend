import logging
import uuid

from redis.exceptions import RedisError

from ancorashield.auth.rate_limit import RateLimiter
from redis_client import get_redis


_LOGGER = logging.getLogger(__name__)
_LOGIN_RATE_LIMIT_SCRIPT = """
local key = KEYS[1]
local window_seconds = tonumber(ARGV[1])
local max_requests = tonumber(ARGV[2])
local member = ARGV[3]
local current_time = redis.call('TIME')
local now = tonumber(current_time[1]) + tonumber(current_time[2]) / 1000000
local cutoff = now - window_seconds

redis.call('ZREMRANGEBYSCORE', key, '-inf', cutoff)
local count = tonumber(redis.call('ZCARD', key))
if count >= max_requests then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local retry_after = window_seconds - (now - tonumber(oldest[2]))
    return {0, math.ceil(retry_after)}
end

redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, math.ceil(window_seconds * 1000))
return {1, 0}
"""


def check_login_rate_limit(
    key,
    local_limiter,
    redis_client,
    *,
    max_requests,
    window_seconds,
    scope="login",
):
    if redis_client is None:
        return local_limiter.check(key)

    redis_key = f"ancora:rate-limit:{scope}:{key}"
    try:
        result = redis_client.eval(
            _LOGIN_RATE_LIMIT_SCRIPT,
            1,
            redis_key,
            window_seconds,
            max_requests,
            uuid.uuid4().hex,
        )
    except RedisError as error:
        _LOGGER.warning(
            "Redis indisponível para o limite de requisições (%s); usando limite local.",
            type(error).__name__,
        )
        return local_limiter.check(key)

    if not isinstance(result, (list, tuple)) or len(result) != 2:
        raise RuntimeError("Redis devolveu uma resposta inválida para o rate limit.")
    return bool(int(result[0])), max(0, int(result[1]))


class RedisBackedRateLimiter:
    def __init__(self, *, max_requests, window_seconds, scope="api"):
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._scope = scope
        self._local_limiter = RateLimiter(
            max_requests=max_requests,
            window_seconds=window_seconds,
        )

    def check(self, key):
        return check_login_rate_limit(
            key,
            self._local_limiter,
            get_redis(),
            max_requests=self._max_requests,
            window_seconds=self._window_seconds,
            scope=self._scope,
        )
