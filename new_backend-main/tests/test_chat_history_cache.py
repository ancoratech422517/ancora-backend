import unittest
from unittest.mock import patch

from service.chat_history_cache import (
    get_chat_history,
    invalidate_chat_history,
    set_chat_history,
)


class ChatHistoryCacheTests(unittest.TestCase):
    def test_round_trip_and_invalidation(self):
        client = _FakeRedis()
        messages = [{"id": 7, "menssagem": "Olá"}]
        with patch("service.chat_history_cache.get_redis", return_value=client):
            set_chat_history("room-1", messages)
            self.assertEqual(get_chat_history("room-1"), messages)

            invalidate_chat_history("room-1")

            self.assertIsNone(get_chat_history("room-1"))


class _FakeRedis:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def setex(self, key, ttl, value):
        self.values[key] = value

    def delete(self, key):
        self.values.pop(key, None)


if __name__ == "__main__":
    unittest.main()
