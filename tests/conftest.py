import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, Station, get_db
from main import app

@pytest.fixture(scope="function")
def db_session():
    # StaticPool keeps a single connection so every thread (including the
    # TestClient worker thread) sees the same in-memory database.
    test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    # Patch the module engine so the app's startup init_db() doesn't touch rapidpass.db.
    with patch("database.engine", test_engine):
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()
            Base.metadata.drop_all(bind=test_engine)
            test_engine.dispose()


@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
