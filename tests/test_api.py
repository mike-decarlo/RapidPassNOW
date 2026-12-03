"""Tests for the API endpoints in ``main.py``."""

import datetime
from unittest.mock import patch

import pytest
from database import Station
from tasks import run_scrape_task
from tests.helpers import MAP_URL, days_from_now, make_page, make_row, make_station


@pytest.fixture
def admin(client):
    """The test client, sending the configured admin token."""
    client.headers['X-Admin-Token'] = 'secret'
    with patch('main.settings.ADMIN_TOKEN', 'secret'):
        yield client


@pytest.fixture
def run_tasks_immediately(client):
    """Run queued scrapes on the spot, replacing the client fixture's mock."""
    with patch('tasks.run_scrape_task.delay', side_effect=run_scrape_task.apply):
        yield


@patch('tasks.run_scrape_task.delay')
def test_sync_data_queues_task(mock_delay, admin):
    """``/sync`` queues the scrape task once and reports success."""
    # The new implementation calls run_scrape_task.delay()
    mock_delay.return_value = None
    
    response = admin.post('/sync')
    
    assert response.status_code == 200
    assert response.json() == {'message': 'Sync task queued'}
    mock_delay.assert_called_once()

@patch('tasks.run_scrape_task.delay')
def test_sync_data_error(mock_delay, admin, capsys):
    """``/sync`` returns 503 when queueing fails; only the server log shows the cause."""
    # If the delay() call itself fails (e.g. Redis is down)
    mock_delay.side_effect = Exception('Redis connection error')
    
    response = admin.post('/sync')
    
    assert response.status_code == 503
    assert 'unavailable' in response.json()['detail']
    assert 'Redis' not in response.text
    assert 'Redis connection error' in capsys.readouterr().out

def test_get_nearest_no_stations(client):
    """``/nearest`` returns 404 when there are no stations."""
    response = client.get('/nearest?lat=40.7128&lon=-74.0060')
    assert response.status_code == 404
    assert response.json() == {'detail': 'No valid stations found.'}

def test_get_nearest_with_stations(client, db_session):
    """``/nearest`` returns a station and a distance of zero at its location."""
    db_session.add(Station(
        date=datetime.date.today(),
        start_time='08:00',
        end_time='10:00',
        county='Fairfax',
        city='Fairfax',
        description='Test Station',
        google_maps_url='http://google.com',
        latitude=40.7128,
        longitude=-74.0060,
    ))
    db_session.commit()

    response = client.get('/nearest?lat=40.7128&lon=-74.0060')
    assert response.status_code == 200
    data = response.json()
    assert data['station']['city'] == 'Fairfax'
    assert data['distance_km'] == 0.0


def test_get_nearest_picks_closest(client, db_session):
    """The closest of several stations wins, whatever order they're stored in."""
    db_session.add_all([
        make_station(description='Far', latitude=39.5),
        make_station(description='Near', latitude=38.88),
        make_station(description='Middle', latitude=39.0),
    ])
    db_session.commit()

    data = client.get('/nearest?lat=38.875992&lon=-77.386089').json()

    assert data['station']['description'] == 'Near'
    assert data['distance_km'] == pytest.approx(0.45, abs=0.01)


@pytest.mark.parametrize('unusable', [
    {'date': days_from_now(-1)},
    {'latitude': None},
    {'longitude': None},
])
def test_get_nearest_ignores_unusable_stations(client, db_session, unusable):
    """Past stations and those without full coordinates are never returned."""
    db_session.add_all([
        make_station(description='Unusable', **unusable),
        make_station(description='Usable', latitude=39.5),
    ])
    db_session.commit()

    response = client.get('/nearest?lat=38.875992&lon=-77.386089')

    assert response.json()['station']['description'] == 'Usable'


def test_get_nearest_response_fields(client, db_session):
    """The response has every documented field with the stored values."""
    db_session.add(make_station())
    db_session.commit()

    data = client.get('/nearest?lat=38.875992&lon=-77.386089').json()

    station = data['station']
    assert isinstance(station.pop('id'), int)
    assert station == {
        'date': days_from_now(0).isoformat(), 'start_time': '6:00',
        'end_time': '19:00', 'county': 'Fairfax', 'city': 'Oakton',
        'description': 'Test Station', 'google_maps_url': MAP_URL,
        'latitude': 38.875992, 'longitude': -77.386089,
    }
    assert data['distance_km'] == 0.0


@pytest.mark.parametrize('query', ['', '?lat=1', '?lon=1', '?lat=abc&lon=1'])
def test_get_nearest_rejects_missing_or_non_numeric_input(client, query):
    """Missing or non-numeric coordinates give a validation error."""
    assert client.get(f'/nearest{query}').status_code == 422


def test_sync_requires_post(client):
    """Visiting ``/sync`` in a browser must not queue a scrape."""
    with patch('tasks.run_scrape_task.delay') as delay:
        assert client.get('/sync').status_code in (404, 405)
    delay.assert_not_called()


@patch('scraper.requests.get', return_value=make_page(make_row()))
def test_sync_then_nearest_workflow(mock_get, admin, client, run_tasks_immediately):
    """Syncing scrapes the site, after which the station can be found."""

    assert admin.post('/sync').status_code == 200

    response = client.get('/nearest?lat=38.875992&lon=-77.386089')
    assert response.json()['station']['description'] == 'Test Station'


@patch('scraper.requests.get')
def test_failed_sync_keeps_last_good_data(
    mock_get, admin, client, db_session, run_tasks_immediately
):
    """If a scrape fails, existing stations are still served."""
    mock_get.return_value.status_code = 503
    db_session.add(make_station())
    db_session.commit()

    admin.post('/sync')

    mock_get.assert_called()
    assert client.get('/nearest?lat=38.8&lon=-77.3').status_code == 200


@pytest.mark.parametrize('name', ['lat', 'lon'])
@pytest.mark.parametrize('value', ['inf', '-inf', 'nan', '1e400', '181', '-181'])
def test_get_nearest_rejects_impossible_values(client, db_session, name, value):
    """Infinite, NaN and out-of-range coordinates give a validation error."""
    db_session.add(make_station())
    db_session.commit()
    query = {'lat': '0', 'lon': '0', name: value}
    response = client.get('/nearest', params=query)
    assert response.status_code == 422
    assert response.json()['detail'][0]['loc'] == ['query', name]


@pytest.mark.parametrize('lat, lon, status', [
    (90, 180, 200), (-90, -180, 200),
    (90.001, 0, 422), (-90.001, 0, 422), (0, 180.001, 422), (0, -180.001, 422),
])
def test_get_nearest_coordinate_limits(client, db_session, lat, lon, status):
    """The limits themselves are valid; anything beyond them is not."""
    db_session.add(make_station())
    db_session.commit()
    assert client.get(f'/nearest?lat={lat}&lon={lon}').status_code == status


def test_get_nearest_skips_stations_closed_for_the_day(client, db_session):
    """A station that has already closed today is not returned."""
    db_session.add_all([
        make_station(description='Closed', start_time='6:00', end_time='8:59'),
        make_station(description='Upcoming', latitude=39.5, date=days_from_now(1)),
    ])
    db_session.commit()
    data = client.get('/nearest?lat=38.875992&lon=-77.386089').json()
    assert data['station']['description'] == 'Upcoming'


def test_get_nearest_prefers_soonest_date_at_same_place(client, db_session):
    """When one place has several visits, the soonest is returned."""
    for days in (20, 2):
        db_session.add(make_station(date=days_from_now(days)))
        db_session.commit()
    data = client.get('/nearest?lat=38.875992&lon=-77.386089').json()
    assert data['station']['date'] == days_from_now(2).isoformat()


def test_get_nearest_returns_station_opening_later_today(client, db_session):
    """A station that hasn't opened yet today is still offered."""
    db_session.add(make_station(start_time='12:00', end_time='19:00'))
    db_session.commit()
    assert client.get('/nearest?lat=38.8&lon=-77.3').status_code == 200


def test_get_nearest_404_when_everything_has_closed(client, db_session):
    """If the only station has closed, nothing is returned."""
    db_session.add(make_station(end_time='8:00'))
    db_session.commit()
    assert client.get('/nearest?lat=38.8&lon=-77.3').status_code == 404


def test_get_nearest_uses_virginia_date(client, db_session, virginia_clock):
    """Today is decided by Virginia's clock, not the server's."""
    db_session.add(make_station(date=days_from_now(-1)))
    db_session.commit()
    virginia_clock.return_value -= datetime.timedelta(days=1)
    assert client.get('/nearest?lat=38.8&lon=-77.3').status_code == 200


@pytest.mark.parametrize('sooner, later', [
    # open now beats later today, even when the second is much closer
    ({}, {'start_time': '12:00'}),
    # later today beats tomorrow
    ({'start_time': '12:00'}, {'date': days_from_now(1)}),
    # an earlier date beats a later one
    ({'date': days_from_now(1)}, {'date': days_from_now(2)}),
])
@pytest.mark.parametrize('sooner_first', [True, False])
def test_get_nearest_prefers_sooner_over_closer(
    client, db_session, sooner, later, sooner_first
):
    """A sooner station wins over a closer one, whatever order they're stored in."""
    stations = [
        make_station(description='Sooner', latitude=39.5, **sooner),
        make_station(description='Later', **later),
    ]
    for station in stations if sooner_first else reversed(stations):
        db_session.add(station)
        db_session.commit()

    data = client.get('/nearest?lat=38.875992&lon=-77.386089').json()

    assert data['station']['description'] == 'Sooner'
    assert data['distance_km'] == pytest.approx(69.4, abs=0.1)


@pytest.mark.parametrize('when', [
    {'start_time': '12:00'}, {'date': days_from_now(3)},
])
def test_get_nearest_picks_closest_of_equally_soon(client, db_session, when):
    """Distance decides between stations that are equally soon."""
    db_session.add_all([
        make_station(description='Far', latitude=39.5, **when),
        make_station(description='Near', **when),
    ])
    db_session.commit()
    data = client.get('/nearest?lat=38.875992&lon=-77.386089').json()
    assert data['station']['description'] == 'Near'


def test_get_nearest_changes_as_stations_open_and_close(
    client, db_session, virginia_clock
):
    """Through the day the answer follows whichever station is open."""
    db_session.add_all([
        make_station(description='Morning', start_time='6:00', end_time='12:00'),
        make_station(description='Afternoon', start_time='12:00', end_time='19:00'),
        make_station(description='Tomorrow', date=days_from_now(1)),
    ])
    db_session.commit()
    found = []
    for hour in (9, 12, 19):
        virginia_clock.return_value = virginia_clock.return_value.replace(hour=hour)
        data = client.get('/nearest?lat=38.875992&lon=-77.386089').json()
        found.append(data['station']['description'])
    assert found == ['Morning', 'Afternoon', 'Tomorrow']
