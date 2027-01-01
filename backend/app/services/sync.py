import asyncio
import logging
from datetime import datetime, timezone
from time import monotonic
from uuid import uuid4

from app.services.sheets import (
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


async def sync_tables(source: str, keys: tuple[str, ...], *, continue_on_error: bool = False) -> dict:
    started = monotonic()
    run = f"Google Sheets sync={uuid4().hex[:12]} source={source}"
    logger.info("%s started at=%s sheets=%s", run, datetime.now(timezone.utc).isoformat(), ",".join(keys))
    synced: dict[str, int] = {}
    errors: dict[str, str] = {}
    skipped = 0
    try:
        for key in keys:
            sheet_start = monotonic()
            logger.info("%s sheet=%s started", run, key)
            try:
                rows = await SYNC_JOBS[key]()
            except Exception as exc:
                errors[key] = str(exc)
                logger.error("%s sheet=%s failed error=%s duration=%.3fs", run, key,
                             type(exc.__cause__ or exc).__name__, monotonic() - sheet_start)
                if not continue_on_error:
                    raise
                continue
            if rows is None:
                skipped += 1
                logger.info("%s sheet=%s skipped reason=missing_gid", run, key)
                continue
            synced[key] = rows
            logger.info("%s sheet=%s success rows=%d duration=%.3fs", run, key, rows, monotonic() - sheet_start)
    except asyncio.CancelledError:
        logger.warning("%s cancelled duration=%.3fs", run, monotonic() - started)
        raise
    finally:
        logger.info("%s finished success=%d failed=%d skipped=%d duration=%.3fs",
                    run, len(synced), len(errors), skipped, monotonic() - started)
    return {
        **{key: synced.get(key, 0) for key in keys},
        "errors": errors,
        "synced_at": datetime.now(timezone.utc).isoformat(),
    }


async def sync_all_tables(source: str = "system") -> dict:
    return await sync_tables(source, tuple(SYNC_JOBS), continue_on_error=True)
