"""Tests for the helpers in ``utils.py``."""

import datetime

import pytest

from utils import has_closed, haversine, parse_time, virginia_now, visit_priority

def test_haversine_distance():
    """New York to London is about 5570 km."""
    # Test distance between two known points (e.g., New York and London)
    # NY: 40.7128, -74.0060
    # London: 51.5074, -0.1278
    # Approximate distance is ~5570 km
    lat1, lon1 = 40.7128, -74.0060
    lat2, lon2 = 51.5074, -0.1278
    
    distance = haversine(lat1, lon1, lat2, lon2)
    assert distance == pytest.approx(5570, abs=50) # Allow for some approximation

def test_haversine_same_point():
    """A point is zero distance from itself."""
    # Distance between the same point should be 0
    lat, lon = 40.7128, -74.0060
    distance = haversine(lat, lon, lat, lon)
    assert distance == 0

def test_haversine_nearby_points():
    """Points a few meters apart are more than 0 and less than 1 km apart."""
    # Test very close points
    lat1, lon1 = 40.7128, -74.0060
    lat2, lon2 = 40.7129, -74.0061
    distance = haversine(lat1, lon1, lat2, lon2)
    assert distance > 0
    assert distance < 1 # Should be less than 1 km


def test_haversine_one_degree():
    """One degree along the equator or a meridian is about 111.19 km."""
    assert haversine(0, 0, 0, 1) == pytest.approx(111.19, abs=0.01)
    assert haversine(0, 0, 1, 0) == pytest.approx(111.19, abs=0.01)


def test_haversine_is_symmetric():
    """Distance is the same in both directions."""
    there = haversine(38.9, -77.0, 37.5, -77.4)
    assert there == pytest.approx(haversine(37.5, -77.4, 38.9, -77.0))


def test_haversine_crosses_date_line():
    """Points either side of the 180th meridian are close together."""
    assert haversine(0, 179.5, 0, -179.5) == pytest.approx(111.19, abs=0.01)


@pytest.mark.parametrize('lat', range(-90, 91, 15))
def test_haversine_antipodes(lat):
    """Opposite points are half the Earth's circumference apart."""
    assert haversine(lat, 10, -lat, -170) == pytest.approx(20015, abs=1)


@pytest.mark.parametrize('text, expected', [
    ('6:00', datetime.time(6)),
    ('19:00', datetime.time(19)),
    (' 7:30 PM ', datetime.time(19, 30)),
    ('12:00 AM', datetime.time(0)),
    ('', None),
    ('noon', None),
])
def test_parse_time(text, expected):
    """12- and 24-hour times are parsed; anything else gives None."""
    assert parse_time(text) == expected


@pytest.mark.parametrize('start, end, now, closed', [
    ('6:00', '19:00', '2026-12-01 05:00', False),  # not open yet
    ('6:00', '19:00', '2026-12-01 18:59', False),
    ('6:00', '19:00', '2026-12-01 19:00', True),   # exactly closing time
    ('6:00', '19:00', '2026-11-30 23:00', False),  # day before
    ('6:00', '19:00', '2026-12-02 00:01', True),   # day after
    ('6:00 AM', '7:00 PM', '2026-12-01 19:01', True),
    ('20:00', '2:00', '2026-12-01 23:00', False),  # runs past midnight
    ('20:00', '2:00', '2026-12-02 02:00', True),
    ('12:00', '12:00', '2026-12-01 11:00', False),  # occurs on the live site
    ('12:00', '12:00', '2026-12-01 12:00', True),
    ('6:00', 'late', '2026-12-01 23:59', False),   # unreadable closing time
    ('6:00', 'late', '2026-12-02 00:00', True),
])
def test_has_closed(start, end, now, closed):
    """A visit on December 1 is over once its closing time is reached."""
    now = datetime.datetime.fromisoformat(now)
    assert has_closed(datetime.date(2026, 12, 1), start, end, now) is closed


def test_virginia_now_is_current_eastern_time():
    """The clock is the current instant, in Eastern time."""
    now = virginia_now()
    assert str(now.tzinfo) == 'America/New_York'
    assert abs(now - datetime.datetime.now(datetime.UTC)) < datetime.timedelta(seconds=5)


@pytest.mark.parametrize('start, end, now, group', [
    ('6:00', '19:00', '2026-12-01 05:59', 1),  # later today
    ('6:00', '19:00', '2026-12-01 06:00', 0),  # exactly opening time
    ('6:00', '19:00', '2026-12-01 18:59', 0),
    ('6:00', '19:00', '2026-11-30 23:59', 2),  # day before
    ('6:00', 'late', '2026-12-01 23:00', 0),   # unreadable closing time
    ('early', '19:00', '2026-12-01 09:00', 1),  # unreadable opening time
    ('20:00', '2:00', '2026-12-01 23:00', 0),  # runs past midnight
])
def test_visit_priority(start, end, now, group):
    """A December 1 visit is open now (0), later today (1) or in the future (2)."""
    date = datetime.date(2026, 12, 1)
    now = datetime.datetime.fromisoformat(now)
    assert visit_priority(date, start, end, now) == (group, date)
