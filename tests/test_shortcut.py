"""Tests for the iPhone Shortcut: ``shortcut.py`` and ``GET /shortcut``."""

import datetime
import re

import pytest

from shortcut import build_message, format_day, format_time, plain_text
from tests.helpers import PROJECT_ROOT, days_from_now, make_station

URL = '/shortcut?lat=38.8&lon=-77.3'
TODAY = datetime.date(2026, 12, 1)
# A scheme, or a dot or at sign that joins two words, could be turned into a link
LINK = re.compile(r'//|\w[.:@]\w|www\.\w', re.IGNORECASE)


def build(now='2026-12-01T09:00', distance_km=0.0, **overrides):
    """Build the message's lines for a station visiting on December 1, 2026."""
    station = make_station(**({'date': TODAY} | overrides))
    now = datetime.datetime.fromisoformat(now)
    return build_message(station, distance_km, now).split('\n')


def test_message_has_everything():
    """The message gives the status, station, county, date, hours and distance."""
    assert build(distance_km=1.609344 * 2.44) == [
        'OPEN NOW', 'Oakton', 'Test Station', 'County: Fairfax', 'Today, Tue, Dec 1',
        '6:00 AM to 7:00 PM', '2.4 miles away (straight line)',
    ]


@pytest.mark.parametrize('now, status, day', [
    ('2026-12-01T05:59', 'NOT OPEN YET', 'Today, Tue, Dec 1'),
    ('2026-12-01T06:00', 'OPEN NOW', 'Today, Tue, Dec 1'),
    ('2026-12-01T18:59', 'OPEN NOW', 'Today, Tue, Dec 1'),
    ('2026-11-30T09:00', 'NOT OPEN YET', 'Tomorrow, Tue, Dec 1'),
    ('2026-11-29T09:00', 'NOT OPEN YET', 'Tue, Dec 1'),
])
def test_message_status_and_day(now, status, day):
    """The status and day are judged at the given time."""
    lines = build(now)
    assert (lines[0], lines[4]) == (status, day)


@pytest.mark.parametrize('text, expected', [
    ('6:00', '6:00 AM'), ('19:00', '7:00 PM'), ('0:30', '12:30 AM'), ('12:00', '12:00 PM'),
    ('7:05 PM', '7:05 PM'), ('noon', 'noon'), ('see a.com', 'see a. com'),
])
def test_format_time(text, expected):
    """Readable times become 12-hour; others are shown as they are, without links."""
    assert format_time(text) == expected


def test_format_day_across_a_year():
    """Tomorrow is recognized across a year boundary."""
    assert format_day(datetime.date(2027, 1, 1), datetime.date(2026, 12, 31)) == \
        'Tomorrow, Fri, Jan 1'


LINKS = [
    'http://evil.example/x', 'HTTPS://EVIL.EXAMPLE', 'www.evil.example', 'evil.example',
    'mailto:a@evil.example', 'tel:5551234567', '//evil.example', 'http:\\\\evil.example',
    'http:/​/evil.example', 'evil．example', 'evil​.​example',
    'http:///evil.example', 'ht\ntp://evil.example', '1.2.3.4', 'evil。example',
]


@pytest.mark.parametrize('text', LINKS)
def test_plain_text_breaks_links(text):
    """Nothing in the result can act as a link, however it is disguised."""
    assert not LINK.search(plain_text(f'go to {text} now'))


@pytest.mark.parametrize('text', [
    'from US 29 (Lee Hwy) / N Scott St to I-66 West', 'VA 7 (Loudoun St.) East', 'Fairfax Co. Pkwy', 'Stop #3: north',
])
def test_plain_text_leaves_normal_text_alone(text):
    """Ordinary descriptions are unchanged."""
    assert plain_text(text) == text


@pytest.mark.parametrize('text, expected', [
    ('two\nlines', 'two lines'), ('evil．example', 'evil. example'),
])
def test_plain_text_tidies_text(text, expected):
    """The result is one line, with full-width dots made plain."""
    assert plain_text(text) == expected


@pytest.mark.parametrize('field', ['county', 'city', 'description', 'start_time', 'end_time'])
@pytest.mark.parametrize('text', LINKS)
def test_response_contains_no_link(client, db_session, field, text):
    """No scraped field can put a link in the response, and the map URL is left out."""
    db_session.add(make_station(**{field: text}))
    db_session.commit()
    reply = client.get(URL).json()
    assert set(reply) == {'found', 'message', 'coordinates'}
    message = re.sub(r'\b\d+:\d\d [AP]M|\d+\.\d miles', '', reply['message'])
    assert not LINK.search(message)
    assert re.fullmatch(r'-?\d+\.\d+,-?\d+\.\d+', reply['coordinates'])


def test_response_for_a_station(client, db_session):
    """The response has the message and the station's coordinates."""
    db_session.add(make_station())
    db_session.commit()
    reply = client.get(URL).json()
    assert reply['found'] is True
    assert reply['message'].startswith('OPEN NOW\nOakton\n')
    assert reply['coordinates'] == '38.875992,-77.386089'


def test_response_when_nothing_is_found(client):
    """With no stations there is a message to show, and no coordinates."""
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json() == {
        'found': False, 'message': 'No upcoming RapidPass stations were found.',
    }


@pytest.mark.parametrize('minutes_later', [0, 10 * 60])
def test_same_station_as_nearest(client, db_session, virginia_clock, minutes_later):
    """Both endpoints choose alike, including when some stations have closed."""
    db_session.add_all([
        make_station(city='Near later', date=days_from_now(3), latitude=38.8, longitude=-77.3),
        make_station(city='Far open', latitude=37.0, longitude=-76.0),
        make_station(city='Tonight', start_time='18:00', end_time='23:00', latitude=38.0),
    ])
    db_session.commit()
    virginia_clock.return_value += datetime.timedelta(minutes=minutes_later)
    station = client.get('/nearest?lat=38.8&lon=-77.3').json()['station']
    reply = client.get(URL).json()
    assert reply['message'].split('\n')[1] == station['city']
    assert reply['coordinates'] == f"{station['latitude']},{station['longitude']}"


@pytest.mark.parametrize('query', ['', '?lat=1', '?lat=91&lon=0', '?lat=0&lon=nan'])
def test_rejects_bad_coordinates(client, query):
    """Missing or impossible coordinates give a validation error."""
    assert client.get(f'/shortcut{query}').status_code == 422


def test_instructions_use_no_action_that_opens_a_page():
    """No step of the written instructions is an action that opens a web page."""
    text = (PROJECT_ROOT / 'docs' / 'iphone-shortcut.md').read_text(encoding='utf-8')
    actions = re.findall(r'Add \*\*(.+?)\*\*', text)
    allowed = {'Get Current Location', 'Get Contents of URL', 'Get Dictionary Value',
               'If', 'Choose from List', 'Show Alert', 'Show Directions'}
    assert actions and set(actions) <= allowed
