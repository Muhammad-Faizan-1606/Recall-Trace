"""A user can inspect and revoke only their own authentication registry entries."""

from dataclasses import dataclass
from datetime import timedelta

from flask import abort, session
from flask_login import current_user
from sqlalchemy import select

from app.extensions import db
from app.models import AuthSession, User, now
from app.services.auth import digest

# Mirrors the checks in app/__init__.py load_user: a session is live only while it is
# unrevoked, unexpired, used in the last 30 minutes and issued for the current password.
IDLE_LIMIT = timedelta(minutes=30)


@dataclass(frozen=True)
class SessionView:
    row: AuthSession
    state: str  # "current", "live", "signed_out" or "ended"

    @property
    def live(self):
        return self.state in ("current", "live")


def state_of(row, user, current_digest, at=None):
    at = at or now()
    if row.revoked_at is not None:
        return "signed_out"
    if (
        row.expires_at <= at
        or row.last_seen_at <= at - IDLE_LIMIT
        or row.auth_version != user.auth_version
    ):
        return "ended"
    return "current" if row.token_digest == current_digest else "live"


def overview():
    """This user's latest sessions with their state, newest first."""
    current_digest = digest(session.get("auth_ref", ""))
    at = now()
    return [SessionView(r, state_of(r, current_user, current_digest, at)) for r in own_sessions()]


def own_sessions():
    return db.session.scalars(
        select(AuthSession)
        .where(AuthSession.user_id == current_user.id)
        .order_by(AuthSession.created_at.desc(), AuthSession.id)
        .limit(100)
    ).all()


def revoke(session_id):
    # Same lock order as password recovery: user first, then registry rows.
    db.session.scalar(select(User).where(User.id == current_user.id).with_for_update())
    row = db.session.scalar(
        select(AuthSession)
        .where(
            AuthSession.id == session_id,
            AuthSession.user_id == current_user.id,
        )
        .with_for_update()
    )
    if row is None:
        abort(404)
    if row.revoked_at is None:
        row.revoked_at = now()
    is_current = row.token_digest == digest(session.get("auth_ref", ""))
    db.session.commit()
    return is_current


def revoke_others():
    """Sign out every other live session of this user; returns how many were revoked."""
    # Same lock order as revoke() and password recovery: user first, then registry rows.
    db.session.scalar(select(User).where(User.id == current_user.id).with_for_update())
    current_digest = digest(session.get("auth_ref", ""))
    rows = db.session.scalars(
        select(AuthSession)
        .where(
            AuthSession.user_id == current_user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.token_digest != current_digest,
        )
        .order_by(AuthSession.id)
        .with_for_update()
    ).all()
    stamp = now()
    for row in rows:
        row.revoked_at = stamp
    db.session.commit()
    return len(rows)
