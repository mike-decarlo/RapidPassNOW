"""FastAPI application: the HTTP API and the static frontend.

Endpoints:
    - ``POST /sync`` queues a background scrape, given the admin token
    - ``GET /nearest`` finds the station closest to a pair of coordinates
    - ``GET /shortcut`` does the same for the iPhone Shortcut
    - ``/`` serves the frontend from ``static/``

Scraping happens in the Celery worker, so syncing needs Redis and a worker
running. Run ``python main.py`` for the API alone on port 9000, or
``python manager.py`` to start the API, worker and beat together.
"""

import datetime
import contextlib
import hmac
from typing import Annotated, Optional
from fastapi import FastAPI, Depends, Header, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict

from config import settings
from database import get_db, init_db, Station, SessionLocal, SystemMetadata
from scraper import scrape_locations
from shortcut import build_choice_label, build_choices_title, build_message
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

class ShortcutResponse(BaseModel):
    """What the iPhone Shortcut shows and does.

    ``coordinates`` is "latitude,longitude", and is left out if no station was found.
    """

    found: bool
    message: str
    coordinates: Optional[str] = None

class ChoicesResponse(BaseModel):
    """Today's stations for the iPhone Shortcut's list, nearest first.

    ``choices`` are the rows, in order. ``coordinates`` maps each row to
    "latitude,longitude", so the Shortcut can look up the row that was tapped. With no
    station left today, ``found`` is false, ``message`` says so and both are empty.
    """

    found: bool
    title: Optional[str] = None
    message: Optional[str] = None
    choices: list[str]
    coordinates: dict[str, str]

def require_admin(x_admin_token: Annotated[str, Header()] = "") -> None:
    """Refuse a request, with 403, unless it carries the admin token.

    Everything is refused while no token is configured. The comparison takes the same
    time however much of the token is right.

    Args:
        x_admin_token: The ``X-Admin-Token`` header.
    """
    expected = settings.ADMIN_TOKEN
    if not expected:
        raise HTTPException(status_code=403, detail="Syncing on request is turned off.")
    if not hmac.compare_digest(x_admin_token.encode(), expected.encode()):
        raise HTTPException(status_code=403, detail="Wrong or missing admin token.")

@app.post("/sync", dependencies=[Depends(require_admin)])
def sync_data():
    """Queue a background scrape. Needs the admin token in ``X-Admin-Token``.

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

def find_station(
    db: Session, lat: float, lon: float, now: datetime.datetime
) -> tuple[Station, float] | None:
    """Find the soonest station, choosing the closest if several are equally soon.

    Considers stations dated today or later, in Virginia time, that have coordinates
    and haven't already closed. Stations open now come first, then those opening later
    today, then future dates, soonest first. A farther station can therefore be
    returned over a closer one that isn't open yet.

    Args:
        db: Database session.
        lat: Latitude to search from, in decimal degrees.
        lon: Longitude to search from, in decimal degrees.
        now: The current time in Virginia.

    Returns:
        The station and its distance in kilometers, or None if there are none.
    """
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
        return None

    def rank(station: Station) -> tuple:
        """Sort key: soonest first, then closest."""
        return (
            visit_priority(station.date, station.start_time, station.end_time, now),
            haversine(lat, lon, station.latitude, station.longitude),
        )

    station = min(stations, key=rank)
    return station, haversine(lat, lon, station.latitude, station.longitude)

def find_choices(
    db: Session, lat: float, lon: float, now: datetime.datetime
) -> list[tuple[Station, float]]:
    """Find today's stations that haven't closed, nearest first.

    Only stations dated today in Virginia time with coordinates are considered, open
    now or opening later today. They are sorted by straight-line distance alone, so a
    station that opens later can come before one that is open.

    Args:
        db: Database session.
        lat: Latitude to search from, in decimal degrees.
        lon: Longitude to search from, in decimal degrees.
        now: The current time in Virginia.

    Returns:
        Each station with its distance in kilometers; empty if there are none.
    """
    stations = db.query(Station).filter(
        Station.date == now.date(),
        Station.latitude.isnot(None),
        Station.longitude.isnot(None)
    ).all()
    found = [
        (station, haversine(lat, lon, station.latitude, station.longitude))
        for station in stations
        if not has_closed(station.date, station.start_time, station.end_time, now)
    ]
    return sorted(found, key=lambda pair: pair[1])

@app.get("/nearest", response_model=NearestResponse)
def get_nearest(lat: Latitude, lon: Longitude, db: Session = Depends(get_db)):
    """Find the soonest, then closest, station that hasn't closed.

    See ``find_station`` for how it is chosen. Responds with 404 if there are none, and
    422 if the coordinates are missing or impossible.
    """
    found = find_station(db, lat, lon, virginia_now())
    if found is None:
        raise HTTPException(status_code=404, detail="No valid stations found.")

    station, distance = found
    return {"station": station, "distance_km": round(distance, 2)}

@app.get("/shortcut", response_model=ShortcutResponse, response_model_exclude_none=True)
def get_shortcut(lat: Latitude, lon: Longitude, db: Session = Depends(get_db)):
    """Answer the iPhone Shortcut: the same station as ``/nearest``, ready to display.

    Finding nothing isn't an error here, so the Shortcut always has a message to show.
    Responds with 422 if the coordinates are missing or impossible.
    """
    now = virginia_now()
    found = find_station(db, lat, lon, now)
    if found is None:
        return {"found": False, "message": "No upcoming RapidPass stations were found."}

    station, distance = found
    return {
        "found": True,
        "message": build_message(station, distance, now),
        "coordinates": f"{station.latitude},{station.longitude}",
    }

@app.get(
    "/shortcut/choices", response_model=ChoicesResponse, response_model_exclude_none=True
)
def get_shortcut_choices(lat: Latitude, lon: Longitude, db: Session = Depends(get_db)):
    """Answer the iPhone Shortcut's list: today's stations, nearest first.

    See ``find_choices`` for which stations. Each row's label is unique: a repeated one
    gets a number added. Finding nothing isn't an error, so the Shortcut always has
    something to show. Responds with 422 if the coordinates are missing or impossible.
    """
    now = virginia_now()
    found = find_choices(db, lat, lon, now)
    if not found:
        return {
            "found": False, "message": "No more RapidPass stations today.",
            "choices": [], "coordinates": {},
        }

    coordinates: dict[str, str] = {}
    for station, distance in found:
        label = build_choice_label(station, distance, now)
        first, route = label.split("\n", 1)
        repeat = 2
        while label in coordinates:
            label = f"{first} ({repeat})\n{route}"
            repeat += 1
        coordinates[label] = f"{station.latitude},{station.longitude}"
    return {
        "found": True,
        "title": build_choices_title(now.date()),
        "choices": list(coordinates),
        "coordinates": coordinates,
    }

# Serve the static frontend files
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.HOST, port=9000)

