import hashlib
from datetime import datetime, timezone

from sqlalchemy import insert, select, update

from app.repositories.database import db_session, refresh_sessions, users
from app.repositories.users import normalize_nickname


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def store_refresh_token(token: str, nickname: str, expires_at: datetime) -> None:
    with db_session() as db:
        db.execute(
            insert(refresh_sessions).values(
                token_hash=hash_token(token),
                nickname=normalize_nickname(nickname),
                expires_at=expires_at,
            )
        )


def is_session_active(token_hash: str, nickname: str, user_id: int) -> bool:
    # One indexed lookup, including the account that originally signed in.
    query = (
        select(refresh_sessions.c.id)
        .join(users, users.c.normalized_nickname == refresh_sessions.c.nickname)
        .where(
            refresh_sessions.c.token_hash == token_hash,
            refresh_sessions.c.nickname == normalize_nickname(nickname),
            refresh_sessions.c.revoked_at.is_(None),
            refresh_sessions.c.expires_at > datetime.now(timezone.utc),
            users.c.id == user_id,
            users.c.is_active.is_(True),
        )
    )
    with db_session() as db:
        return db.execute(query).first() is not None


def revoke_refresh_token(token: str) -> None:
    with db_session() as db:
        db.execute(
            update(refresh_sessions)
            .where(refresh_sessions.c.token_hash == hash_token(token), refresh_sessions.c.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )


def revoke_user_refresh_tokens(nickname: str) -> None:
    with db_session() as db:
        db.execute(
            update(refresh_sessions)
            .where(refresh_sessions.c.nickname == normalize_nickname(nickname), refresh_sessions.c.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )
