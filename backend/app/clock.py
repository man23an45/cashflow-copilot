"""Today's date in India. The server may run on UTC, where the day changes at 5:30 am India time."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))       # India has one time zone and no daylight saving


def today() -> date:
    return datetime.now(IST).date()
