"""Tests for the maintenance queries in ``database.py``."""

import datetime
import os
import subprocess
import sys
import threading
from unittest.mock import patch

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import database
from database import (
    Station, SystemMetadata, get_db, get_engine, init_db, purge_expired_stations,
)
from tests.helpers import PROJECT_ROOT, days_from_now, make_station

def test_purge_expired_stations(db_session):
    """Purging removes yesterday's station and keeps today's."""
    # Station with past date
    db_session.add(Station(
        date=datetime.date.today() - datetime.timedelta(days=1),
        start_time="08:00",
        end_time="10:00",
        county="Fairfax",
        city="Fairfax",
        description="Past Station",
        google_maps_url="http://google.com",
        latitude=40.7128,
        longitude=-74.0060,
    ))
    # Station with today's date
    db_session.add(Station(
        date=datetime.date.today(),
        start_time="08:00",
        end_time="10:00",
        county="Fairfax",
        city="Fairfax",
        description="Today Station",
        google_maps_url="http://google.com",
        latitude=40.7128,
        longitude=-74.0060,
    ))
    db_session.commit()

    # Verify both exist
    assert db_session.query(Station).count() == 2

    # Purge
    purge_expired_stations(db_session)

    # Verify only today's station remains
    remaining = db_session.query(Station).all()
    assert len(remaining) == 1
    assert remaining[0].description == "Today Station"


def test_purge_keeps_future_stations(db_session):
    """Purging leaves upcoming stations alone."""
    db_session.add(make_station(date=days_from_now(1)))
    db_session.commit()
    purge_expired_stations(db_session)
    assert db_session.query(Station).count() == 1


def test_purge_empty_database(db_session):
    """Purging with nothing stored is harmless."""
    purge_expired_stations(db_session)
    assert db_session.query(Station).count() == 0


def test_get_engine_default_url():
    """Without a URL, the engine uses the app's database file."""
    assert str(get_engine().url) == database.SQLALCHEMY_DATABASE_URL


def test_get_engine_allows_use_across_threads(tmp_path):
    """A connection can be used from a thread that didn't create it."""
    engine = get_engine(f'sqlite:///{tmp_path / "custom.db"}')
    results = []
    with engine.connect() as connection:
        thread = threading.Thread(
            target=lambda: results.append(connection.execute(text('SELECT 1')).scalar())
        )
        thread.start()
        thread.join()
    engine.dispose()
    assert results == [1]


def test_init_db_creates_tables_and_keeps_data(tmp_path):
    """Tables are created, and running again doesn't lose rows."""
    engine = get_engine(f'sqlite:///{tmp_path / "new.db"}')
    init_db(engine)
    assert set(inspect(engine).get_table_names()) == {'stations', 'system_metadata'}

    with Session(engine) as session:
        session.add(make_station())
        session.commit()
    init_db(engine)
    with Session(engine) as session:
        assert session.query(Station).count() == 1
    engine.dispose()


def test_init_db_defaults_to_module_engine():
    """Without an engine, the module's engine is used."""
    with patch('database.Base.metadata.create_all') as create_all:
        init_db()
    create_all.assert_called_once_with(bind=database.engine)


@pytest.mark.parametrize('error', [None, RuntimeError('request failed')])
def test_get_db_always_closes_session(error):
    """The session is closed whether or not the request fails."""
    with patch('database.SessionLocal') as session_local:
        generator = get_db()
        session = next(generator)
        assert session is session_local.return_value
        session.close.assert_not_called()
        if error:
            with pytest.raises(RuntimeError):
                generator.throw(error)
        else:
            assert next(generator, None) is None
    session.close.assert_called_once_with()


def test_metadata_keys_are_unique(db_session):
    """The same metadata key can't be stored twice."""
    db_session.add_all([SystemMetadata(key='k', value=v) for v in '12'])
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_metadata_sets_updated_at(db_session):
    """New metadata gets a timestamp automatically."""
    db_session.add(SystemMetadata(key='k', value='1'))
    db_session.commit()
    assert db_session.query(SystemMetadata).one().updated_at is not None


def test_database_url_comes_from_environment():
    """``DATABASE_URL`` selects the database."""
    result = subprocess.run(
        [sys.executable, '-c', 'import database; print(database.engine.url)'],
        cwd=PROJECT_ROOT, capture_output=True, text=True, check=True,
        env=os.environ | {'DATABASE_URL': 'sqlite:///./other.db'},
    )
    assert result.stdout.strip() == 'sqlite:///./other.db'


@pytest.mark.parametrize('url, expected', [
    ('sqlite:///./other.db', {'check_same_thread': False}),
    ('postgresql://user:secret@host/name', {}),
])
def test_same_thread_option_is_only_for_sqlite(url, expected):
    """Other databases would reject SQLite's connection option."""
    with patch('database.create_engine') as create_engine:
        get_engine(url)
    assert create_engine.call_args.kwargs['connect_args'] == expected
    passed_url = create_engine.call_args.args[0]
    assert passed_url.render_as_string(hide_password=False) == url


def test_app_uses_configured_database(tmp_path):
    """Data is saved to the configured database and nowhere else."""
    (tmp_path / 'static').mkdir()
    code = (
        "from unittest.mock import patch; "
        "from fastapi.testclient import TestClient; import main; "
        "patch('main.run_scrape_task.delay').start(); "
        "TestClient(main.app).__enter__().__exit__(None, None, None)"
    )
    subprocess.run(
        [sys.executable, '-c', code], cwd=tmp_path, check=True, timeout=45,
        env=os.environ | {
            'PYTHONPATH': str(PROJECT_ROOT), 'DATABASE_URL': 'sqlite:///./chosen.db',
        },
    )
    assert {path.name for path in tmp_path.glob('*.db')} == {'chosen.db'}
