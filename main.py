import datetime
import contextlib
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict

from database import get_db, init_db, Station, purge_expired_stations
from scraper import scrape_locations
from utils import haversine

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize DB
    init_db()
    yield
    # Shutdown: (any cleanup if needed)

app = FastAPI(title="RapidPassNOW API", lifespan=lifespan)

# Pydantic models for API

class StationResponse(BaseModel):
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
    station: StationResponse
    distance_km: float

@app.post("/sync")
def sync_data(db: Session = Depends(get_db)):
    try:
        scrape_locations(db)
        return {"message": "Sync successful"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/nearest", response_model=NearestResponse)
def get_nearest(lat: float, lon: float, db: Session = Depends(get_db)):
    today = datetime.date.today()
    
    # Get all stations that are valid (date >= today) and have coordinates
    stations = db.query(Station).filter(
        Station.date >= today,
        Station.latitude.isnot(None),
        Station.longitude.isnot(None)
    ).all()

    if not stations:
        raise HTTPException(status_code=404, detail="No valid stations found.")

    nearest_station = None
    min_distance = float('inf')

    for station in stations:
        dist = haversine(lat, lon, station.latitude, station.longitude)
        if dist < min_distance:
            min_distance = dist
            nearest_station = station

    if not nearest_station:
        raise HTTPException(status_code=404, detail="Could not find the nearest station.")

    return {
        "station": nearest_station,
        "distance_km": round(min_distance, 2)
    }

# Serve the static frontend files
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9000)

