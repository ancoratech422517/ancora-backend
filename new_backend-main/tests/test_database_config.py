import unittest

from flask import Flask

from service.database_config import POSTGRES_ENGINE_OPTIONS, configure_database


class DatabaseConfigTests(unittest.TestCase):
    def test_postgresql_url_receives_engine_options(self):
        app = Flask(__name__)

        result = configure_database(
            app,
            "postgresql://user:password@database.example/app",
        )

        self.assertEqual(
            result,
            "postgresql://user:password@database.example/app",
        )
        self.assertEqual(app.config["SQLALCHEMY_DATABASE_URI"], result)
        self.assertEqual(
            app.config["SQLALCHEMY_ENGINE_OPTIONS"],
            POSTGRES_ENGINE_OPTIONS,
        )

    def test_legacy_postgres_url_is_normalized_before_setting_options(self):
        app = Flask(__name__)

        result = configure_database(
            app,
            "postgres://user:password@database.example/app",
        )

        self.assertTrue(result.startswith("postgresql://"))
        self.assertIn("SQLALCHEMY_ENGINE_OPTIONS", app.config)

    def test_sqlite_url_does_not_receive_postgresql_options(self):
        app = Flask(__name__)

        result = configure_database(app, "sqlite:///local.db")

        self.assertEqual(result, "sqlite:///local.db")
        self.assertNotIn("SQLALCHEMY_ENGINE_OPTIONS", app.config)
