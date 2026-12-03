"""Celery application and task schedule.

Both background processes load this module:

- the worker (``celery -A celery_app worker``) executes queued tasks
- beat (``celery -A celery_app beat``) queues tasks on a schedule

``include=["tasks"]`` makes the worker import ``tasks.py``. Without it the worker
would reject the scrape task as unregistered.

Queueing fails within a few seconds if Redis is refusing connections or can't be
reached, so the API isn't left hanging. Task results are not stored: nothing reads
them, and subscribing to a result blocks while Redis is down.
"""

from celery import Celery
from celery.schedules import crontab
from config import settings

celery_app = Celery(
    "rapidpass_tasks",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_ignore_result=True,
    broker_transport_options={"socket_connect_timeout": 2},
    task_publish_retry_policy={
        "max_retries": 1,
        "interval_start": 0,
        "interval_step": 0.2,
        "interval_max": 0.2,
    },
)

# Schedule the scrape task to run daily at 4:00 AM UTC
celery_app.conf.beat_schedule = {
    "daily-scrape-at-4am": {
        "task": "tasks.run_scrape_task",
        "schedule": crontab(hour=4, minute=0),
    },
}
