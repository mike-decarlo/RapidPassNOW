"""Tests for the iPhone Shortcut's list of today's stations: ``GET /shortcut/choices``."""

import datetime
import re

import pytest

from shortcut import build_choice_label, build_choices_title
from tests.helpers import days_from_now, make_station
from tests.test_shortcut import LINK, LINKS

URL = '/shortcut/choices?lat=38.8&lon=-77.3'


def add(db_session, *stations):
    """Save stations to the test database."""
    db_session.add_all(stations)
    db_session.commit()


def cities(reply):
    """The city on each row of a reply, in order."""
    return [label.split('\n')[0].split(' · ')[1] for label in reply['choices']]


def test_lists_todays_stations_nearest_first(client, db_session):
    """Every station still to come today is listed, by distance alone; others are not."""
    add(db_session,
        make_station(city='Far open', latitude=39.5, longitude=-77.3),
        make_station(city='Near later', start_time='12:00', latitude=38.81, longitude=-77.3),
        make_station(city='Middle open', latitude=39.0, longitude=-77.3),
        make_station(city='Closed', start_time='6:00', end_time='8:00', latitude=38.8),
        make_station(city='Tomorrow', date=days_from_now(1), latitude=38.8, longitude=-77.3),
        make_station(city='Yesterday', date=days_from_now(-1), latitude=38.8),
        make_station(city='No place', latitude=None, longitude=None))
    reply = client.get(URL).json()
    assert reply['found'] is True
    assert cities(reply) == ['Near later', 'Middle open', 'Far open']


def test_no_limit_on_number(client, db_session):
    """All of today's stations are listed, however many there are."""
    add(db_session, *[make_station(city=f'Place {n}', latitude=38.8 + n / 10)
                      for n in range(8)])
    reply = client.get(URL).json()
    assert cities(reply) == [f'Place {n}' for n in range(8)]


def test_labels_and_title(client, db_session):
    """Rows give distance, city, status and route; the title names today."""
    add(db_session,
        make_station(city='Sterling', description='VA 7 East to VA 28', latitude=38.8,
                     longitude=-77.3),
        make_station(city='Later', start_time='12:00', end_time='19:00', latitude=38.9,
                     longitude=-77.3))
    reply = client.get(URL).json()
    today = datetime.date.today()
    assert reply['title'] == f"Today, {today:%a, %b} {today.day} · nearest first"
    assert reply['choices'] == [
        '0.0 mi · Sterling · Open now until 7:00 PM\nVA 7 East to VA 28',
        '6.9 mi · Later · Opens 12:00 PM to 7:00 PM\nTest Station',
    ]


def test_coordinates_for_each_row(client, db_session):
    """Each row maps to its own station's coordinates."""
    add(db_session,
        make_station(city='A', latitude=38.81, longitude=-77.31),
        make_station(city='B', latitude=38.91, longitude=-77.21))
    reply = client.get(URL).json()
    assert set(reply['coordinates']) == set(reply['choices'])
    assert [reply['coordinates'][label] for label in reply['choices']] == [
        '38.81,-77.31', '38.91,-77.21',
    ]


def test_repeated_labels_are_made_unique(client, db_session):
    """Two stations that would read the same get different labels and both appear."""
    add(db_session,
        make_station(latitude=38.8, longitude=-77.3),
        make_station(latitude=38.8, longitude=-77.3),
        make_station(latitude=38.8, longitude=-77.3))
    reply = client.get(URL).json()
    first_lines = [label.split('\n')[0] for label in reply['choices']]
    assert first_lines == [
        '0.0 mi · Oakton · Open now until 7:00 PM',
        '0.0 mi · Oakton · Open now until 7:00 PM (2)',
        '0.0 mi · Oakton · Open now until 7:00 PM (3)',
    ]
    assert len(reply['coordinates']) == 3


def test_nothing_today(client, db_session):
    """With no station today there is a message, and nothing to choose."""
    add(db_session, make_station(date=days_from_now(1)))
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json() == {
        'found': False, 'message': 'No more RapidPass stations today.',
        'choices': [], 'coordinates': {},
    }


def test_nothing_left_tonight(client, db_session, virginia_clock):
    """After today's stations have closed, nothing is listed, not even tomorrow's."""
    add(db_session, make_station(), make_station(date=days_from_now(1)))
    virginia_clock.return_value = virginia_clock.return_value.replace(hour=20)
    assert client.get(URL).json()['found'] is False


@pytest.mark.parametrize('field', ['county', 'city', 'description', 'start_time', 'end_time'])
@pytest.mark.parametrize('text', LINKS)
def test_response_contains_no_link(client, db_session, field, text):
    """No scraped field can put a link in any text the phone shows."""
    add(db_session, make_station(**{field: text}))
    reply = client.get(URL).json()
    assert set(reply) == {'found', 'title', 'choices', 'coordinates'}
    for text_shown in [reply['title'], *reply['choices']]:
        text_shown = re.sub(r'\b\d+:\d\d [AP]M|\d+\.\d mi', '', text_shown)
        assert not LINK.search(text_shown)
    for value in reply['coordinates'].values():
        assert re.fullmatch(r'-?\d+\.\d+,-?\d+\.\d+', value)


@pytest.mark.parametrize('query', ['', '?lat=1', '?lat=91&lon=0', '?lat=0&lon=nan'])
def test_rejects_bad_coordinates(client, query):
    """Missing or impossible coordinates give a validation error."""
    assert client.get(f'/shortcut/choices{query}').status_code == 422


def test_label_for_unreadable_times():
    """Times that can't be read are shown as cleaned text, and count as not open yet."""
    now = datetime.datetime(2026, 12, 1, 9)
    station = make_station(date=now.date(), start_time='noon', end_time='late')
    assert build_choice_label(station, 1.609344, now) == (
        '1.0 mi · Oakton · Opens noon to late\nTest Station'
    )


def test_title_for_a_date():
    """The title starts with Today."""
    assert build_choices_title(datetime.date(2026, 12, 7)) == (
        'Today, Mon, Dec 7 · nearest first'
    )
