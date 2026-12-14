from datetime import datetime, timezone

from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import RowMapping

from app.repositories.database import db_session, dev_blog_posts, whats_new_reads
from app.schemas.models import DevBlogPayload, DevBlogPost


def as_utc(value: datetime) -> datetime:
    # SQLite strips the timezone from DateTime columns.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def get_seen_at(user: dict) -> datetime:
    with db_session() as db:
        query = select(whats_new_reads.c.seen_at).where(whats_new_reads.c.user_id == user["id"])
        seen_at = db.execute(query).scalar_one_or_none()
    created_at = as_utc(user["created_at"])
    return max(created_at, as_utc(seen_at)) if seen_at else created_at


def mark_seen(user_id: int, through: datetime) -> None:
    with db_session() as db:
        dialect_insert = sqlite_insert if db.dialect.name == "sqlite" else postgresql_insert
        statement = dialect_insert(whats_new_reads).values(user_id=user_id, seen_at=through)
        db.execute(statement.on_conflict_do_update(
            index_elements=[whats_new_reads.c.user_id],
            set_={"seen_at": statement.excluded.seen_at},
            where=whats_new_reads.c.seen_at < statement.excluded.seen_at,
        ))


def list_posts(after: datetime | None = None, through: datetime | None = None) -> list[DevBlogPost]:
    query = select(dev_blog_posts).order_by(dev_blog_posts.c.published_at.desc(), dev_blog_posts.c.id.desc())
    if after is not None and through is not None:
        query = query.where(dev_blog_posts.c.published_at > after, dev_blog_posts.c.published_at <= through)
    with db_session() as db:
        return [_post(row) for row in db.execute(query).mappings()]


def _post(row: RowMapping) -> DevBlogPost:
    return DevBlogPost(id=row.id, title=row.title, content=row.content, published_at=as_utc(row.published_at))


def publish_post(payload: DevBlogPayload) -> DevBlogPost:
    with db_session() as db:
        result = db.execute(insert(dev_blog_posts).values(
            **payload.model_dump(), published_at=datetime.now(timezone.utc),
        ).returning(dev_blog_posts))
        return _post(result.mappings().one())


def update_post(post_id: int, payload: DevBlogPayload) -> DevBlogPost | None:
    statement = (
        update(dev_blog_posts)
        .where(dev_blog_posts.c.id == post_id)
        .values(**payload.model_dump())
        .returning(dev_blog_posts)
    )
    with db_session() as db:
        row = db.execute(statement).mappings().one_or_none()
        return _post(row) if row is not None else None


def delete_post(post_id: int) -> bool:
    with db_session() as db:
        return db.execute(delete(dev_blog_posts).where(dev_blog_posts.c.id == post_id)).rowcount > 0
