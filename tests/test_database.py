import datetime
import pytest
from database import Station, purge_expired_stations

def test_purge_expired_stations(db_session):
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
