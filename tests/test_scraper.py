"""Tests for ``scraper.py``. The HTTP request is always mocked."""

import datetime
import runpy
from unittest.mock import patch

import pytest
import requests

from database import Station, SystemMetadata
from scraper import URL, ScrapeError, parse_google_maps_url, scrape_locations
from tests.helpers import (
    MAP_COORDINATES, MAP_URL, PROJECT_ROOT, days_from_now, make_page, make_row,
    make_station,
)


@pytest.fixture
def future_date():
    """A date 30 days ahead, so stations using it are never purged."""
    return days_from_now(30)


@pytest.mark.parametrize('url', [
    MAP_URL,
    'https://maps.google.com/?q=38.875992,-77.386089',
    'https://maps.google.com/maps?z=12&q=38.875992%2C-77.386089',
    'https://www.google.com/maps/search/?api=1&query=38.875992,-77.386089',
    'https://www.google.com/maps/@38.875992,-77.386089,15z',
    'https://www.google.com/maps/place/38.875992,-77.386089',
])
def test_parse_google_maps_url(url):
    """Coordinates are extracted from each supported URL format."""
    assert parse_google_maps_url(url) == (38.875992, -77.386089)


@pytest.mark.parametrize('url', [
    '',
    'https://maps.google.com/',
    'https://maps.google.com/?q=Fairfax,VA',
    'https://maps.google.com/?q=138.8,-77.3',
])
def test_parse_google_maps_url_without_valid_coordinates(url):
    """URLs without coordinates, or with out-of-range ones, give ``(None, None)``."""
    assert parse_google_maps_url(url) == (None, None)


@patch('scraper.requests.get')
def test_scrape_locations_success(mock_get, db_session, future_date):
    """A scrape saves the station with coordinates and records its time."""
    mock_get.return_value = make_page(make_row(future_date))

    scrape_locations(db_session)

    station = db_session.query(Station).one()
    assert station.date == future_date
    assert station.description == 'Test Station'
    assert (station.latitude, station.longitude) == (38.875992, -77.386089)

    metadata = db_session.query(SystemMetadata).filter(
        SystemMetadata.key == 'last_successful_scrape'
    ).one()
    assert metadata.value is not None


@patch('scraper.requests.get')
def test_rescrape_backfills_coordinates_without_duplicating(
    mock_get, db_session, future_date
):
    """Scraping again fills in missing coordinates instead of adding a row."""
    mock_get.return_value = make_page(make_row(future_date))
    scrape_locations(db_session)
    station = db_session.query(Station).one()
    station.latitude = station.longitude = None
    db_session.commit()

    scrape_locations(db_session)

    station = db_session.query(Station).one()
    assert (station.latitude, station.longitude) == (38.875992, -77.386089)


@patch('scraper.requests.get')
def test_scraped_station_is_returned_by_nearest(
    mock_get, client, db_session, future_date
):
    """A scraped station can be found through ``/nearest``."""
    mock_get.return_value = make_page(make_row(future_date))
    scrape_locations(db_session)

    response = client.get('/nearest?lat=38.875992&lon=-77.386089')

    assert response.status_code == 200
    assert response.json()['station']['description'] == 'Test Station'


@patch('scraper.requests.get')
def test_scrape_locations_failure(mock_get, db_session):
    """An HTTP error raises and saves nothing."""
    mock_get.return_value.status_code = 500

    with pytest.raises(Exception, match='Failed to fetch URL: 500'):
        scrape_locations(db_session)

    assert db_session.query(Station).count() == 0
    assert db_session.query(SystemMetadata).count() == 0


@pytest.fixture
def scrape(db_session):
    """Return a function that scrapes a page of rows and returns all stations."""
    def run(*rows):
        """Scrape a mocked page made of the given rows."""
        with patch('scraper.requests.get', return_value=make_page(*rows)) as get:
            scrape_locations(db_session)
        assert get.call_args.args == (URL,)
        return db_session.query(Station).order_by(Station.id).all()
    return run


def test_every_field_is_saved_and_trimmed(scrape, future_date):
    """Each column goes to its own field, without surrounding whitespace."""
    (station,) = scrape(make_row(future_date, ' 6:00 ', ' 19:00 ', ' Somewhere '))
    assert station.date == future_date
    assert (station.start_time, station.end_time) == ('6:00', '19:00')
    assert (station.county, station.city) == ('Fairfax', 'Oakton')
    assert station.description == 'Somewhere'
    assert station.google_maps_url == MAP_URL
    assert (station.latitude, station.longitude) == MAP_COORDINATES


@pytest.mark.parametrize('bad_row', [
    '<tr><td>too</td><td>short</td></tr>',
    make_row(link='no link'),
    make_row(link='<a>no href</a>'),
    make_row(date='not a date'),
])
def test_bad_rows_are_skipped(scrape, bad_row):
    """An unusable row is skipped and the rows around it are kept."""
    stations = scrape(make_row(description='A'), bad_row, make_row(description='B'))
    assert [s.description for s in stations] == ['A', 'B']


def test_station_without_coordinates_is_saved(scrape):
    """A link that can't be parsed still saves the station, without coordinates."""
    (station,) = scrape(make_row(link='<a href="https://maps.app.goo.gl/x">Map</a>'))
    assert (station.latitude, station.longitude) == (None, None)


@pytest.mark.parametrize('other', [
    {'date': days_from_now(31)}, {'start': '7:00'}, {'description': 'Other'},
])
def test_distinct_visits_are_kept(scrape, other):
    """A different date, start time or description is a different visit."""
    scrape(make_row())
    assert len(scrape(make_row(), make_row(**other))) == 2


def test_rescrape_leaves_existing_coordinates_alone(scrape, db_session, future_date):
    """Coordinates that are already stored aren't replaced."""
    db_session.add(make_station(date=future_date, latitude=1.0, longitude=2.0))
    db_session.commit()
    (station,) = scrape(make_row(future_date))
    assert (station.latitude, station.longitude) == (1.0, 2.0)


def test_expired_stations_are_purged(scrape, db_session):
    """Past stations are removed, whether stored earlier or just scraped."""
    db_session.add(make_station(date=days_from_now(-1), description='Old'))
    db_session.commit()
    stations = scrape(make_row(days_from_now(-2), description='Older'), make_row())
    assert [s.description for s in stations] == ['Test Station']


def test_metadata_is_updated_in_place(scrape, db_session):
    """A scrape overwrites the previous timestamp instead of adding a record."""
    db_session.add(SystemMetadata(key='last_successful_scrape', value='old'))
    db_session.commit()
    scrape(make_row())
    assert db_session.query(SystemMetadata).one().value != 'old'


@patch('scraper.requests.get')
def test_page_without_table_is_an_error(mock_get, db_session):
    """A page with no table raises and records no success."""
    mock_get.return_value.status_code = 200
    mock_get.return_value.text = '<p>Down for maintenance</p>'
    with pytest.raises(Exception, match='Could not find the locations table'):
        scrape_locations(db_session)
    assert db_session.query(SystemMetadata).count() == 0


@patch('scraper.requests.get', side_effect=requests.ConnectionError('offline'))
def test_network_error_is_raised(mock_get, db_session):
    """Network errors reach the caller, so the task can retry."""
    with pytest.raises(requests.ConnectionError):
        scrape_locations(db_session)


@patch('scraper.requests.get', return_value=make_page(make_row()))
def test_running_scraper_directly(mock_get, db_session):
    """``python scraper.py`` scrapes without Celery."""
    runpy.run_path(str(PROJECT_ROOT / 'scraper.py'), run_name='__main__')
    assert db_session.query(Station).count() == 1


@patch('scraper.requests.get', side_effect=requests.ConnectionError('offline'))
def test_running_scraper_directly_reports_errors(mock_get, capsys):
    """``python scraper.py`` prints an error instead of a traceback."""
    runpy.run_path(str(PROJECT_ROOT / 'scraper.py'), run_name='__main__')
    assert 'An error occurred: offline' in capsys.readouterr().out


@patch('scraper.requests.get', return_value=make_page(make_row()))
def test_request_has_timeout(mock_get, db_session):
    """The request can't hang forever."""
    scrape_locations(db_session)
    assert mock_get.call_args.kwargs.get('timeout')


def test_duplicate_rows_on_one_page_are_saved_once(scrape):
    """The same visit listed twice is stored once."""
    assert len(scrape(make_row(), make_row())) == 1


def test_changed_hours_are_updated(scrape):
    """A new closing time on the site replaces the stored one."""
    scrape(make_row(end='19:00'))
    (station,) = scrape(make_row(end='15:00'))
    assert station.end_time == '15:00'


def test_cancelled_visits_are_removed(scrape):
    """A visit that disappears from the site is no longer offered."""
    scrape(make_row(description='Cancelled'), make_row(description='Kept'))
    stations = scrape(make_row(description='Kept'))
    assert [s.description for s in stations] == ['Kept']


@pytest.mark.parametrize('rows', [[], ['<tr><td>new</td><td>layout</td></tr>']])
def test_scrape_with_no_usable_rows_changes_nothing(scrape, db_session, rows):
    """If the site's layout changes, the scrape fails and the data is kept."""
    scrape(make_row())
    metadata = db_session.query(SystemMetadata).one()
    metadata.value = 'earlier'
    db_session.commit()

    with pytest.raises(ScrapeError, match='no usable rows'):
        scrape(*rows)
    db_session.rollback()

    assert db_session.query(Station).count() == 1
    assert db_session.query(SystemMetadata).one().value == 'earlier'


def test_cancelled_visits_are_kept_if_a_row_is_unreadable(scrape):
    """A missing visit might be the unreadable row, so it isn't removed."""
    scrape(make_row(description='Missing'), make_row(description='Kept'))
    stations = scrape(make_row(description='Kept'), make_row(date='unreadable'))
    assert [s.description for s in stations] == ['Missing', 'Kept']


@pytest.mark.parametrize('days, kept', [(0, True), (1, False)])
def test_only_future_visits_are_removed(scrape, db_session, monkeypatch, days, kept):
    """A visit today stays even if the site stops listing it."""
    noon = datetime.datetime.combine(days_from_now(0), datetime.time(12))
    monkeypatch.setattr('scraper.virginia_now', lambda: noon)
    db_session.add(make_station(date=days_from_now(days), description='Unlisted'))
    db_session.commit()
    found = {s.description for s in scrape(make_row())}
    assert ('Unlisted' in found) is kept


def test_changed_start_time_replaces_visit(scrape):
    """A visit moved to another time doesn't leave the old one behind."""
    scrape(make_row(start='6:00'))
    (station,) = scrape(make_row(start='7:00'))
    assert station.start_time == '7:00'


def test_update_keeps_id(scrape):
    """Updating a visit changes the stored row instead of replacing it."""
    (station,) = scrape(make_row(end='19:00'))
    original = station.id
    (station,) = scrape(make_row(end='15:00'))
    assert station.id == original


def test_changed_link_updates_coordinates(scrape):
    """A new map link moves the station."""
    scrape(make_row())
    link = '<a href="http://maps.google.com/maps?q=38.5,-77.5">Map</a>'
    (station,) = scrape(make_row(link=link))
    assert station.google_maps_url.endswith('q=38.5,-77.5')
    assert (station.latitude, station.longitude) == (38.5, -77.5)


def test_changed_county_and_city_are_updated(scrape, db_session, future_date):
    """Corrections to the county and city are picked up."""
    db_session.add(make_station(date=future_date, county='Wrong', city='Wrong'))
    db_session.commit()
    (station,) = scrape(make_row(future_date))
    assert (station.county, station.city) == ('Fairfax', 'Oakton')


def test_duplicates_already_stored_are_removed(scrape, db_session, future_date):
    """Duplicates saved by earlier versions are cleaned up."""
    db_session.add_all([make_station(date=future_date) for _ in range(3)])
    db_session.commit()
    assert len(scrape(make_row(future_date))) == 1


# A row the site marked closed, as on the live page on 2026-12-07 (date replaced).
STRUCK = 'style="text-decoration:line-through; color: red;"'
ROUTE = 'from Bradock Rd (VA 620) to VA 286 (Fairfax Co Pkwy) North'
NOTE = 'Closed For Maintenance'


def closed_row(date=None, strike=True, note=True):
    """The Brentwood row as the site shows it when closed."""
    date = (date or days_from_now(30)).strftime('%m/%d/%y')
    style = STRUCK if strike else 'style=""'
    cells = ''.join(f'<td {style}>{text}</td>'
                    for text in [date, '6:00', '19:00', 'Fairfax', 'Brentwood'])
    strong = f'<strong>{NOTE}</strong>' if note else ''
    return (f'<tr>{cells}<td><div {style}>{ROUTE}</div>{strong}</td>'
            f'<td><a class="btn btn-primary" href="http://maps.google.com/maps?q=38.831227,'
            f'-77.3686111" target="_blank">Map</a></td></tr>')


def open_row(date=None):
    """The same visit before it closed."""
    return make_row(date or days_from_now(30), description=ROUTE)


def test_closed_row_is_not_stored(scrape):
    """A row the site marks closed is left out."""
    assert scrape(closed_row()) == []


@pytest.mark.parametrize('days', [0, 30])
def test_stored_visit_is_deleted_when_closed(scrape, days, virginia_clock):
    """A visit stored while open is deleted once the site marks it closed, even today's."""
    date = days_from_now(days)
    assert [s.description for s in scrape(open_row(date))] == [ROUTE]
    assert scrape(closed_row(date)) == []


def test_copy_with_note_joined_on_is_deleted(scrape, db_session):
    """A copy saved by the old scraper, with the note stuck onto the route, is deleted."""
    db_session.add(make_station(description=ROUTE + NOTE))
    db_session.commit()
    assert scrape(closed_row(days_from_now(0))) == []


@pytest.mark.parametrize('strike, note', [(True, False), (False, True)])
def test_either_mark_means_closed(scrape, strike, note):
    """Struck-through cells alone, or the bold note alone, mark a row closed."""
    scrape(open_row())
    assert scrape(closed_row(strike=strike, note=note)) == []


def test_route_is_stored_without_note(scrape):
    """A bold note is never stored as part of the description."""
    [station] = scrape(closed_row(strike=False, note=False))
    assert station.description == ROUTE
    assert NOTE not in station.description


def test_other_visits_are_untouched(scrape):
    """Only the closed visit goes; others on the same day and time stay as they were."""
    date = days_from_now(30)
    other = make_row(date, description='VA 7 East to VA 28')
    before = [(s.id, s.description) for s in scrape(open_row(date), other)]
    after = [(s.id, s.description) for s in scrape(closed_row(date), other)]
    assert after == [before[1]]


def test_closed_row_does_not_stop_cancellations(scrape):
    """A closed row isn't an unreadable one, so missing future visits are still removed."""
    scrape(make_row(description='Cancelled'), make_row(description='Kept'))
    assert [s.description for s in scrape(make_row(description='Kept'), closed_row())] == [
        'Kept']


def test_reopened_visit_is_stored_again(scrape):
    """When the site drops the closed mark, the next sync stores the visit again."""
    scrape(open_row())
    scrape(closed_row())
    assert [s.description for s in scrape(open_row())] == [ROUTE]
