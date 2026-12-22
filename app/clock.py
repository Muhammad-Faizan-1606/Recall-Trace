"""The factory's own calendar and clock.

Moments are stored in UTC. People, shifts and ex-factory dates follow the local day, so
"today" and every time shown on screen use DISPLAY_TIMEZONE (Asia/Karachi unless set).
"""

from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import current_app, has_app_context

DEFAULT_TIMEZONE = "Asia/Karachi"


def local_zone():
    name = DEFAULT_TIMEZONE
    if has_app_context():
        name = current_app.config.get("DISPLAY_TIMEZONE") or DEFAULT_TIMEZONE
    if name == "UTC":
        return UTC
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        if name != DEFAULT_TIMEZONE:
            raise
        # A server without the time zone database: Pakistan keeps UTC+5 all year.
        return timezone(timedelta(hours=5), "PKT")


def local_now():
    return datetime.now(local_zone())


def local_today():
    """The day it is at the factory, which is not always the server's day."""
    return local_now().date()


def to_local(value):
    return value.astimezone(local_zone()) if value.tzinfo is not None else value
