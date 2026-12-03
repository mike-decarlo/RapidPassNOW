"""Tests for the Celery task and its registration.

The task function is called directly with a mock ``self``, so no broker is needed.
"""

import os
import subprocess
import sys

import pytest
from unittest.mock import patch, MagicMock
from database import Station, SystemMetadata
from tasks import run_scrape_task
from celery.exceptions import Retry

from tests.helpers import PROJECT_ROOT, make_page, make_row

@patch('tasks.SessionLocal')
@patch('tasks.scrape_locations')
def test_run_scrape_task_success(mock_scrape_locations, mock_session_local):
    """A successful task scrapes once and closes its session."""
    # Setup
    mock_db = MagicMock()
    mock_session_local.return_value = mock_db
    mock_task_instance = MagicMock()
    
    # Execute
    # Use .run.__func__ to call the underlying function with the mock as 'self'
    run_scrape_task.run.__func__(mock_task_instance)
    
    # Assert
    mock_scrape_locations.assert_called_once_with(mock_db)
    mock_db.close.assert_called_once()

@patch('tasks.SessionLocal')
@patch('tasks.scrape_locations')
def test_run_scrape_task_failure(mock_scrape_locations, mock_session_local):
    """A failed task rolls back, requests a retry and closes its session."""
    # Setup
    mock_db = MagicMock()
    mock_session_local.return_value = mock_db
    mock_task_instance = MagicMock()
    mock_task_instance.request.retries = 0
    mock_task_instance.default_retry_delay = 300
    
    # Mock retry to raise Retry exception, as Celery does
    mock_task_instance.retry.side_effect = Retry()
    
    # Make scrape_locations raise an exception
    mock_scrape_locations.side_effect = Exception("Scrape failed")
    
    # Execute and Assert
    with pytest.raises(Retry):
        run_scrape_task.run.__func__(mock_task_instance)
    
    # Verify rollback was called
    mock_db.rollback.assert_called_once()
    # Verify retry was called
    mock_task_instance.retry.assert_called_once()
    # Verify close was called in finally
    mock_db.close.assert_called_once()


def test_worker_registers_scheduled_tasks():
    """Every task on beat's schedule is registered with the worker."""
    # The worker only loads celery_app, so run in a clean interpreter where
    # nothing else has imported the tasks module.
    code = (
        "from celery_app import celery_app as app\n"
        "app.loader.import_default_modules()\n"
        "for entry in app.conf.beat_schedule.values():\n"
        "    assert entry['task'] in app.tasks, entry['task']\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=PROJECT_ROOT, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('retries, delay', [(0, 300), (1, 600), (2, 1200)])
@patch('tasks.SessionLocal')
@patch('tasks.scrape_locations')
def test_retry_delay_doubles(mock_scrape, mock_session_local, retries, delay):
    """Each retry waits twice as long as the one before."""
    error = RuntimeError('Scrape failed')
    mock_scrape.side_effect = error
    task = MagicMock()
    task.request.retries = retries
    task.default_retry_delay = run_scrape_task.default_retry_delay
    task.retry.side_effect = Retry()

    with pytest.raises(Retry):
        run_scrape_task.run.__func__(task)

    task.retry.assert_called_once_with(exc=error, countdown=delay)


@patch('tasks.scrape_locations', side_effect=RuntimeError('site down'))
def test_task_gives_up_after_three_retries(mock_scrape):
    """After one attempt and three retries, the task fails."""
    result = run_scrape_task.apply()
    assert mock_scrape.call_count == 4
    assert result.state == 'FAILURE'


@patch('tasks.scrape_locations', side_effect=[RuntimeError, RuntimeError, None])
def test_task_recovers_after_failures(mock_scrape):
    """A task that fails twice and then works stops retrying."""
    run_scrape_task.apply()
    assert mock_scrape.call_count == 3


@patch('scraper.requests.get', return_value=make_page(make_row()))
def test_task_saves_scraped_stations(mock_get, db_session):
    """The task, scraper and database work together."""
    assert run_scrape_task.apply().state == 'SUCCESS'
    assert db_session.query(Station).one().description == 'Test Station'


@patch('scraper.requests.get')
def test_failure_partway_saves_nothing(mock_get, db_session):
    """If a later row fails, rows added before it are rolled back."""
    mock_get.return_value = make_page(
        make_row(), make_row(link='<a href="bad">Map</a>')
    )

    def parse(url):
        """Fail on the second row only."""
        if url == 'bad':
            raise RuntimeError('unexpected')
        return 1.0, 2.0

    with patch('scraper.parse_google_maps_url', side_effect=parse) as mock_parse:
        run_scrape_task.apply()

    mock_parse.assert_called_with('bad')
    assert db_session.query(Station).count() == 0
    assert db_session.query(SystemMetadata).count() == 0


def test_worker_executes_queued_task():
    """A real worker receives and runs the task from an in-memory broker."""
    code = (
        "from threading import Event\n"
        "from unittest.mock import patch\n"
        "from celery.contrib.testing.worker import start_worker\n"
        "from celery_app import celery_app as app\n"
        "app.conf.result_backend = 'cache+memory://'\n"
        "import tasks\n"
        "ran = Event()\n"
        "with patch('tasks.scrape_locations', side_effect=lambda db: ran.set()), "
        "start_worker(app, pool='solo', perform_ping_check=False):\n"
        "    tasks.run_scrape_task.delay()\n"
        "    assert ran.wait(20)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=PROJECT_ROOT, capture_output=True, text=True,
        timeout=60, env=os.environ | {"REDIS_URL": "memory://"},
    )
    assert result.returncode == 0, result.stderr
