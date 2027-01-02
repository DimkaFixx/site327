import asyncio
from contextlib import suppress
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.repositories.database import init_db
from app.routers import admin, auth, docs, forms, health, home, soldiers, sync, uploads, whats_new
from app.routers.uploads import cleanup_unused_uploads
from app.services.sheets import seconds_until_next_sync
from app.services.sync import sync_all_tables
from app.utils.security import clear_auth_cookies, verify_csrf


settings = get_settings()
app = FastAPI(
    title="327 Star Corp API",
    version="0.1.0",
    openapi_url="/openapi.json" if settings.enable_api_docs else None,
)
sync_task: asyncio.Task | None = None

uploads_path = Path(settings.uploads_path)
uploads_path.mkdir(parents=True, exist_ok=True)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)


@app.middleware("http")
async def csrf_middleware(request, call_next):
    # Refresh validates Origin in its own handler.  Exempting it here lets
    # sessions created before the CSRF cookie was introduced recover once and
    # receive a fresh CSRF cookie instead of being trapped in an auth loop.
    csrf_exempt_paths = {"/api/auth/login", "/api/auth/refresh", "/api/system/sync"}
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path not in csrf_exempt_paths:
        try:
            verify_csrf(request)
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    response = await call_next(request)
    if request.url.path == "/api/auth/refresh" or (
        request.url.path == "/api/me" and response.status_code not in {200, 304}
    ):
        response.headers["Cache-Control"] = "no-store"
    # An expired access cookie alone must not remove a valid refresh cookie.
    if request.url.path == "/api/auth/refresh" and response.status_code == 401:
        clear_auth_cookies(response)
    return response

app.include_router(health.router)
app.include_router(home.router)
app.include_router(auth.router)
app.include_router(soldiers.router)
app.include_router(forms.router)
app.include_router(docs.router)
app.include_router(uploads.router)
app.include_router(admin.router)
app.include_router(sync.router)
app.include_router(whats_new.router)


@app.on_event("startup")
async def startup() -> None:
    global sync_task
    init_db()
    await sync_all_tables("startup")
    cleanup_unused_uploads()
    sync_task = asyncio.create_task(soldiers_sync_loop())


@app.on_event("shutdown")
async def shutdown() -> None:
    if sync_task:
        sync_task.cancel()
        with suppress(asyncio.CancelledError):
            await sync_task


async def soldiers_sync_loop() -> None:
    while True:
        await asyncio.sleep(seconds_until_next_sync())
        await sync_all_tables("schedule")
        cleanup_unused_uploads()
