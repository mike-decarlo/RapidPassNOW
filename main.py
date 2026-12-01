"""FastAPI application: the HTTP API and the static frontend.

Endpoints:
    - ``POST /sync`` queues a background scrape
    - ``GET /nearest`` finds the station closest to a pair of coordinates
    - ``/`` serves the frontend from ``static/``

Scraping happens in the Celery worker, so syncing needs Redis and a worker
running. Run ``python main.py`` for the API alone on port 9000, or
``python manager.py`` to start the API, worker and beat together.
"""

import datetime
import contextlib
from typing import Annotated, Optional
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict

from database import get_db, init_db, Station, SessionLocal, SystemMetadata
from scraper import scrape_locations
from utils import has_closed, haversine, virginia_now, visit_priority
from tasks import run_scrape_task

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    """Prepare the app at startup.

    Creates missing tables, then queues a catch-up scrape if the last successful one
    is missing, unreadable or more than 24 hours old. Errors in that check, such as
    Redis being down, are printed rather than raised, so the API can still serve the
    data it has. If Redis is down, startup is delayed by about four seconds. Nothing
    happens at shutdown.

    Args:
        app: The FastAPI application.
    """
    # Startup: Initialize DB
    init_db()
    
    # Startup: Check if a catch-up scrape is needed (Resiliency Guard)
    db = SessionLocal()
    try:
        last_scrape_key = "last_successful_scrape"
        metadata = db.query(SystemMetadata).filter(SystemMetadata.key == last_scrape_key).first()
        
        needs_scrape = False
        if not metadata or not metadata.value:
            needs_scrape = True
        else:
            try:
                last_scrape_time = datetime.datetime.fromisoformat(metadata.value)
                # Ensure last_scrape_time is timezone-aware for comparison
                if last_scrape_time.tzinfo is None:
                    last_scrape_time = last_scrape_time.replace(tzinfo=datetime.timezone.utc)
                
                now = datetime.datetime.now(datetime.timezone.utc)
                if (now - last_scrape_time).total_seconds() > 86400:  # 24 hours
                    needs_scrape = True
            except ValueError:
                needs_scrape = True

        if needs_scrape:
            print("Stale data detected or no record found. Triggering catch-up scrape...")
            run_scrape_task.delay()
            
    except Exception as e:
        print(f"Error during lifespan startup check: {e}")
    finally:
        db.close()
        
    yield
    # Shutdown: (any cleanup if needed)

app = FastAPI(title="RapidPassNOW API", lifespan=lifespan)

# Validated query parameters; infinity and NaN are rejected too
Latitude = Annotated[float, Query(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False)]

# Pydantic models for API

class StationResponse(BaseModel):
    """A station as returned by the API.

    Built directly from a ``database.Station`` via ``from_attributes``.
    """

    id: int
    date: datetime.date
    start_time: str
    end_time: str
    county: str
    city: str
    description: str
    google_maps_url: str
    latitude: Optional[float]
    longitude: Optional[float]

    model_config = ConfigDict(from_attributes=True)

class NearestResponse(BaseModel):
    """The nearest station and its distance in kilometers."""

    station: StationResponse
    distance_km: float

@app.post("/sync")
def sync_data():
    """Queue a background scrape.

    Returns as soon as the task is queued, before the scrape has run. Responds with
    503 if it can't be queued. If Redis is down, that takes about four seconds. The
    cause is printed for the operator rather than sent to the visitor.
    """
    try:
        # Trigger the Celery task instead of running it synchronously
        run_scrape_task.delay()
        return {"message": "Sync task queued"}
    except Exception as e:
        print(f"Could not queue sync: {e}")
        raise HTTPException(
            status_code=503, detail="syncing is unavailable right now. Please try again later."
        )

@app.get("/nearest", response_model=NearestResponse)
def get_nearest(lat: Latitude, lon: Longitude, db: Session = Depends(get_db)):
    """Find the soonest station, choosing the closest if several are equally soon.

    Considers stations dated today or later, in Virginia time, that have coordinates
    and haven't already closed. Stations open now come first, then those opening later
    today, then future dates, soonest first. A farther station can therefore be
    returned over a closer one that isn't open yet. Responds with 404 if there are none,
    and 422 if the coordinates are missing or impossible.
    """
    now = virginia_now()
    
    # Get all stations that are valid (date >= today in Virginia) and have coordinates
    stations = db.query(Station).filter(
        Station.date >= now.date(),
        Station.latitude.isnot(None),
        Station.longitude.isnot(None)
    ).all()
    stations = [
        station for station in stations
        if not has_closed(station.date, station.start_time, station.end_time, now)
    ]

    if not stations:
        raise HTTPException(status_code=404, detail="No valid stations found.")

    def rank(station):
        """Sort key: soonest first, then closest."""
        return (
            visit_priority(station.date, station.start_time, station.end_time, now),
            haversine(lat, lon, station.latitude, station.longitude),
        )

    nearest_station = min(stations, key=rank)
    distance = haversine(lat, lon, nearest_station.latitude, nearest_station.longitude)

    return {
        "station": nearest_station,
        "distance_km": round(distance, 2)
    }

# Serve the static frontend files
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9000)

