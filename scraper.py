"""Scraper for the RapidPass Virginia locations page.

Downloads the public locations table, extracts coordinates from each row's Google
Maps link and saves new stations to the database. Normally called by the Celery
task in ``tasks.py``, but ``python scraper.py`` runs a scrape directly, without
Redis or Celery.
"""

import requests
from bs4 import BeautifulSoup
import re
import datetime
from dateutil import parser
from database import Station, get_db, purge_expired_stations, SystemMetadata
from sqlalchemy.orm import Session

URL = "https://rapidpassvirginia.com/VaPublic/Locations"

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

def scrape_locations(db: Session):
    """Scrape the locations page and save its stations.

    Steps:
        1. Download the page and find its first table.
        2. For each data row, parse the date and coordinates. Rows with too few
           columns, no map link or an unreadable date are skipped.
        3. Add the station unless one with the same date, start time and description
           exists. An existing row without coordinates has them filled in.
        4. Record the time as ``last_successful_scrape``, even if every row was
           skipped, and commit.
        5. Delete stations whose date has passed.

    Args:
        db: Session to use. The caller is responsible for rollback and closing.

    Raises:
        Exception: If the response status is not 200 or the page has no table.
        requests.RequestException: If the request itself fails.
    """
    response = requests.get(URL)
    if response.status_code != 200:
        raise Exception(f"Failed to fetch URL: {response.status_code}")

    soup = BeautifulSoup(response.text, 'html.parser')
    
    # Find the table. Usually it's the only table or has a specific class.
    # Based on the content, it seems to be in a table.
    table = soup.find('table')
    if not table:
        raise Exception("Could not find the locations table on the page.")

    rows = table.find_all('tr')
    
    # Skip header row
    for row in rows[1:]:
        cols = row.find_all('td')
        if len(cols) < 7:
            continue

        # Extracting based on the observed structure:
        # Date, Start Time, End Time, County, City, Description, Google Maps URL
        date_str = cols[0].text.strip()
        start_time_str = cols[1].text.strip()
        end_time_str = cols[2].text.strip()
        county = cols[3].text.strip()
        city = cols[4].text.strip()
        description = cols[5].text.strip()
        
        # The last column should be the Google Maps link
        map_link_tag = cols[6].find('a')
        if not map_link_tag or not map_link_tag.has_attr('href'):
            continue
            
        google_maps_url = map_link_tag['href']
        lat, lon = parse_google_maps_url(google_maps_url)

        # Parse the date
        try:
            # The date format in the content was 12/01/26
            # We need to make sure it's parsed correctly.
            # We'll use dateutil.parser which is good with various formats.
            parsed_date = parser.parse(date_str).date()
        except Exception as e:
            print(f"Error parsing date '{date_str}': {e}")
            continue

        # Check if station already exists for this date/time/description to avoid duplicates
        # A simple way is to check if an entry with the same date, start_time, and description exists.
        exists = db.query(Station).filter(
            Station.date == parsed_date,
            Station.start_time == start_time_str,
            Station.description == description
        ).first()

        if not exists:
            new_station = Station(
                date=parsed_date,
                start_time=start_time_str,
                end_time=end_time_str,
                county=county,
                city=city,
                description=description,
                google_maps_url=google_maps_url,
                latitude=lat,
                longitude=lon
            )
            db.add(new_station)
        elif exists.latitude is None or exists.longitude is None:
            # Backfill rows stored before their coordinates could be parsed
            exists.latitude, exists.longitude = lat, lon
    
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
