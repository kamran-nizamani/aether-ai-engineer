from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def business_day(timestamp: datetime, zone: ZoneInfo):
    local_timestamp = timestamp.astimezone(timezone.utc)
    return local_timestamp.date()
