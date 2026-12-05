import os
import unittest
from unittest.mock import Mock, patch

from redis_client import get_redis
from service.chat_message_queue import (
    CHAT_MESSAGE_READ_BLOCK_MS,
    CHAT_MESSAGE_READ_SOCKET_TIMEOUT_SECONDS,
)


class RedisClientTests(unittest.TestCase):
    def test_worker_read_socket_timeout_exceeds_redis_block_duration(self):
        self.assertGreater(
            CHAT_MESSAGE_READ_SOCKET_TIMEOUT_SECONDS * 1000,
            CHAT_MESSAGE_READ_BLOCK_MS,
        )

    def test_clients_are_cached_separately_by_socket_timeout(self):
        redis_client = Mock()
        with patch("redis_client._redis_clients", {}), \
             patch.dict(os.environ, {"REDIS_URL": "redis://localhost:6379"}), \
             patch("redis_client.redis.from_url", return_value=redis_client) as from_url:
            short_timeout_client = get_redis()
            worker_client = get_redis(
                socket_timeout=CHAT_MESSAGE_READ_SOCKET_TIMEOUT_SECONDS
            )

        self.assertIs(short_timeout_client, redis_client)
        self.assertIs(worker_client, redis_client)
        self.assertEqual(from_url.call_count, 2)
        self.assertEqual(
            [call.kwargs["socket_timeout"] for call in from_url.call_args_list],
            [1, CHAT_MESSAGE_READ_SOCKET_TIMEOUT_SECONDS],
        )


if __name__ == "__main__":
    unittest.main()
