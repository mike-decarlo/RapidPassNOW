"""Tests for the startup check in ``main.lifespan`` and running ``main.py``."""

import datetime
import runpy
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from database import SystemMetadata
from main import app
from scraper import scrape_locations
from tests.helpers import PROJECT_ROOT, make_page, make_row


@pytest.fixture
def start_app(db_session):
    """Return a function that starts the app and returns the mocked ``delay``."""
    def start(*stored_value):
        """Start the app, first storing a last-scrape value if one is given."""
        for value in stored_value:
            db_session.add(SystemMetadata(key='last_successful_scrape', value=value))
            db_session.commit()
        with patch('main.run_scrape_task.delay') as delay, TestClient(app):
            pass
        return delay
    return start


def hours_ago(hours):
    """Return the aware UTC time the given number of hours ago."""
    return datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=hours)


def test_queues_scrape_when_never_scraped(start_app):
    """A new database triggers a catch-up scrape."""
    start_app().assert_called_once_with()


@pytest.mark.parametrize('value', [None, '', 'not a date'])
def test_queues_scrape_when_record_is_unusable(start_app, value):
    """An empty or unreadable record triggers a catch-up scrape."""
    start_app(value).assert_called_once_with()


@pytest.mark.parametrize('hours, queued', [(1, False), (23, False), (25, True)])
def test_24_hour_threshold_with_naive_utc(start_app, hours, queued):
    """Timestamps in the scraper's format are read as UTC."""
    delay = start_app(hours_ago(hours).strftime('%Y-%m-%d %H:%M:%S'))
    assert delay.called is queued


@pytest.mark.parametrize('hours, queued', [(23, False), (25, True)])
def test_24_hour_threshold_respects_timezone(start_app, hours, queued):
    """Timestamps with an offset are compared as the same instant."""
    offset = datetime.timezone(datetime.timedelta(hours=-5))
    delay = start_app(hours_ago(hours).astimezone(offset).isoformat())
    assert delay.called is queued


@patch('scraper.requests.get', return_value=make_page(make_row()))
def test_no_catch_up_right_after_a_scrape(mock_get, start_app, db_session):
    """Startup can read the timestamp that the scraper really writes."""
    scrape_locations(db_session)
    start_app().assert_not_called()


def test_api_starts_when_redis_is_down(db_session):
    """The app still serves requests if the catch-up scrape can't be queued."""
    with patch('main.run_scrape_task.delay', side_effect=ConnectionError('down')) as delay:
        with TestClient(app) as client:
            delay.assert_called_once_with()
            assert client.get('/').status_code == 200


def test_startup_initializes_database(db_session):
    """Startup creates missing tables."""
    with patch('main.init_db') as init_db, patch('main.run_scrape_task.delay'):
        with TestClient(app):
            init_db.assert_called_once_with()


def test_running_main_starts_server_on_port_9000():
    """``python main.py`` serves the app on port 9000, to this computer only."""
    with patch('uvicorn.run') as run:
        runpy.run_path(str(PROJECT_ROOT / 'main.py'), run_name='__main__')
    assert run.call_args.kwargs == {'host': '127.0.0.1', 'port': 9000}
