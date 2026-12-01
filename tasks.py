"""Celery background tasks.

Tasks run in the worker process. The scrape task is queued by beat's daily
schedule, the ``/sync`` endpoint, and API startup when data is stale.
"""

import datetime
from celery_app import celery_app
from database import SessionLocal, SystemMetadata
from scraper import scrape_locations
from sqlalchemy.orm import Session

@celery_app.task(bind=True, max_retries=3, default_retry_delay=300)
def run_scrape_task(self):
    """Run the scraper, retrying if it fails.

    On failure the database session is rolled back and the task is retried up to three
    times, with the wait doubling each time (5, 10, then 20 minutes).

    Args:
        self: The task instance, supplied by Celery because of ``bind=True``.

    Raises:
        celery.exceptions.Retry: When a retry has been scheduled. Once retries run
            out, the original exception is raised instead.
    """
    db = SessionLocal()
    try:
        print(f"Starting scrape task at {datetime.datetime.now(datetime.UTC)}")
        
        # Run the actual scraping logic
        scrape_locations(db)
        
        print(f"Scrape task completed successfully at {datetime.datetime.now(datetime.UTC)}")
        
    except Exception as exc:
        print(f"Scrape task failed: {exc}. Retrying...")
        db.rollback()
        # Exponential backoff: retry in (2^retry_number * default_retry_delay)
        retry_delay = self.default_retry_delay * (2 ** self.request.retries)
        raise self.retry(exc=exc, countdown=retry_delay)
    finally:
        db.close()
