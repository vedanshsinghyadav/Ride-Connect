from datetime import UTC, date, datetime, time, timedelta, timezone

# India has a single time zone and no daylight saving, so a fixed offset is exact.
IST = timezone(timedelta(hours=5, minutes=30), "IST")


def as_utc(value: datetime) -> datetime:
    """Convert to UTC. SQLite drops the zone from stored times, so a time without one is already UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def iso(value: datetime) -> str:
    return as_utc(value).isoformat()


def indian_day(day: date) -> tuple[datetime, datetime]:
    """The start of a calendar day in India and the start of the next one, in UTC."""
    start = datetime.combine(day, time.min, IST).astimezone(UTC)
    return start, start + timedelta(days=1)


def in_words(value: datetime) -> str:
    local = as_utc(value).astimezone(IST)
    return f"{local.day} {local:%b}, {local:%I:%M %p}"
