import math
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from pydantic import BaseModel
import datetime

from database import get_db, init_db, Station, purge_expired_stations
from scraper import scrape_locations

app = FastAPI(title="RapidPassNOW API")

# Initialize DB on startup
@app.on_event("startup")
def startup_event():
    init_db()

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

    class Config:
        from_attributes = True

class NearestResponse(BaseModel):
    station: StationResponse
    distance_km: float

def haversine(lat1, lon1, lat2, lon2):
    """
    Calculate the great circle distance between two points 
    on the earth (specified in decimal degrees)
    """
    # Convert decimal degrees to radians 
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])

    # Haversine formula 
    dlon = lon2 - lon1 
    dlat = lat2 - lat1 
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a)) 
    r = 6371 # Radius of earth in kilometers. Use 3956 for miles
    return c * r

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

