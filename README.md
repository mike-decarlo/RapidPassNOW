# RapidPassNOW

RapidPassNOW is a comprehensive web application designed to empower commuters by helping them find RapidPass Virginia stations, using a schedule refreshed daily. By combining automated data scraping, intelligent geospatial calculations, and a modern web interface, RapidPassNOW bridges the gap between static transit schedules and the dynamic reality of commuting.

## Mission & Goals

The primary goal of RapidPassNOW is to simplify the commuting experience through:

- **Data Accuracy**: Ensuring commuters always have the most up-to-date station information through automated, reliable scraping routines.
- **Instant Accessibility**: Providing a low-latency, high-performance interface that works seamlessly on both desktop and mobile devices.
- **Geospatial Intelligence**: Leveraging advanced calculations to turn raw coordinates into actionable distance information, helping users make informed decisions about their next stop.
- **Reliability & Automation**: Building a robust backend architecture that handles data synchronization and background tasks automatically, minimizing manual intervention.

## Features

- **Automated Scraping**: A dedicated background worker (Celery) pulls the station schedule once a day and on demand, including locations, times, and Google Maps links. Cancelled and changed visits are updated.
- **Soonest First**: Prefers stations open now, then later today, then the soonest date. Distance decides between equally soon stations, so a farther open station can be shown over a closer one that opens later.
- **Smart Distance Calculation**: Uses the Haversine formula to provide accurate straight-line distances between users and stations.
- **Geolocation Integration**: Automatically detects user location via the browser for a seamless, "hands-free" experience.
- **FastAPI Backend**: A high-performance, type-safe API providing rapid data delivery to the frontend.
- **Responsive Frontend**: A clean, mobile-friendly interface designed specifically for commuters on the go.

## Requirements

- Python 3.11 or newer (tested on 3.14)
- [Redis](https://redis.io/), for syncing. Without it the app still serves the data it has.

On Windows, use [Memurai](https://www.memurai.com/) or run Redis under WSL:

```bash
sudo apt update
sudo apt install redis-server
sudo service redis-server start
redis-cli ping   # should print PONG
```

Keep the WSL window open, because WSL can shut down when idle and stop Redis.

## Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/mike-decarlo/RapidPassNOW.git
   cd RapidPassNOW
   ```

2. **Create a virtual environment**:
   ```bash
   python -m venv venv
   # On Windows:
   .\venv\Scripts\activate
   # On macOS/Linux:
   source venv/bin/activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

1. **Start Redis**, so that it is listening on `localhost:6379`.

2. **Start everything else** from the project folder:
   ```bash
   python manager.py
   ```
   This runs the API, the Celery worker and the Celery scheduler (beat), and restarts
   them when source files change. Press Ctrl+C to stop. It is meant for development.

3. **Open** `http://localhost:9000`. The first start queues a sync automatically, as
   does any start when the last sync is over 24 hours old. After that the schedule syncs
   daily at 04:00 UTC.

The server only accepts connections from this computer unless `HOST` says otherwise.

### Syncing on request

Set `ADMIN_TOKEN` to a long random value before starting the app, then in PowerShell:

```powershell
Invoke-RestMethod -Method Post http://localhost:9000/sync -Headers @{"X-Admin-Token" = $env:ADMIN_TOKEN}
```

This returns once the sync is queued. Without `ADMIN_TOKEN`, only the automatic syncs run.

### On an iPhone

See [RapidPassNOW on an iPhone](docs/iphone-shortcut.md), which uses Apple Shortcuts and
Tailscale rather than a browser.

### Running the processes separately

```bash
python main.py
celery -A celery_app worker --loglevel=info -P solo
celery -A celery_app beat --loglevel=info
```

Run each in its own terminal. `-P solo` is needed on Windows.

### Without Redis

```bash
python scraper.py   # fetch the schedule directly
python main.py      # serve it
```

Syncing on request fails after a few seconds, and starting with old data takes a few
seconds longer.

## Configuration

Set these as environment variables. `.env` files are not loaded.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./rapidpass.db` | Database. Only SQLite has been tested; others need a driver installed. |
| `HOST` | `127.0.0.1` | Address the API listens on. Other values let other devices connect. |
| `ADMIN_TOKEN` | none | Secret required by `/sync`. Without it `/sync` is turned off. |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis used to queue tasks |

## API

Interactive documentation is at `http://localhost:9000/docs`.

| Endpoint | Purpose |
|---|---|
| `GET /nearest?lat=..&lon=..` | The soonest, then closest, station that hasn't closed. 404 if there are none, 422 for invalid coordinates. |
| `GET /shortcut?lat=..&lon=..` | The same station, as a message and coordinates for the iPhone Shortcut. |
| `POST /sync` | Queue a scrape. Needs the `X-Admin-Token` header, otherwise 403. 503 if it can't be queued. |

## Project structure

| File | Purpose |
|---|---|
| `main.py` | API and startup check |
| `scraper.py` | Reads the RapidPass site and updates the database |
| `tasks.py`, `celery_app.py` | Background task and its schedule |
| `database.py` | Tables and sessions |
| `utils.py` | Distance, time and ranking helpers |
| `shortcut.py` | The iPhone Shortcut's message |
| `config.py` | Settings |
| `manager.py` | Development process manager |
| `static/index.html` | Frontend |
| `tests/` | Test suite |

## Development

Run the tests from the project folder:

```bash
pytest
```

They need neither Redis nor the internet, and don't touch `rapidpass.db`. Tests of the
page's date formatting are skipped if Node.js isn't installed.

See the [Development Manifesto](DEVELOPMENT_MANIFESTO.md) for the project's standards.

## Credits

Coding assistance provided by `gemma4:26b`.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
