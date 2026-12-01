"""Tests for the Celery configuration in ``celery_app.py``."""

from celery.schedules import crontab

from celery_app import celery_app
from config import settings
from tasks import run_scrape_task


def test_broker_and_backend_come_from_settings():
    """Celery connects to the configured broker and result backend."""
    assert celery_app.conf.broker_url == settings.CELERY_BROKER_URL
    assert celery_app.conf.result_backend == settings.CELERY_RESULT_BACKEND


def test_scrape_is_scheduled_daily_at_4am_utc():
    """Beat queues exactly one task: the scrape, daily at 04:00 UTC."""
    (entry,) = celery_app.conf.beat_schedule.values()
    assert entry['task'] == 'tasks.run_scrape_task'
    assert entry['schedule'] == crontab(hour=4, minute=0)
    assert celery_app.conf.timezone == 'UTC'
    assert celery_app.conf.enable_utc is True


def test_only_json_is_accepted():
    """Messages and results are JSON, so unsafe pickle data is refused."""
    assert celery_app.conf.task_serializer == 'json'
    assert celery_app.conf.result_serializer == 'json'
    assert celery_app.conf.accept_content == ['json']


def test_results_are_not_stored():
    """Results stay off: waiting on them hangs the API while Redis is down."""
    assert celery_app.conf.task_ignore_result is True
    assert run_scrape_task.ignore_result is True


def test_unreachable_redis_times_out():
    """Connecting gives up quickly when Redis doesn't answer at all."""
    assert celery_app.conf.broker_transport_options['socket_connect_timeout'] <= 5
    assert celery_app.conf.task_publish_retry_policy['max_retries'] <= 1
