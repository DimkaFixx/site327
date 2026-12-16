from fastapi import APIRouter, Request, Response

from app.repositories.audit import log_admin_event
from app.repositories.home_store import load_home_page, load_new_year_settings, save_home_page, save_new_year_settings
from app.routers.uploads import cleanup_unused_uploads
from app.schemas.models import HomePage, NewYearSettings
from app.utils.security import require_admin


router = APIRouter(prefix="/api")


@router.get("/home", response_model=HomePage)
async def home_page() -> HomePage:
    return load_home_page()


@router.patch("/admin/home", response_model=HomePage)
async def admin_update_home_page(payload: HomePage, request: Request) -> HomePage:
    require_admin(request)
    page = save_home_page(payload)
    cleanup_unused_uploads()
    log_admin_event(request, "update_home_page", "home", {"title": page.title})
    return page


@router.get("/new-year", response_model=NewYearSettings)
def new_year_settings(response: Response) -> NewYearSettings:
    response.headers["Cache-Control"] = "no-store"
    return load_new_year_settings()


@router.put("/admin/new-year", response_model=NewYearSettings)
def admin_update_new_year_settings(payload: NewYearSettings, request: Request) -> NewYearSettings:
    require_admin(request)
    settings = save_new_year_settings(payload)
    log_admin_event(request, "update_new_year_settings", "new-year", {"enabled": settings.enabled})
    return settings
