# RapidPassNOW

RapidPassNOW is a web application designed to help commuters find the nearest RapidPass Virginia station instantly. It scrapes station locations, stores them in a local database, and uses the user's geolocation to calculate the nearest upcoming station using the Haversine formula.

## Features

- **Automated Scraping**: Pulls real-time station data, including locations, times, and Google Maps links.
- **Smart Distance Calculation**: Uses the Haversine formula to provide accurate real-world distances.
- **Geolocation Integration**: Automatically detects user location via the browser for a seamless experience.
- **FastAPI Backend**: A high-performance API providing data to the frontend.
- **Responsive Frontend**: A clean, mobile-friendly interface for commuters on the go.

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
