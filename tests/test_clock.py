"""Factory days follow the factory's clock, not the server's."""

from datetime import UTC, date, datetime

import app.clock as clock


def test_the_factory_day_starts_at_local_midnight(app, monkeypatch):
    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 22, 20, 30, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(clock, "datetime", Fixed)
    monkeypatch.setitem(app.config, "DISPLAY_TIMEZONE", "Asia/Karachi")
    with app.app_context():
        assert clock.local_today() == date(2026, 12, 23)  # 01:30 in Karachi
    monkeypatch.setitem(app.config, "DISPLAY_TIMEZONE", "UTC")
    with app.app_context():
        assert clock.local_today() == date(2026, 12, 22)
