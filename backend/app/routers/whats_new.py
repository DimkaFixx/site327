from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.repositories.audit import log_admin_event
from app.repositories.docs_store import visible_docs_sections
from app.repositories.users import get_user
from app.repositories.whats_new import as_utc, delete_post, get_seen_at, list_posts, mark_seen, publish_post, update_post
from app.schemas.models import DevBlogPayload, DevBlogPost, DocumentUpdate, WhatsNewFeed, WhatsNewRead
from app.services.sheets import find_soldier
from app.utils.security import is_current_admin, require_admin, require_ready_session


router = APIRouter(prefix="/api")


def _current_user(request: Request) -> dict:
    session = require_ready_session(request)
    user = get_user(str(session.get("nickname", "")))
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Аккаунт больше не найден")
    return user


@router.get("/whats-new", response_model=WhatsNewFeed)
async def whats_new(request: Request, response: Response) -> WhatsNewFeed:
    user = _current_user(request)
    soldier = find_soldier(user["nickname"])
    if soldier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Профиль больше не найден")
    response.headers["Cache-Control"] = "no-store"
    through = datetime.now(timezone.utc)
    seen_at = get_seen_at(user)
    sections = visible_docs_sections(soldier, is_current_admin(soldier.nickname))
    documents = []
    for section in sections:
        for doc in section.docs:
            if doc.document_type == "page" and doc.updated_at is not None:
                updated_at = as_utc(doc.updated_at)
                if seen_at < updated_at <= through:
                    documents.append(DocumentUpdate(id=doc.id, title=doc.title, updated_at=updated_at))
    documents.sort(key=lambda doc: doc.updated_at, reverse=True)
    return WhatsNewFeed(through=through, documents=documents, posts=list_posts(seen_at, through))


@router.post("/whats-new/read")
async def read_whats_new(payload: WhatsNewRead, request: Request) -> dict[str, bool]:
    user = _current_user(request)
    through = as_utc(payload.through)
    if through > datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Неверная дата просмотра")
    mark_seen(user["id"], through)
    return {"read": True}


@router.get("/admin/dev-blog", response_model=list[DevBlogPost])
async def admin_posts(request: Request) -> list[DevBlogPost]:
    require_admin(request)
    return list_posts()


@router.post("/admin/dev-blog", response_model=DevBlogPost, status_code=status.HTTP_201_CREATED)
async def admin_publish_post(payload: DevBlogPayload, request: Request) -> DevBlogPost:
    require_admin(request)
    post = publish_post(payload)
    log_admin_event(request, "publish_dev_blog_post", str(post.id), {"title": post.title})
    return post


@router.patch("/admin/dev-blog/{post_id}", response_model=DevBlogPost)
async def admin_update_post(post_id: int, payload: DevBlogPayload, request: Request) -> DevBlogPost:
    require_admin(request)
    post = update_post(post_id, payload)
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")
    log_admin_event(request, "update_dev_blog_post", str(post.id), {"title": post.title})
    return post


@router.delete("/admin/dev-blog/{post_id}")
async def admin_delete_post(post_id: int, request: Request) -> dict[str, bool]:
    require_admin(request)
    if not delete_post(post_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")
    log_admin_event(request, "delete_dev_blog_post", str(post_id))
    return {"deleted": True}
