# RapidPassNOW

RapidPassNOW is a comprehensive web application designed to empower commuters by providing instant, real-time information about RapidPass Virginia stations. By combining automated data scraping, intelligent geospatial calculations, and a modern web interface, RapidPassNOW bridges the gap between static transit schedules and the dynamic reality of commuting.

## Mission & Goals

The primary goal of RapidPassNOW is to simplify the commuting experience through:

- **Data Accuracy**: Ensuring commuters always have the most up-to-date station information through automated, reliable scraping routines.
- **Instant Accessibility**: Providing a low-latency, high-performance interface that works seamlessly on both desktop and mobile devices.
- **Geospatial Intelligence**: Leveraging advanced calculations to turn raw coordinates into actionable distance information, helping users make informed decisions about their next stop.
- **Reliability & Automation**: Building a robust backend architecture that handles data synchronization and background tasks automatically, minimizing manual intervention.

## Features

- **Automated Scraping**: A dedicated background worker (Celery) pulls real-time station data, including locations, times, and Google Maps links.
- **Smart Distance Calculation**: Uses the Haversine formula to provide accurate real-world distances between users and stations.
- **Geolocation Integration**: Automatically detects user location via the browser for a seamless, "hands-free" experience.
- **FastAPI Backend**: A high-performance, type-safe API providing rapid data delivery to the frontend.
- **Responsive Frontend**: A clean, mobile-friendly interface designed specifically for commuters on the go.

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

1. **Start the server**:
   ```bash
   python main.py
   ```

2. **Access the app**:
   Open your browser and navigate to `http://localhost:9000`.

3. **Initial Data Sync**:
   Click the **Sync Data (Admin)** button on the web interface to populate the database with current station information.

## Credits

Coding assistance provided by `gemma4:26b`.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
