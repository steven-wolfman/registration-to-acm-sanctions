from datetime import datetime
from zoneinfo import ZoneInfo


TORONTO = ZoneInfo("America/Toronto")


def parse_registration_date(value: object) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.strip())
    else:
        raise ValueError(f"Invalid registration date: {value!r}")

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=TORONTO)
    return parsed.astimezone(TORONTO)
