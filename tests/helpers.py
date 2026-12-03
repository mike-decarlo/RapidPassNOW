"""Builders and constants shared by several test modules."""

import datetime
from pathlib import Path
from unittest.mock import MagicMock

from database import Station

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAP_URL = 'http://maps.google.com/maps?q=38.875992,-77.386089'
MAP_COORDINATES = (38.875992, -77.386089)


def days_from_now(days):
    """Return the date the given number of days from today."""
    return datetime.date.today() + datetime.timedelta(days=days)


def make_row(date=None, start='6:00', end='19:00', description='Test Station',
             link=f'<a href="{MAP_URL}">Map</a>'):
    """Build one locations-table row. ``date`` may be a date or raw text."""
    date = date or days_from_now(30)
    if isinstance(date, datetime.date):
        date = date.strftime('%m/%d/%y')
    cells = [date, start, end, 'Fairfax', 'Oakton', description, link]
    return '<tr>' + ''.join(f'<td>{cell}</td>' for cell in cells) + '</tr>'


def make_page(*rows):
    """Build a mock HTTP response: a locations page with a header and rows."""
    header = '<tr>' + '<th>Header</th>' * 7 + '</tr>'
    return MagicMock(status_code=200, text=f'<table>{header}{"".join(rows)}</table>')


def make_station(**overrides):
    """Build an unsaved station visiting today, with any fields overridden."""
    fields = {
        'date': days_from_now(0), 'start_time': '6:00', 'end_time': '19:00',
        'county': 'Fairfax', 'city': 'Oakton', 'description': 'Test Station',
        'google_maps_url': MAP_URL,
        'latitude': MAP_COORDINATES[0], 'longitude': MAP_COORDINATES[1],
    }
    return Station(**(fields | overrides))
