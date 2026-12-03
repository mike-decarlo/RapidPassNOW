"""Shared pytest fixtures.

Every test gets its own in-memory database, so the suite never reads or changes
``rapidpass.db``.
"""

import datetime

import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, SessionLocal, engine, get_db
from main import app

@pytest.fixture(scope="function", autouse=True)
def db_session():
    """Provide a session on a fresh in-memory database.

    Applied to every test automatically. Application code that opens its own session
    through ``SessionLocal`` is redirected to the same database, and the original
    binding is restored afterwards.
    """
    # StaticPool keeps a single connection so every thread (including the
    # TestClient worker thread) sees the same in-memory database.
    test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    # Point both the module engine and SessionLocal at the test database so that
    # no test (including the app's startup code) can touch rapidpass.db.
    SessionLocal.configure(bind=test_engine)
    with patch("database.engine", test_engine):
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()
            SessionLocal.configure(bind=engine)
            Base.metadata.drop_all(bind=test_engine)
            test_engine.dispose()


@pytest.fixture(autouse=True)
def virginia_clock():
    """Fix the API's clock at 9:00 today, so results don't depend on the time of day.

    Yields the mock, so a test can set ``return_value`` to another time.
    """
    nine_am = datetime.datetime.combine(datetime.date.today(), datetime.time(9))
    with patch("main.virginia_now", return_value=nine_am) as clock:
        yield clock


@pytest.fixture(scope="function")
def client(db_session):
    """Provide a test client for the API, backed by the test database.

    Startup code runs, but its catch-up scrape is mocked so no task is queued.
    """
    def override_get_db():
        """Stand in for ``get_db``, yielding the test session."""
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    # Startup may trigger a catch-up scrape; never queue a real one from tests.
    with patch("main.run_scrape_task.delay"), TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
