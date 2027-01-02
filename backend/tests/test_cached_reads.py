import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event, update

from app import config

with patch.object(config, "get_settings", return_value=SimpleNamespace(database_url="sqlite://")):
    from app.repositories import database, docs_store, forms_store, sessions, users
    from app.routers import soldiers
    from app.services import sheets
    from app.utils import security
    from app.utils.file_store import write_text_atomic


class CachedReadTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.docs = root / "docs.json"
        self.engine = create_engine(f"sqlite:///{root / 'cache.db'}")
        self.addCleanup(self.engine.dispose)
        self.enterContext(patch.object(database, "engine", self.engine))
        database.metadata.create_all(self.engine)
        settings = SimpleNamespace(
            google_sheet_gid="roster", google_competencies_sheet_gid="skills",
            google_online_sheet_gid="online", google_medals_sheet_gid="medals",
            docs_store_path=self.docs, forms_store_path=root / "forms.json",
            default_admin_name="admin", token_secret="test", token_ttl_seconds=900,
            refresh_token_ttl_seconds=3600,
        )
        for module in (docs_store, forms_store, sheets, soldiers, security):
            self.enterContext(patch.object(module, "get_settings", return_value=settings))
        self.data = {
            "roster": [["Ник", "Звание", "Discord"], ["Pilot", "CT", "hidden"]],
            "online": [["Ник", "БВ за неделю", "Дата", "01.01.27", "", "31.12.26"], [],
                       [" PILOT ", "4", "", "1:30", "0:30", "2"], ["Pilot", "5", "", "9"]],
            "skills": [["A"]], "medals": [["B"]],
        }
        self.reader = Mock()
        self.reader.read.side_effect = self.data.__getitem__

    def sync(self):
        for job in (sheets.sync_soldiers_from_sheet, sheets.sync_online_from_sheet,
                    sheets.sync_medals_from_sheet, sheets.sync_competencies_from_sheet):
            job(self.reader)

    def test_file_reload_copy_and_same_bytes(self):
        docs_store.save_docs_store(docs_store.load_docs_store())
        schema = docs_store.DocsStore
        with patch.object(schema, "model_validate_json", wraps=schema.model_validate_json) as parse:
            first = docs_store.load_docs_store()
            first.sections.clear()
            self.assertTrue(docs_store.load_docs_store().sections)
            stamp = self.docs.stat().st_mtime_ns
            content = self.docs.read_text()
            write_text_atomic(self.docs, content)
            docs_store.load_docs_store()
            self.assertEqual(parse.call_count, 1)
            write_text_atomic(self.docs, content.replace("training", "practice"))
            os.utime(self.docs, ns=(stamp, stamp))
            self.assertEqual(docs_store.load_docs_store().sections[0].id, "practice")
            self.assertEqual(parse.call_count, 2)
            write_text_atomic(self.docs, "{")
            with self.assertRaises(ValidationError):
                docs_store.load_docs_store()
            self.docs.unlink()
            self.assertEqual(docs_store.load_docs_store().sections[0].id, "training")

    def test_unchanged_skips_writes_but_still_cleans_accounts(self):
        self.sync()
        users.ensure_user("Removed")
        writes = []

        @event.listens_for(self.engine, "before_cursor_execute")
        def capture(conn, cursor, statement, params, context, many):
            if statement.startswith(("DELETE", "UPDATE", "INSERT")) and "_cache" in statement:
                writes.append(statement)

        self.sync()
        self.assertIsNone(users.get_user("Removed"))
        sheets._revisions.clear()
        self.sync()
        self.assertEqual(writes, [])
        self.data["skills"][0][0] = "changed"
        self.sync()
        self.assertEqual(sheets.fetch_cached_competencies_rows(), [["changed"]])
        self.assertEqual(len(writes), 2)
        self.assertTrue(all("competencies_sheet_cache" in q for q in writes))

    def test_online_snapshot_reuse_restart_failure_and_rollover(self):
        self.sync()
        with patch.object(sheets, "_build_online_index", wraps=sheets._build_online_index) as build:
            self.sync()
            stats = sheets.fetch_soldiers()[0].online
            self.assertEqual(stats.weekly["БВ за неделю"], "4")
            self.assertEqual(stats.days[0].date, "31.12.26")
            self.assertEqual(stats.days[-1].total_hours, 2)
            stats.days.clear()
            self.assertEqual(len(sheets.find_soldier("pilot").online.days), 30)
            build.assert_not_called()
            with patch.object(sheets, "_online_index", None):
                self.assertEqual(sheets.find_soldier("pilot").online.weekly["БВ за неделю"], "4")
                self.assertEqual(build.call_count, 1)
                with patch.object(sheets, "date", wraps=date) as calendar:
                    calendar.today.return_value = date(2026, 12, 31)
                    sheets.online_index()
                    sheets.online_index()
                    self.assertEqual(build.call_count, 2)
        previous = sheets.online_index()
        self.data["online"] = [["broken"]]
        with self.assertRaises(HTTPException):
            sheets.sync_online_from_sheet(self.reader)
        self.assertIs(sheets.online_index(), previous)
        self.assertEqual(sheets.fetch_cached_online_rows()[2][1], "4")

    def test_online_reordered_columns_fallback_and_commit_failure(self):
        self.sync()
        previous = sheets.online_index()
        self.data["online"] = [["БВ за неделю", "Ник", "Дата", "01.01"], [],
                               ["7", "Pilot", "", "2:15"]]
        with patch.object(sheets, "_save_rows", side_effect=RuntimeError("rollback")):
            with self.assertRaises(RuntimeError):
                sheets.sync_online_from_sheet(self.reader)
        self.assertIs(sheets.online_index(), previous)
        sheets.sync_online_from_sheet(self.reader)
        self.assertEqual(sheets.find_soldier("Pilot").online.days[0].total_hours, 2.25)
        self.data["online"][0][1] = "unknown"
        self.data["online"][2][0] = "8"
        sheets.sync_online_from_sheet(self.reader)
        self.assertEqual(sheets.find_soldier("Pilot").online.weekly["БВ за неделю"], "8")

    def test_profile_revalidation(self):
        self.sync()
        user = users.ensure_user("Pilot")
        refresh = security.create_refresh_token("Pilot", user["id"])
        sessions.store_refresh_token(refresh, "Pilot", security.token_expires_at(refresh))
        app = FastAPI()
        app.include_router(soldiers.router)
        client = self.enterContext(TestClient(app))

        def login(**kwargs):
            token = security.create_token("Pilot", False, user["id"], sessions.hash_token(refresh), **kwargs)
            client.headers["Authorization"] = "Bearer " + token

        def changed():
            response = client.get("/api/me")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.headers["cache-control"], "private, no-cache")
            client.headers["If-None-Match"] = response.headers["etag"]
            return response.json()

        login()
        self.assertNotIn("Discord", changed()["profile"]["raw"])
        with patch.object(soldiers, "find_soldier", side_effect=AssertionError):
            response = client.get("/api/me")
            self.assertEqual(response.status_code, 304)
            self.assertEqual(response.content, b"")
        # A browser can send the previous ETag after cookies rotate.
        refresh = security.create_refresh_token("Pilot", user["id"])
        sessions.store_refresh_token(refresh, "Pilot", security.token_expires_at(refresh))
        login()
        changed()
        rules = forms_store.load_store()
        rules.access_rules.groups[0].ranks = ["CT"]
        forms_store.save_store(rules)
        self.assertIn(rules.access_rules.groups[0].id, changed()["form_access_groups"])
        docs = docs_store.load_docs_store()
        docs.access_rules.groups[0].ranks = ["CT"]
        docs_store.save_docs_store(docs)
        self.assertIn(docs.access_rules.groups[0].id, changed()["doc_access_groups"])
        with database.db_session() as db:
            db.execute(update(database.users).values(role="docs_manager"))
        self.assertTrue(changed()["is_docs_manager"])
        with database.db_session() as db:
            db.execute(update(database.users).values(role="fighter"))
        self.assertFalse(changed()["is_docs_manager"])
        self.data["online"][2][1] = "7"
        self.sync()
        self.assertEqual(changed()["profile"]["online"]["weekly"]["БВ за неделю"], "7")
        self.data["roster"][1][1] = "CPL"
        self.sync()
        self.assertEqual(changed()["profile"]["rank"], "CPL")
        login(setup_required=True)
        self.assertTrue(changed()["requires_discord_verification"])
        login(setup_required=True, discord_verified=True)
        self.assertTrue(changed()["requires_password_setup"])
        sessions.revoke_refresh_token(refresh)
        self.assertEqual(client.get("/api/me").status_code, 401)
