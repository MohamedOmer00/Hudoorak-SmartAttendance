from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    ACADEMIC_TIMEZONE = ZoneInfo("Africa/Khartoum")
except ZoneInfoNotFoundError:
    # Windows installations without the optional IANA tzdata package need a
    # deterministic Khartoum fallback (UTC+02:00; Sudan has no seasonal DST).
    ACADEMIC_TIMEZONE = timezone(timedelta(hours=2), name="Africa/Khartoum")
UTC = timezone.utc


def _stored_utc(value: datetime) -> datetime:
    # SQLite may return timezone-naive values although the stored contract is UTC.
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def term_utc_bounds(starts_on: date, ends_on: date) -> tuple[datetime, datetime]:
    """Return [start, end) bounds; the term end date is inclusive in Africa/Khartoum."""
    start_local = datetime.combine(starts_on, time.min, tzinfo=ACADEMIC_TIMEZONE)
    end_exclusive_local = datetime.combine(ends_on + timedelta(days=1), time.min, tzinfo=ACADEMIC_TIMEZONE)
    return start_local.astimezone(UTC), end_exclusive_local.astimezone(UTC)


def session_fits_term(
    starts_at: datetime,
    ends_at: datetime,
    term_starts_on: date,
    term_ends_on: date,
) -> bool:
    """A lecture must fit wholly inside the term's inclusive local-date window."""
    start_bound, end_exclusive_bound = term_utc_bounds(term_starts_on, term_ends_on)
    starts_utc = _stored_utc(starts_at)
    ends_utc = _stored_utc(ends_at)
    return starts_utc >= start_bound and ends_utc > starts_utc and ends_utc <= end_exclusive_bound
