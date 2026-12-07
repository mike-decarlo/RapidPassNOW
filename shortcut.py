"""Builds the replies for the iPhone Shortcut (``GET /shortcut`` and
``GET /shortcut/choices``).

The Shortcut only displays the message and starts directions, so wording is decided
here and can change without editing the Shortcut. See ``docs/iphone-shortcut.md``.
"""

import datetime
import re
import unicodedata

from database import Station
from utils import parse_time, visit_priority

KM_PER_MILE = 1.609344

def plain_text(text: str) -> str:
    """Make scraped text safe to display: one line, with nothing that acts as a link.

    A space is put after each dot, colon and at sign that joins two words, and double
    slashes are removed, so ``http://a.com`` becomes ``http: a. com``.

    Args:
        text: Any text from the RapidPass site.

    Returns:
        The readable text, with lookalike characters such as full-width dots made plain.
    """
    text = unicodedata.normalize("NFKC", text)
    # Drop invisible characters, which could hide the joins looked for below
    text = "".join(c for c in text if c.isspace() or unicodedata.category(c)[0] != "C")
    text = re.sub(r"[\\/]{2,}", " ", text)
    text = re.sub(r"[.:@。](?=\w)", r"\g<0> ", text)
    return " ".join(text.split())

def format_time(value: str) -> str:
    """Format a scraped time such as ``19:00`` as ``7:00 PM``.

    Args:
        value: The time text, as scraped.

    Returns:
        The 12-hour time, or the cleaned original if it can't be read.
    """
    time = parse_time(value)
    if time is None:
        return plain_text(value)
    return time.strftime("%I:%M %p").lstrip("0")

def format_day(date: datetime.date, today: datetime.date) -> str:
    """Format a visit's date, such as ``Today, Tue, Dec 1``.

    Args:
        date: The date of the visit.
        today: Today's date in Virginia.

    Returns:
        The date, starting with Today or Tomorrow when it is.
    """
    text = f"{date:%a, %b} {date.day}"
    prefix = {0: "Today, ", 1: "Tomorrow, "}.get((date - today).days, "")
    return prefix + text

def build_message(station: Station, distance_km: float, now: datetime.datetime) -> str:
    """Describe a station for display on the phone.

    Args:
        station: The chosen station. It must not have closed.
        distance_km: Straight-line distance to it.
        now: The current time in Virginia.

    Returns:
        Several lines of plain text.
    """
    priority, _ = visit_priority(station.date, station.start_time, station.end_time, now)
    hours = f"{format_time(station.start_time)} to {format_time(station.end_time)}"
    return "\n".join([
        "OPEN NOW" if priority == 0 else "NOT OPEN YET",
        plain_text(station.city),
        plain_text(station.description),
        f"County: {plain_text(station.county)}",
        format_day(station.date, now.date()),
        hours,
        f"{distance_km / KM_PER_MILE:.1f} miles away (straight line)",
    ])

def build_choice_label(station: Station, distance_km: float, now: datetime.datetime) -> str:
    """Describe a station in two lines, for one row of the Shortcut's list.

    Line 1 is the distance, city and whether it is open, such as
    ``2.3 mi · Sterling · Open now until 7:00 PM``. Line 2 is the route description.

    Args:
        station: A station visiting today that hasn't closed.
        distance_km: Straight-line distance to it.
        now: The current time in Virginia.

    Returns:
        The label.
    """
    priority, _ = visit_priority(station.date, station.start_time, station.end_time, now)
    end = format_time(station.end_time)
    if priority == 0:
        status = f"Open now until {end}"
    else:
        status = f"Opens {format_time(station.start_time)} to {end}"
    miles = distance_km / KM_PER_MILE
    first = f"{miles:.1f} mi · {plain_text(station.city)} · {status}"
    return "\n".join([first, plain_text(station.description)])

def build_choices_title(today: datetime.date) -> str:
    """Title for the Shortcut's list, such as ``Today, Mon, Dec 7 · nearest first``.

    Args:
        today: Today's date in Virginia.

    Returns:
        The title.
    """
    return f"{format_day(today, today)} · nearest first"
