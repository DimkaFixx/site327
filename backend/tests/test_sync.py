"""Run from backend with python -m unittest discover -s tests."""
import asyncio
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine

from app import config

# database.py creates its engine at import. Never load the developer's database.
with patch.object(config, "get_settings", return_value=SimpleNamespace(database_url="sqlite://")):
    from app.repositories import database
    from app.services import sheets, sync


class ScheduleTests(unittest.TestCase):
    def test_every_five_minutes(self):
        for minute in range(1, 60, 5):
            with self.subTest(minute=minute):
                self.assertEqual(sheets.seconds_until_next_sync(datetime(2027, 1, 2, 10, minute)), 300)

    def test_next_slot_and_midnight(self):
        self.assertEqual(sheets.seconds_until_next_sync(datetime(2027, 1, 2, 23, 30, 59, 500000)), 0.5)
        self.assertEqual(sheets.seconds_until_next_sync(datetime(2027, 1, 2, 23, 59, 30)), 90)
        self.assertEqual(sheets.seconds_until_next_sync(datetime(2027, 1, 3, 0, 0)), 60)


class SyncTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        engine = create_engine(f"sqlite:///{tmp.name}/cache.db")
        self.addCleanup(engine.dispose)
        self.enterContext(patch.object(database, "engine", engine))
        database.metadata.create_all(engine)
        self.settings = SimpleNamespace(
            google_sheet_gid="0", google_competencies_sheet_gid="1",
            google_online_sheet_gid="2", google_medals_sheet_gid="3",
            google_credentials_path=Path(__file__), google_sheet_id="test", google_sheet_range="",
        )
        self.enterContext(patch.object(sheets, "get_settings", return_value=self.settings))
        self.enterContext(patch.object(sheets.Credentials, "from_service_account_file"))
        self.build = self.enterContext(patch.object(sheets, "build"))
        self.api = self.build.return_value.spreadsheets.return_value
        self.api.get.return_value.execute.return_value = {"sheets": [
            {"properties": {"sheetId": i, "title": f"O'Brien {i}",
                            "gridProperties": {"rowCount": 100 + i, "columnCount": width}}}
            for i, width in enumerate((26, 27, 702, 703))
        ]}
        self.values = self.api.values.return_value.get
        self.values.return_value.execute.return_value = {"values": [["Ник", "Дата", "01.01"], ["Bob"], ["bob", "", "1:30"]]}

    async def test_one_client_one_metadata_four_whole_sheets(self):
        result = await sync.sync_all_tables("startup")
        self.assertEqual(result["errors"], {})
        self.assertEqual(result["soldiers"], 1)
        self.assertTrue(sheets.has_cached_soldiers())
        self.assertEqual(sheets.fetch_cached_medals_rows()[1], ["Bob"])
        self.build.assert_called_once()
        self.api.get.assert_called_once()
        self.build.return_value.close.assert_called_once()
        self.assertEqual([call.kwargs["range"] for call in self.values.call_args_list],
                         [f"'O''Brien {i}'!A1:{col}{100+i}" for i, col in enumerate(("Z","AA","ZZ","AAA"))])

    async def test_unknown_gid_and_missing_optional_sheet(self):
        self.settings.google_sheet_gid = "999"
        self.settings.google_online_sheet_gid = ""
        result = await sync.sync_all_tables("schedule")
        self.assertEqual(set(result["errors"]), {"soldiers"})
        self.assertEqual(result["online"], 0)
        self.assertEqual(result["medals"], 3)
        self.assertEqual(self.values.call_count, 2)

    async def test_override_and_failed_read_preserves_cache(self):
        self.settings.google_sheet_range = "'Roster'!A:Z"
        await sync.sync_tables("admin", ("online",))
        self.api.get.assert_not_called()
        self.assertEqual(self.values.call_args.kwargs["range"], "'Roster'!A:Z")
        self.values.return_value.execute.side_effect = OSError("offline")
        with self.assertRaises(HTTPException):
            await sync.sync_tables("admin", ("online",))
        self.assertEqual(sheets.fetch_cached_online_rows()[1], ["Bob"])
        self.assertEqual(self.build.return_value.close.call_count, 2)

    async def test_failed_metadata_does_not_retry_for_every_sheet(self):
        self.api.get.return_value.execute.side_effect = OSError("offline")
        result = await sync.sync_all_tables("system")
        self.assertEqual(set(result["errors"]), set(sync.SYNC_JOBS))
        self.api.get.assert_called_once()
        self.build.return_value.close.assert_called_once()

    async def test_overlap(self):
        entered, release = threading.Event(), threading.Event()

        def read():
            entered.set()
            release.wait(5)
            return {"values": [["Ник", "Дата"]]}

        self.values.return_value.execute.side_effect = read
        first = asyncio.create_task(sync.sync_tables("admin", ("online",)))
        try:
            self.assertTrue(await asyncio.to_thread(entered.wait, 3))
            with self.assertRaises(HTTPException) as error:
                await sync.sync_all_tables("system")
            self.assertEqual(error.exception.status_code, 409)
            scheduled = asyncio.create_task(sync.sync_tables("schedule", ("medals",)))
            await asyncio.sleep(0.02)
            self.assertFalse(scheduled.done())
        finally:
            release.set()
            await first
        self.assertEqual((await scheduled)["medals"], 1)
