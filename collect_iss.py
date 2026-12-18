import requests
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ISS_DATABASE = Path(__file__).resolve().parent / "iss_history.db"
MAX_ISS_RECORDS = 151

def collect_iss():
    # Check ISS collection limit
    connection = sqlite3.connect(ISS_DATABASE)

    total_records = connection.execute("""
        SELECT COUNT(*)
        FROM iss_records
    """).fetchone()[0]

    connection.close()

    if total_records >= MAX_ISS_RECORDS:
        print(f"ISS collection limit reached: {total_records}/{MAX_ISS_RECORDS}")
        return
    # Retrieve ISS coordinates
    response = requests.get(
        "https://api.wheretheiss.at/v1/satellites/25544",
        timeout=(10, 20)
    )
    response.raise_for_status()

    data = response.json()
    latitude = float(data['latitude'])
    longitude = float(data['longitude'])

    print("ISS Latitude:", latitude)
    print("ISS Longitude:", longitude)

    # Reverse geocoding
    geo_response = requests.get(
        "https://api.bigdatacloud.net/data/reverse-geocode-client",
        params={
            "latitude": latitude,
            "longitude": longitude,
            "localityLanguage": "en"
        },
        timeout=(5, 10)
    )
    geo_response.raise_for_status()

    geo_data = geo_response.json()

    locality = geo_data.get('locality') or ""
    continent = geo_data.get('continent') or ""
    country = geo_data.get('countryName') or ""

    if "GMT" in locality:
        if continent:
            location = continent
        else:
            informative = geo_data.get('localityInfo', {}).get('informative', [])
            location = informative[0]['name'] if informative else "Open ocean"

    elif not locality:
        location = continent or country or "Open ocean"

    else:
        location = locality + ", " + country

    print("ISS Location:", location)

    # Retrieve weather from Open-Meteo
    weather_descriptions = {
        0: "Clear sky",
        1: "Mainly clear",
        2: "Partly cloudy",
        3: "Overcast",
        45: "Fog",
        48: "Depositing rime fog",
        51: "Light drizzle",
        53: "Moderate drizzle",
        55: "Dense drizzle",
        61: "Slight rain",
        63: "Moderate rain",
        65: "Heavy rain",
        71: "Slight snow",
        73: "Moderate snow",
        75: "Heavy snow",
        80: "Rain showers",
        81: "Moderate rain showers",
        82: "Violent rain showers",
        95: "Thunderstorm",
        96: "Thunderstorm with hail",
        99: "Heavy thunderstorm with hail"
    }

    try:
        weather_response = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": latitude,
                "longitude": longitude,
                "current": "temperature_2m,weather_code",
                "timezone": "auto"
            },
            timeout=(10, 20)
        )
        weather_response.raise_for_status()

        current = weather_response.json()['current']

        weather = weather_descriptions.get(
            current['weather_code'],
            "Unknown conditions"
        )
        temperature = current['temperature_2m']

    except requests.RequestException as error:
        print("Weather retrieval failed:", error)
        weather = "Unavailable"
        temperature = None

    print("ISS Weather:", weather)
    print("ISS Temperature:", temperature)

    # Save observation to existing database
    connection = sqlite3.connect(ISS_DATABASE)
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO iss_records
        (recorded_at, latitude, longitude, location, weather, temperature)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        latitude,
        longitude,
        location,
        weather,
        temperature
    ))

    connection.commit()
    connection.close()

    print("ISS observation successfully saved.")

if __name__ == "__main__":
    collect_iss()