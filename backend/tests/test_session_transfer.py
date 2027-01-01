import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException, Request, Response
from sqlalchemy import create_engine, delete

from app import config

with patch.object(config, "get_settings", return_value=SimpleNamespace(database_url="sqlite://")):
    from app.repositories import database, sessions, users
    from app.routers import auth
    from app.utils import security


class SessionTransferTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engines = []
        for name in ("old", "new"):
            engine = create_engine(f"sqlite:///{Path(tmp.name) / name}")
            self.addCleanup(engine.dispose)
            database.metadata.create_all(engine)
            self.engines.append(engine)
        self.enterContext(patch.object(database, "engine", self.engines[0]))
        settings = SimpleNamespace(token_secret="same-on-both", token_ttl_seconds=900,
                                   refresh_token_ttl_seconds=3600, cors_origin_list=[])
        self.enterContext(patch.object(security, "get_settings", return_value=settings))
        self.user = users.ensure_user("Pilot")
        self.refresh = security.create_refresh_token("Pilot", self.user["id"])
        self.access = security.create_token("Pilot", False, self.user["id"], sessions.hash_token(self.refresh))
        sessions.store_refresh_token(self.refresh, "Pilot", security.token_expires_at(self.refresh))
        cookies = f"star327_access={self.access}; star327_refresh={self.refresh}"
        self.request = Request({"type": "http", "headers": [(b"cookie", cookies.encode())]})

    def assert_rejected(self):
        with self.assertRaises(HTTPException) as error:
            security.get_session(self.request)
        self.assertEqual(error.exception.status_code, 401)

    async def test_empty_database_rejects_both_and_cannot_recreate_user(self):
        self.assertEqual(security.get_session(self.request)["nickname"], "Pilot")
        database.engine = self.engines[1]
        self.assert_rejected()
        with self.assertRaises(HTTPException) as error:
            await auth.refresh_session(self.request, Response(), None)
        self.assertEqual(error.exception.status_code, 401)
        self.assertIsNone(users.get_user("Pilot"))
        users.ensure_user("Pilot")
        self.assert_rejected()
        database.engine = self.engines[0]
        self.assertEqual(security.get_session(self.request)["nickname"], "Pilot")

    def test_revocation_invalidates_access(self):
        sessions.revoke_refresh_token(self.refresh)
        self.assert_rejected()

    def test_missing_account_invalidates_access(self):
        with database.db_session() as db:
            db.execute(delete(database.users))
        self.assert_rejected()
