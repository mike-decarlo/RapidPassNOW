import datetime
from unittest.mock import patch

import pytest
from database import Station

def test_get_nearest_no_stations(client):
    response = client.get("/nearest?lat=40.7128&lon=-74.0060")
    assert response.status_code == 404
    assert response.json() == {"detail": "No valid stations found."}


def test_get_nearest_with_stations(client, db_session):
    db_session.add(Station(
        date=datetime.date.today(),
        start_time="08:00",
        end_time="10:00",
        county="Fairfax",
        city="Fairfax",
        description="Test Station",
        google_maps_url="http://google.com",
        latitude=40.7128,
        longitude=-74.0060,
    ))
    db_session.commit()

    response = client.get("/nearest?lat=40.7128&lon=-74.0060")
    assert response.status_code == 200
    data = response.json()
    assert data["station"]["city"] == "Fairfax"
    assert data["distance_km"] == 0.0


def test_get_nearest_skips_invalid_stations(client, db_session):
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
    # Station with null lat
    db_session.add(Station(
        date=datetime.date.today(),
        start_time="08:00",
        end_time="10:00",
        county="Fairfax",
        city="Fairfax",
        description="Null Lat Station",
        google_maps_url="http://google.com",
        latitude=None,
        longitude=-74.0060,
    ))
    # Valid station
    db_session.add(Station(
        date=datetime.date.today(),
        start_time="08:00",
        end_time="10:00",
        county="Fairfax",
        city="Fairfax",
        description="Valid Station",
        google_maps_url="http://google.com",
        latitude=40.7128,
        longitude=-74.0060,
    ))
    db_session.commit()

    response = client.get("/nearest?lat=40.7128&lon=-74.0060")
    assert response.status_code == 200
    data = response.json()
    assert data["station"]["description"] == "Valid Station"


def test_get_nearest_picks_closest(client, db_session):
    # Station 1 (further)
    db_session.add(Station(
        date=datetime.date.today(),
        start_time="08:00",
        end_time="10:00",
        county="Fairfax",
        city="Fairfax",
        description="Far Station",
        google_maps_url="http://google.com",
        latitude=41.0,
        longitude=-74.0,
    ))
    # Station 2 (closer)
    db_session.add(Station(
        date=datetime.date.today(),
        start_time="08:00",
        end_time="10:00",
        county="Fairfax",
        city="Fairfax",
        description="Close Station",
        google_maps_url="http://google.com",
        latitude=40.7128,
        longitude=-74.0060,
    ))
    db_session.commit()

    response = client.get("/nearest?lat=40.7128&lon=-74.0060")
    assert response.status_code == 200
    data = response.json()
    assert data["station"]["description"] == "Close Station"


@patch("main.scrape_locations")
def test_sync_data(mock_scrape, client):
    mock_scrape.return_value = None
    response = client.post("/sync")
    assert response.status_code == 200
    assert response.json() == {"message": "Sync successful"}
    mock_scrape.assert_called_once()


@patch("main.scrape_locations")
def test_sync_data_error(mock_scrape, client):
    mock_scrape.side_effect = Exception("Scrape failed")
    response = client.post("/sync")
    assert response.status_code == 500
    assert response.json()["detail"] == "Scrape failed"
