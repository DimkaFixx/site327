import json
from hashlib import sha256

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import select

from app.config import get_settings
from app.repositories.database import db_session, soldiers_cache, users
from app.repositories.audit import log_admin_event
from app.repositories.docs_store import get_doc_access_rules, resolve_doc_access
from app.repositories.forms_store import get_access_rules, resolve_access
from app.repositories.regulations_store import get_equipment_for_soldier
from app.repositories.users import normalize_nickname
from app.schemas.models import CompetenciesResponse, EquipmentResponse, LoginResponse, Soldier
from app.services.sheets import fetch_soldiers, find_soldier, get_competencies_for_soldier, online_index, public_soldier
from app.services.sync import sync_tables
from app.utils.archive_cache import ArchiveRoute
from app.utils.security import get_session, require_admin, require_ready_session

router = APIRouter(prefix="/api", route_class=ArchiveRoute)


@router.get("/me", response_model=LoginResponse)
async def me(request: Request, response: Response) -> LoginResponse | Response:
    session = get_session(request)
    nickname = normalize_nickname(session["nickname"])
    with db_session() as db:
        state = db.execute(
            select(soldiers_cache.c.synced_at, users.c.role, users.c.is_admin)
            .join(users, users.c.normalized_nickname == soldiers_cache.c.normalized_nickname)
            .where(
                users.c.id == session["uid"],
                users.c.is_active.is_(True),
                soldiers_cache.c.normalized_nickname == nickname,
            )
        ).one_or_none()
    if state is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Профиль больше не найден")

    setup = bool(session.get("setup_required"))
    verified = bool(session.get("discord_verified"))
    is_admin = nickname == get_settings().default_admin_name or state.role == "admin" or state.is_admin
    online = online_index()
    form_rules = None if setup else get_access_rules()
    doc_rules = None if setup else get_doc_access_rules()
    # Bind the validator to this session and the same permission snapshots used below.
    version = [
        "me-v1", session["uid"], session["sid"], nickname, setup, verified,
        state.synced_at.isoformat(), state.role, is_admin, online.versions.get(nickname),
        form_rules.model_dump_json() if form_rules else None,
        doc_rules.model_dump_json() if doc_rules else None,
    ]
    tag = '"' + sha256(json.dumps(version, ensure_ascii=False).encode()).hexdigest() + '"'
    headers = {"Cache-Control": "private, no-cache", "Vary": "Cookie, Authorization", "ETag": "W/" + tag}
    validators = request.headers.get("if-none-match", "").split(",")
    if any(value.strip().removeprefix("W/") == tag for value in validators):
        return Response(status_code=304, headers=headers)

    soldier = find_soldier(nickname, online=online)
    if soldier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Профиль больше не найден")
    response.headers.update(headers)
    if setup:
        return LoginResponse(
            token="", profile=public_soldier(soldier), is_admin=False,
            requires_discord_verification=not verified, requires_password_setup=verified,
        )
    form_access = resolve_access(soldier, is_admin, form_rules)
    doc_access = resolve_doc_access(soldier, is_admin, doc_rules)
    return LoginResponse(
        token="",
        profile=public_soldier(soldier),
        is_admin=is_admin,
        is_docs_manager=is_admin or state.role == "docs_manager",
        is_officer=bool(form_access["is_officer"]) or bool(doc_access["is_officer"]),
        is_instructor=bool(form_access["is_instructor"]) or bool(doc_access["is_instructor"]),
        access_groups=list(form_access["groups"]),
        form_access_groups=list(form_access["groups"]),
        doc_access_groups=list(doc_access["groups"]),
    )


@router.get("/soldiers", response_model=list[Soldier])
async def soldiers(request: Request) -> list[Soldier]:
    require_ready_session(request)
    return [public_soldier(soldier) for soldier in fetch_soldiers()]


@router.get("/equipment", response_model=EquipmentResponse)
async def equipment(request: Request) -> EquipmentResponse:
    session = require_ready_session(request)
    soldier = find_soldier(str(session.get("nickname", "")))
    if soldier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Профиль больше не найден")
    return get_equipment_for_soldier(soldier)


@router.get("/competencies", response_model=CompetenciesResponse)
async def competencies(request: Request) -> CompetenciesResponse:
    session = require_ready_session(request)
    soldier = find_soldier(str(session.get("nickname", "")))
    if soldier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Профиль больше не найден")
    return await get_competencies_for_soldier(soldier)


@router.get("/soldiers/competencies", response_model=CompetenciesResponse)
async def soldier_competencies(nickname: str, request: Request) -> CompetenciesResponse:
    require_ready_session(request)
    soldier = find_soldier(nickname)
    if soldier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Профиль больше не найден")
    return await get_competencies_for_soldier(soldier)


@router.post("/admin/soldiers-sync")
async def admin_sync_soldiers(request: Request) -> dict[str, int]:
    require_admin(request)
    result = await sync_tables("admin", ("soldiers", "online"))
    details = {"soldiers": result["soldiers"], "online_rows": result["online"]}
    log_admin_event(request, "sync_soldiers", details=details)
    return details


@router.post("/admin/competencies-sync")
async def admin_sync_competencies(request: Request) -> dict[str, int]:
    require_admin(request)
    result = await sync_tables("admin", ("competencies", "medals"))
    details = {"rows": result["competencies"], "medals_rows": result["medals"]}
    log_admin_event(request, "sync_competencies", details=details)
    return details
