"""Application settings, read from environment variables.

Every setting has a local-development default, so the app runs without any
configuration. Environment variables are read once, when this module is imported.
"""

import os

class Settings:
    """Configuration values used across the application.

    Attributes:
        HOST: Address the API listens on. The default accepts connections from this
            computer only, including those passed on by Tailscale Serve.
        ADMIN_TOKEN: Secret that ``POST /sync`` requires. Empty turns ``/sync`` off.
        DATABASE_URL: Database connection string, used by ``database.py``.
        REDIS_URL: Redis connection string.
        CELERY_BROKER_URL: Where Celery queues tasks (Redis).
        CELERY_RESULT_BACKEND: Where Celery would store task results (Redis).
            Currently unused, because ``celery_app.py`` turns results off.
    """

    HOST = os.getenv("HOST", "127.0.0.1")
    ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "").strip()
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./rapidpass.db")
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    CELERY_BROKER_URL = REDIS_URL
    CELERY_RESULT_BACKEND = REDIS_URL

settings = Settings()
