"""Scraper for the RapidPass Virginia locations page.

Downloads the public locations table, extracts coordinates from each row's Google
Maps link and updates the database to match. Normally called by the Celery
task in ``tasks.py``, but ``python scraper.py`` runs a scrape directly, without
Redis or Celery.
"""

import requests
from bs4 import BeautifulSoup, Tag
import re
import datetime
from dateutil import parser
from database import Station, get_db, purge_expired_stations, SystemMetadata
from sqlalchemy.orm import Session
from utils import virginia_now

URL = "https://rapidpassvirginia.com/VaPublic/Locations"
REQUEST_TIMEOUT = 30  # seconds

class ScrapeError(Exception):
    """The locations page could not be fetched or understood."""

_COORDINATES_RE = re.compile(
    r'(?:@|[?&](?:q|query)=|place/)'
    r'(-?\d+(?:\.\d+)?)(?:,|%2C)\s*(-?\d+(?:\.\d+)?)',
    re.IGNORECASE,
)

def parse_google_maps_url(url: str) -> tuple[float | None, float | None]:
    """Extract latitude and longitude from a Google Maps URL.

    Supports patterns like:

    - ``?q=38.8633,-77.4631`` (what the RapidPass site uses)
    - ``@38.8633,-77.4631``
    - ``query=38.8633,-77.4631``
    - ``place/38.8633,-77.4631``

    Args:
        url: The Google Maps URL.

    Returns:
        A ``(latitude, longitude)`` tuple, or ``(None, None)`` if the URL has no
        valid coordinates.
    """
    match = _COORDINATES_RE.search(url)
    if not match:
        return None, None

    lat, lon = float(match.group(1)), float(match.group(2))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None, None
    return lat, lon

def parse_row(row: Tag) -> dict | None:
    """Read one data row of the locations table.

    Columns: date, start time, end time, county, city, description, map link.

    Args:
        row: The table row.

    Returns:
        ``Station`` field values, or None if the row has too few columns, no map
        link or an unreadable date. Coordinates are None if they can't be parsed.
    """
    cols = row.find_all('td')
    if len(cols) < 7:
        return None

    link = cols[6].find('a')
    if not link or not link.has_attr('href'):
        return None

    values = [col.text.strip() for col in cols[:6]]
    try:
        # Dates look like 12/01/26
        date = parser.parse(values[0]).date()
    except (ValueError, OverflowError) as e:
        print(f"Error parsing date '{values[0]}': {e}")
        return None

    latitude, longitude = parse_google_maps_url(link['href'])
    return {
        'date': date,
        'start_time': values[1],
        'end_time': values[2],
        'county': values[3],
        'city': values[4],
        'description': values[5],
        'google_maps_url': link['href'],
        'latitude': latitude,
        'longitude': longitude,
    }

def update_station(station: Station, fields: dict) -> None:
    """Copy scraped values onto a stored station.

    Coordinates are only replaced if the map link changed or they were missing.

    Args:
        station: The stored station.
        fields: Values from ``parse_row``.
    """
    replace_coordinates = (
        station.google_maps_url != fields['google_maps_url']
        or station.latitude is None
        or station.longitude is None
    )
    for name, value in fields.items():
        if name in ('latitude', 'longitude') and not replace_coordinates:
            continue
        setattr(station, name, value)

def save_stations(db: Session, scraped: list[dict], complete: bool) -> None:
    """Make the stored stations match the scraped ones, without committing.

    A visit is identified by its date, start time and description. Known visits are
    updated, new ones added and repeats stored once.

    A stored visit missing from the page is treated as cancelled and deleted, but
    only if ``complete`` is true and its date is after today. Today's visits are kept
    in case the site stops listing them once they begin.

    Args:
        db: Session to use.
        scraped: Values from ``parse_row``, one per row.
        complete: Whether every row on the page could be read. If not, a missing
            visit may just be unreadable.
    """
    stored = {}
    for station in db.query(Station).order_by(Station.id):
        key = (station.date, station.start_time, station.description)
        if key in stored:
            db.delete(station)
        else:
            stored[key] = station

    seen = set()
    for fields in scraped:
        key = (fields['date'], fields['start_time'], fields['description'])
        seen.add(key)
        if key in stored:
            update_station(stored[key], fields)
        else:
            stored[key] = Station(**fields)
            db.add(stored[key])

    if complete:
        today = virginia_now().date()
        for key, station in stored.items():
            if key not in seen and station.date > today:
                print(f"Removing cancelled visit: {station.date} {station.description}")
                db.delete(station)

def scrape_locations(db: Session):
    """Scrape the locations page and make the database match it.

    Steps:
        1. Download the page and find its first table.
        2. Read every data row, skipping unusable ones.
        3. Add, update and remove stations; see ``save_stations``.
        4. Record the time as ``last_successful_scrape`` and commit.
        5. Delete stations whose date has passed.

    Nothing is changed if the page can't be used, so the last good data stays.

    Args:
        db: Session to use. The caller is responsible for rollback and closing.

    Raises:
        ScrapeError: If the response status is not 200, the page has no table, or
            the table has no usable rows.
        requests.RequestException: If the request fails or times out.
    """
    response = requests.get(URL, timeout=REQUEST_TIMEOUT)
    if response.status_code != 200:
        raise ScrapeError(f"Failed to fetch URL: {response.status_code}")

    soup = BeautifulSoup(response.text, 'html.parser')
    table = soup.find('table')
    if not table:
        raise ScrapeError("Could not find the locations table on the page.")

    # Skip header row
    rows = [parse_row(row) for row in table.find_all('tr')[1:]]
    scraped = [fields for fields in rows if fields is not None]
    if not scraped:
        raise ScrapeError("The locations table has no usable rows.")

    skipped = len(rows) - len(scraped)
    if skipped:
        print(f"Skipped {skipped} unusable rows; not removing cancelled visits.")
    save_stations(db, scraped, complete=not skipped)

    # Update metadata
    last_scrape_time = datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    metadata = db.query(SystemMetadata).filter(SystemMetadata.key == 'last_successful_scrape').first()
    if metadata:
        metadata.value = last_scrape_time
        metadata.updated_at = datetime.datetime.utcnow()
    else:
        new_metadata = SystemMetadata(key='last_successful_scrape', value=last_scrape_time)
        db.add(new_metadata)

    db.commit()
    # After scraping, purge expired stations
    purge_expired_stations(db)
    print("Scraping and cleanup completed successfully.")

if __name__ == "__main__":
    from database import init_db, SessionLocal
    init_db()
    db = SessionLocal()
    try:
        scrape_locations(db)
    except Exception as e:
        print(f"An error occurred: {e}")
    finally:
        db.close()
