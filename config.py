"""Application settings, read from environment variables.

Every setting has a local-development default, so the app runs without any
configuration. Environment variables are read once, when this module is imported.
"""

import os

class Settings:
    """Configuration values used across the application.

    Attributes:
        DATABASE_URL: Database connection string. Not used yet: ``database.py``
            currently hardcodes its own URL.
        REDIS_URL: Redis connection string.
        CELERY_BROKER_URL: Where Celery queues tasks (Redis).
        CELERY_RESULT_BACKEND: Where Celery would store task results (Redis).
            Currently unused, because ``celery_app.py`` turns results off.
    """

    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./rapidpass.db")
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    CELERY_BROKER_URL = REDIS_URL
    CELERY_RESULT_BACKEND = REDIS_URL

settings = Settings()
