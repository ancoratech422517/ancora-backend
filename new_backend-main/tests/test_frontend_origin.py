import unittest

from service.frontend_origin import CAPACITOR_ORIGINS, configured_frontend_origin


class FrontendOriginTests(unittest.TestCase):
    def test_capacitor_origins_include_android_and_ios_schemes(self):
        self.assertEqual(
            CAPACITOR_ORIGINS,
            ("capacitor://localhost", "https://localhost"),
        )

    def test_extracts_origin_from_frontend_url(self):
        self.assertEqual(
            configured_frontend_origin("https://example.test/app?invite=1"),
            "https://example.test",
        )

    def test_normalizes_default_port(self):
        self.assertEqual(
            configured_frontend_origin("https://example.test:443"),
            "https://example.test",
        )

    def test_rejects_non_http_urls(self):
        with self.assertRaises(RuntimeError):
            configured_frontend_origin("file:///tmp/app")

    def test_empty_value_has_no_configured_origin(self):
        self.assertIsNone(configured_frontend_origin(""))

if __name__ == "__main__":
    unittest.main()
