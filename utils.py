"""Shared helpers with no database or network dependencies."""

import datetime
import math
from zoneinfo import ZoneInfo

VIRGINIA_TZ = ZoneInfo("America/New_York")
_TIME_FORMATS = ("%H:%M", "%I:%M %p")

def virginia_now() -> datetime.datetime:
    """Return the current time in Virginia, wherever the server is.

    Station dates and hours are Virginia local time.
    """
    return datetime.datetime.now(VIRGINIA_TZ)

def parse_time(value: str) -> datetime.time | None:
    """Parse a time such as ``19:00`` or ``7:00 PM``.

    Args:
        value: The time text, as scraped.

    Returns:
        The time, or None if it isn't in a supported format.
    """
    for time_format in _TIME_FORMATS:
        try:
            return datetime.datetime.strptime(value.strip(), time_format).time()
        except ValueError:
            continue
    return None

def has_closed(
    date: datetime.date, start_time: str, end_time: str, now: datetime.datetime
) -> bool:
    """Check whether a station visit is over.

    A visit whose end is earlier than its start runs past midnight. If the closing
    time can't be read, the visit is treated as open until the end of its date.

    Args:
        date: The date of the visit.
        start_time: Opening time, as scraped.
        end_time: Closing time, as scraped.
        now: The current time in Virginia.

    Returns:
        True if the visit has ended. A visit that hasn't started is not over.
    """
    end = parse_time(end_time)
    if end is None:
        return date < now.date()

    start = parse_time(start_time)
    if start is not None and end < start:
        date += datetime.timedelta(days=1)
    return datetime.datetime.combine(date, end) <= now.replace(tzinfo=None)

def visit_priority(
    date: datetime.date, start_time: str, end_time: str, now: datetime.datetime
) -> tuple[int, datetime.date]:
    """Rank a visit by how soon it can be used. Lower sorts first.

    The order is: open now, then later today, then future dates, soonest first. A
    visit today whose opening time can't be read counts as later today.

    Args:
        date: The date of the visit. The visit must not have closed.
        start_time: Opening time, as scraped.
        end_time: Closing time, as scraped.
        now: The current time in Virginia.

    Returns:
        A sort key. Visits with equal keys are equally soon.
    """
    if date > now.date():
        return 2, date

    start = parse_time(start_time)
    opened = (
        start is not None
        and datetime.datetime.combine(date, start) <= now.replace(tzinfo=None)
    )
    if opened and not has_closed(date, start_time, end_time, now):
        return 0, date
    return 1, date

def haversine(lat1, lon1, lat2, lon2):
    """Calculate the great-circle distance between two points on Earth.

    Args:
        lat1: Latitude of the first point, in decimal degrees.
        lon1: Longitude of the first point, in decimal degrees.
        lat2: Latitude of the second point, in decimal degrees.
        lon2: Longitude of the second point, in decimal degrees.

    Returns:
        Straight-line distance over the Earth's surface in kilometers. This is not
        driving distance.
    """
    # Convert decimal degrees to radians 
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])

    # Haversine formula 
    dlon = lon2 - lon1 
    dlat = lat2 - lat1 
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a)) 
    r = 6371 # Radius of earth in kilometers. Use 3956 for miles
    return c * r
