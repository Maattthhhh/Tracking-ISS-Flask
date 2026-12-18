import os
import re
import time
import sqlite3
import urllib.parse
import xml.etree.ElementTree as ET
import requests
from datetime import datetime, timezone
from flask import Flask, render_template, request, jsonify
from bs4 import BeautifulSoup as soup

# CONFIGURATION
my_email = os.getenv(
    "MY_SCRAPER_EMAIL",
    "satoshi.kon.fanboy@gmail.com"
)

app = Flask(__name__)
DATABASE = "iss_history.db"
news_cache = {}

# DATABASE
def create_database():
    connection = sqlite3.connect(DATABASE)
    cursor = connection.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS iss_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recorded_at TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            location TEXT,
            weather TEXT,
            temperature REAL
        )
    """)
    cursor.execute("PRAGMA table_info(iss_records)")
    existing_columns = [
        column[1]
        for column in cursor.fetchall()
    ]
    new_columns = {
        "wiki_title": "TEXT",
        "wiki_url": "TEXT",
        "wiki_description": "TEXT",
        "wiki_image": "TEXT"
    }
    for column, data_type in new_columns.items():
        if column not in existing_columns:
            cursor.execute(
                f"ALTER TABLE iss_records ADD COLUMN {column} {data_type}"
            )

    connection.commit()
    connection.close()
create_database()

# GOOGLE NEWS RSS
@app.route('/get_news')
def get_news():
    location = request.args.get(
        'location', ''
    ).strip().rstrip(',').strip()
    if not location:
        return jsonify({
            "articles": []
        })

    now = time.time()
    if location in news_cache:
        cached_data, cached_time = news_cache[location]
        if now - cached_time < 900:
            return jsonify(cached_data)

    search_query = f'"{location}" news'
    url = "https://news.google.com/rss/search"
    params = {
        "q": search_query,
        "hl": "en-PH",
        "gl": "PH",
        "ceid": "PH:en"
    }

    headers = {
        "User-Agent": "Mozilla/5.0"
    }
    try:
        response = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=(5, 20)
        )

        response.raise_for_status()
        root = ET.fromstring(response.content)
        articles = []
        for item in root.findall("./channel/item")[:15]:
            source = item.find("source")
            articles.append({
                "title": item.findtext(
                    "title",
                    "Untitled"
                ),
                "url": item.findtext(
                    "link",
                    ""
                ),
                "domain": (
                    source.text
                    if source is not None
                    else "Google News"
                ),
                "seendate": item.findtext(
                    "pubDate",
                    ""
                )
            })
        result = {
            "articles": articles
        }

        news_cache[location] = (result, now)
        print(
            f"Google News: Retrieved {len(articles)} "
            f"articles for {location}"
        )
        return jsonify(result)
    except requests.RequestException as error:

        print("Google News connection error:", error)
        return jsonify({
            "error": "Unable to connect to Google News",
            "details": str(error)
        }), 502

    except ET.ParseError as error:
        print("Google News XML parsing error:", error)
        return jsonify({
            "error": "Invalid Google News response",
            "details": str(error)
        }), 502

# WIKIPEDIA SCRAPER
def scrape_wikipedia(location):
    cleaned_text = ""
    wiki_title = None
    wiki_url = None
    wiki_description = None
    wiki_image = None
    # Use Clippy instead of the globe as fallback.
    wikimage_src = "static/clippy.png"
    headers = {
        "User-Agent": f"ISS-Tracker/1.0 ({my_email})"
    }

    try:
        # Search Wikipedia for the location.
        search_response = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "format": "json",
                "list": "search",
                "srsearch": location,
                "srnamespace": 0,
                "srlimit": 5
            },
            headers=headers,
            timeout=(5, 20)
        )

        search_response.raise_for_status()
        search_data = search_response.json()
        results = search_data.get(
            "query", {}
        ).get("search", [])

        # Try the location itself, then its country/region.
        if not results and "," in location:
            fallback_location = location.split(",")[-1].strip()
            search_response = requests.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "format": "json",
                    "list": "search",
                    "srsearch": fallback_location,
                    "srnamespace": 0,
                    "srlimit": 5
                },
                headers=headers,
                timeout=(5, 20)
            )
            search_response.raise_for_status()
            results = search_response.json().get(
                "query", {}
            ).get("search", [])

        if not results:
            cleaned_text = (
                "No matching Wikipedia article was found "
                "for this location."
            )
            return (
                cleaned_text,
                wikimage_src,
                wiki_title,
                wiki_url,
                wiki_description,
                wiki_image
            )

        # Retrieve the best matching article.
        page_id = results[0]["pageid"]
        article_response = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "format": "json",
                "pageids": page_id,
                "prop": "extracts|pageimages|info",
                "exintro": 1,
                "explaintext": 1,
                "piprop": "thumbnail",
                "pithumbsize": 800,
                "inprop": "url"
            },
            headers=headers,
            timeout=(5, 20)
        )

        article_response.raise_for_status()
        article_data = article_response.json()
        page = article_data["query"]["pages"][str(page_id)]
        wiki_title = page.get("title")
        wiki_url = page.get("fullurl")
        cleaned_text = page.get("extract", "").strip()
        cleaned_text = re.sub(
            r'\[\d+\]',
            '',
            cleaned_text
        )
        wiki_description = cleaned_text
        thumbnail = page.get("thumbnail", {})
        wiki_image = thumbnail.get("source")

        if wiki_image:
            wikimage_src = wiki_image

        if not cleaned_text:
            cleaned_text = (
                "Wikipedia article found, but no "
                "introductory description is available."
            )
        print("Wikipedia location:", location)
        print("Wikipedia title:", wiki_title)
        print("Wikipedia URL:", wiki_url)
        print("Wikipedia image:", wiki_image)
        print("Wikipedia description:", cleaned_text)
    except requests.RequestException as error:
        print("Wikipedia connection error:", error)
        cleaned_text = (
            "Wikipedia information is currently unavailable."
        )

    except Exception as error:
        print("Wikipedia scraper error:", error)
        cleaned_text = (
            "Unable to retrieve Wikipedia information."
        )
    return (
        cleaned_text,
        wikimage_src,
        wiki_title,
        wiki_url,
        wiki_description,
        wiki_image
    )

# ISS MAIN PAGE
@app.route('/')
def index():
    cleaned_text = ""
    wiki_title = None
    wiki_url = None
    wiki_description = None
    wiki_image = None
    wikimage_src = "static/globe.gif"
    try:
        req = requests.get(
            'https://api.wheretheiss.at/v1/satellites/25544',
            timeout=(10, 20)
        )
        req.raise_for_status()
        data = req.json()
        latitude = float(data['latitude'])
        longitude = float(data['longitude'])
        print("ISS Latitude:", latitude)
        print("ISS Longitude:", longitude)
        geo_url = (
            "https://api.bigdatacloud.net/data/reverse-geocode-client"
            f"?latitude={latitude}"
            f"&longitude={longitude}"
            "&localityLanguage=en"
        )
        geo_response = requests.get(
            geo_url,
            timeout=(5, 10)
        )
        geo_response.raise_for_status()
        iss = geo_response.json()
        locality = iss.get('locality') or ""
        country = iss.get('countryName') or ""
        continent = iss.get('continent') or ""
        if locality and "GMT" not in locality:
            location = locality

            if country:
                location += ", " + country
        else:
            location = (
                continent
                or country
                or "Open ocean"
            )
        print(
            "The International Space Station is currently near",
            location
        )
        (
            cleaned_text,
            wikimage_src,
            wiki_title,
            wiki_url,
            wiki_description,
            wiki_image
        ) = scrape_wikipedia(location)

    except requests.RequestException as error:
        print("ISS or geocoding API error:", error)
        cleaned_text = (
            "Unable to retrieve current ISS location information."
        )

    except (KeyError, ValueError, TypeError) as error:
        print("ISS data processing error:", error)
        cleaned_text = (
            "Unable to process current ISS location information."
        )
    return render_template(
        'index.html',
        cleaned_text=cleaned_text,
        wikimage_src=wikimage_src,
        wiki_title=wiki_title,
        wiki_url=wiki_url,
        wiki_description=wiki_description,
        wiki_image=wiki_image
    )

# SAVE ISS HISTORY
@app.route('/save_history', methods=['POST'])
def save_history():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({
            "error": "Invalid JSON data"
        }), 400

    required_fields = [
        'latitude',
        'longitude',
        'location'
    ]

    for field in required_fields:
        if field not in data:
            return jsonify({
                "error": f"Missing field: {field}"
            }), 400
    connection = sqlite3.connect(DATABASE)
    try:
        cursor = connection.cursor()
        cursor.execute("""
            INSERT INTO iss_records
            (
                recorded_at,
                latitude,
                longitude,
                location,
                weather,
                temperature,
                wiki_title,
                wiki_url,
                wiki_description,
                wiki_image
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

        """, (
            datetime.now(timezone.utc).strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            data['latitude'],
            data['longitude'],
            data['location'],
            data.get('weather'),
            data.get('temperature'),
            data.get('wiki_title'),
            data.get('wiki_url'),
            data.get('wiki_description'),
            data.get('wiki_image')

        ))
        connection.commit()
        return jsonify({
            "status": "success"
        })
    except sqlite3.Error as error:
        connection.rollback()
        print("Database save error:", error)
        return jsonify({
            "error": "Unable to save ISS record"
        }), 500
    finally:
        connection.close()

# GET ISS HISTORY BY DATE
def get_history(selected_date):
    connection = sqlite3.connect(DATABASE)
    try:
        cursor = connection.cursor()
        cursor.execute("""
            SELECT *
            FROM iss_records
            WHERE DATE(recorded_at) = ?
            ORDER BY recorded_at DESC
        """, (selected_date,))
        records = cursor.fetchall()
        return records
    finally:
        connection.close()

@app.route('/get_history')
def history():
    selected_date = request.args.get('date')
    if not selected_date:
        return jsonify({
            "error": "Date is required"
        }), 400
    records = get_history(selected_date)
    return jsonify(records)

# GET ALL ISS HISTORY
@app.route('/get_all_history')
def get_all_history():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    try:
        records = connection.execute("""
            SELECT *
            FROM iss_records
            ORDER BY id DESC
        """).fetchall()
        return jsonify([
            dict(row)
            for row in records
        ])
    finally:
        connection.close()
# APPLICATION STARTUP
if __name__ == '__main__':
    app.run(
        host='127.0.0.1',
        port=5000,
        debug=False,
        use_reloader=False
    )