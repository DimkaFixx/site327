import asyncio
import logging
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException

from app.services.sheets import (
    SheetReader,
    sync_competencies_from_sheet,
    sync_medals_from_sheet,
    sync_online_from_sheet,
    sync_soldiers_from_sheet,
)

logger = logging.getLogger("uvicorn.error.sheets")

SYNC_JOBS = {
    "soldiers": sync_soldiers_from_sheet,
    "competencies": sync_competencies_from_sheet,
    "online": sync_online_from_sheet,
    "medals": sync_medals_from_sheet,
}


_sync_lock = Lock()


def _memory() -> str:
    try:
        fields = {}
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith(("VmRSS:", "VmHWM:")):
                key, value, _ = line.split()
                fields[key] = int(value) / 1024
        return f"rss_mib={fields['VmRSS:']:.1f} process_peak_mib={fields['VmHWM:']:.1f}"
    except (OSError, KeyError, ValueError):
        return "rss_mib=unknown"


async def sync_tables(source: str, keys: tuple[str, ...], *, continue_on_error: bool = False) -> dict:
    return await asyncio.to_thread(_sync_once, source, keys, continue_on_error)


def _sync_once(source: str, keys: tuple[str, ...], continue_on_error: bool) -> dict:
    # Hold the lock in the worker even if the HTTP caller disconnects.
    if not _sync_lock.acquire(blocking=source in {"startup", "schedule"}):
        raise HTTPException(409, "Синхронизация уже выполняется. Дождитесь её завершения.")
    try:
        with closing(SheetReader()) as reader:
            return _run_jobs(reader, source, keys, continue_on_error)
    finally:
        _sync_lock.release()


def _run_jobs(reader: SheetReader, source: str, keys: tuple[str, ...], continue_on_error: bool) -> dict:
    started = monotonic()
    run = f"Google Sheets sync={uuid4().hex[:12]} source={source}"
    logger.info("%s started at=%s sheets=%s %s", run, datetime.now(timezone.utc).isoformat(), ",".join(keys), _memory())
    synced: dict[str, int] = {}
    errors: dict[str, str] = {}
    skipped = 0
    try:
        for key in keys:
            sheet_start = monotonic()
            logger.info("%s sheet=%s started %s", run, key, _memory())
            try:
                rows = SYNC_JOBS[key](reader)
            except Exception as exc:
                errors[key] = str(exc)
                logger.error("%s sheet=%s failed error=%s duration=%.3fs %s", run, key,
                             type(exc.__cause__ or exc).__name__, monotonic() - sheet_start, _memory())
                if not continue_on_error:
                    raise
                continue
            if rows is None:
                skipped += 1
                logger.info("%s sheet=%s skipped reason=missing_gid", run, key)
                continue
            synced[key] = rows
            logger.info("%s sheet=%s success rows=%d duration=%.3fs %s", run, key, rows, monotonic() - sheet_start, _memory())
    finally:
        logger.info("%s finished success=%d failed=%d skipped=%d duration=%.3fs %s",
                    run, len(synced), len(errors), skipped, monotonic() - started, _memory())
    return {
        **{key: synced.get(key, 0) for key in keys},
        "errors": errors,
        "synced_at": datetime.now(timezone.utc).isoformat(),
    }


async def sync_all_tables(source: str = "system") -> dict:
    return await sync_tables(source, tuple(SYNC_JOBS), continue_on_error=True)
