import unittest
from unittest.mock import Mock, patch

from redis.exceptions import RedisError

from service.auth_rate_limit import (
    RedisBackedRateLimiter,
    check_login_rate_limit,
)


class AuthRateLimitTests(unittest.TestCase):
    def test_uses_redis_for_shared_rate_limit_when_available(self):
        redis_client = Mock()
        redis_client.eval.return_value = [0, 17]
        local_limiter = Mock()

        result = check_login_rate_limit(
            "hashed-login-key",
            local_limiter,
            redis_client,
            max_requests=10,
            window_seconds=300,
        )

        self.assertEqual(result, (False, 17))
        redis_client.eval.assert_called_once()
        self.assertIn(
            "ancora:rate-limit:login:hashed-login-key",
            redis_client.eval.call_args.args,
        )
        local_limiter.check.assert_not_called()

    def test_uses_local_limiter_without_redis(self):
        local_limiter = Mock()
        local_limiter.check.return_value = (True, 0)

        result = check_login_rate_limit(
            "hashed-login-key",
            local_limiter,
            None,
            max_requests=10,
            window_seconds=300,
        )

        self.assertEqual(result, (True, 0))
        local_limiter.check.assert_called_once_with("hashed-login-key")

    def test_falls_back_to_local_limiter_when_redis_fails(self):
        redis_client = Mock()
        redis_client.eval.side_effect = RedisError("unavailable")
        local_limiter = Mock()
        local_limiter.check.return_value = (True, 0)

        result = check_login_rate_limit(
            "hashed-login-key",
            local_limiter,
            redis_client,
            max_requests=10,
            window_seconds=300,
        )

        self.assertEqual(result, (True, 0))
        local_limiter.check.assert_called_once_with("hashed-login-key")

    def test_api_limiter_uses_its_own_shared_redis_namespace(self):
        redis_client = Mock()
        redis_client.eval.return_value = [1, 0]

        with patch("service.auth_rate_limit.get_redis", return_value=redis_client):
            limiter = RedisBackedRateLimiter(
                max_requests=120,
                window_seconds=60,
            )
            result = limiter.check("client-ip")

        self.assertEqual(result, (True, 0))
        self.assertIn(
            "ancora:rate-limit:api:client-ip",
            redis_client.eval.call_args.args,
        )


if __name__ == "__main__":
    unittest.main()
