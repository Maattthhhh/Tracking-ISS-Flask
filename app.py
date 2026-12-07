import os
from flask import Flask, render_template, request, jsonify
import re
import bs4
import requests
import json
from urllib.request import urlopen as uReq
from bs4 import BeautifulSoup as soup
from geopy.geocoders import Nominatim
import urllib.parse
from lxml import etree
from PIL import Image
import sqlite3
from datetime import datetime, timezone

my_email = os.getenv("MY_SCRAPER_EMAIL", "satoshi.kon.fanboy@gmail.com")
app = Flask(__name__)

def create_database():
    connection = sqlite3.connect("iss_history.db")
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
    existing_columns = [column[1] for column in cursor.fetchall()]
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

def get_history(selected_date):
    connection = sqlite3.connect("iss_history.db")
    cursor = connection.cursor()
    cursor.execute("""
        SELECT *
        FROM iss_records
        WHERE DATE(recorded_at) = ?
    """, (selected_date,))
    records = cursor.fetchall()
    connection.close()
    return records

@app.route('/get_history')
def history():
    selected_date = request.args.get('date')
    records = get_history(selected_date)
    return jsonify(records)

@app.route('/')
def index():
    cleaned_text = ""
    wiki_title = None
    wiki_url = None
    wiki_description = None
    wiki_image = None
    response = None
    page_soup = None
    req = requests.get(
        'https://api.wheretheiss.at/v1/satellites/25544',
        timeout=(10, 20)
    )
    data = req.json()
    latitude = float(data['latitude'])
    longitude = float(data['longitude'])
    wikimage_src = "static/globe.gif"

    print("ISS Latitude: ", latitude)
    print("ISS Longitude: ", longitude)

    #uses an API to locate which city, country and/or continent the coordinates point towards
    req = requests.get("https://api.bigdatacloud.net/data/reverse-geocode-client?latitude="+str(latitude)+"&longitude="+str(longitude)+"&localityLanguage=en",
    timeout=(5, 10))
    if req.status_code == 200:
        iss = req.json()

        def get_condition(city):
            url = "http://wttr.in/" + city + "?format=%t"
            page = uReq(url)
            raw = page.read()
            condition = raw.decode("utf-8")
            return condition

        if "GMT" in iss['locality'] or iss['locality'] =='':
            if "GMT" in iss['countryName'] or iss['countryName'] =='':
                if "GMT" in iss['continent'] or iss['continent'] =='':
                    my_url = "https://en.wikipedia.org/wiki/"+iss['localityInfo']['informative'][0]['name']
                    headers = {
                        "User-Agent": "Maattthhhh ({my_email}) Python-requests"
                    }
                    response = requests.get(my_url, headers=headers)
                    if response.status_code == 200:
                        page_soup = soup(response.content, "html.parser")
                        paragraphs = page_soup.findAll('p')
                        filter_phrases = ["was the", "is the", "are the", "was a", "is a", "are a"]
                        exclude = "This is an accepted version of this page"
                        wikimages = page_soup.findAll('img', {'src': re.compile(r"\.(jpg|jpeg|png|gif|webp)", re.IGNORECASE)})
                        wikimage_src = "static/clippy.png"
                        for img in wikimages:
                            # 1. Get the parent tags to check if it's a top-page indicator icon (like the lock)
                            parent_classes = img.find_parent(class_="mw-indicator")
                            
                            # 2. Check if the image text or alt attribute contains protection keywords
                            alt_text = img.get('alt', '')
                            is_protection_icon = "protected" in alt_text.lower() or "indicator" in img.get('class', [])
                            
                            if parent_classes or is_protection_icon:
                                continue # Skip this icon and move to the next image
                                
                            # 3. If it's a valid article image, grab it and stop looping
                            wikimage_src = img['src']
                            break

                        # Ensure the URL is fully qualified if it starts with '//'
                        if wikimage_src.startswith("//"):
                            wikimage_src = "https:" + wikimage_src
                        
                        for p in paragraphs:
                            paragraph_text = p.get_text().lower()
                             # Skip this paragraph if it is the "accepted version" notice
                            if exclude.lower() in paragraph_text:
                                continue

                            # Skip it if it doesn't contain any of the phrases we want
                            if not any(phrase in paragraph_text for phrase in filter_phrases):
                                continue
                            text_with_notations = p.get_text()
                            cleaned_text = re.sub(r'\[\d+\]', '', text_with_notations)
                            wiki_description = cleaned_text
                            print()
                            print("The International Space Station is currently near "+iss['localityInfo']['informative'][0]['name']+".")
                            print()
                            print(cleaned_text)
                            break
                    else:
                        print("The International Space Station is currently near "+iss['localityInfo']['informative'][0]['name']+".")
                else:
                    my_url = "https://en.wikipedia.org/wiki/"+iss['continent']
                    headers = {
                        "User-Agent": "Maattthhhh ({my_email}) Python-requests"
                    }
                    response = requests.get(my_url, headers=headers)
                    #uses webscraping to get general info on the current location through Wikipedia
                    if response.status_code == 200:
                        page_soup = soup(response.content, "html.parser")
                        paragraphs = page_soup.findAll('p')
                        filter_phrases = ["was the", "is the", "are the", "was a", "is a", "are a"]
                        exclude = "This is an accepted version of this page"
                        wikimages = page_soup.findAll('img', {'src': re.compile(r"\.(jpg|jpeg|png|gif|webp)", re.IGNORECASE)})
                        wikimage_src = "static/clippy.png"
                        for img in wikimages:
                            # 1. Get the parent tags to check if it's a top-page indicator icon (like the lock)
                            parent_classes = img.find_parent(class_="mw-indicator")
                            
                            # 2. Check if the image text or alt attribute contains protection keywords
                            alt_text = img.get('alt', '')
                            is_protection_icon = "protected" in alt_text.lower() or "indicator" in img.get('class', [])
                            
                            if parent_classes or is_protection_icon:
                                continue # Skip this icon and move to the next image
                                
                            # 3. If it's a valid article image, grab it and stop looping
                            wikimage_src = img['src']
                            break

                        # Ensure the URL is fully qualified if it starts with '//'
                        if wikimage_src.startswith("//"):
                            wikimage_src = "https:" + wikimage_src

                        for p in paragraphs:
                            paragraph_text = p.get_text().lower()
                             # Skip this paragraph if it is the "accepted version" notice
                            if exclude.lower() in paragraph_text:
                                continue

                            # Skip it if it doesn't contain any of the phrases we want
                            if not any(phrase in paragraph_text for phrase in filter_phrases):
                                continue
                            text_with_notations = p.get_text()
                            cleaned_text = re.sub(r'\[\d+\]', '', text_with_notations)
                            wiki_description = cleaned_text
                            print()
                            print("The International Space Station is currently near "+iss['continent'])
                            print()
                            print(cleaned_text)
                            break
                    else:
                        cleaned_text = "The International Space Station is currently near "+iss['continent']+"."
            else:
                my_url = "https://en.wikipedia.org/wiki/"+iss['countryName']
                headers = {
                    "User-Agent": "Maattthhhh ({my_email}) Python-requests"
                }
                response = requests.get(my_url, headers=headers)

                if response.status_code == 200:
                    page_soup = soup(response.content, "html.parser")
                    paragraphs = page_soup.findAll('p')
                    filter_phrases = ["was the", "is the", "are the", "was a", "is a", "are a"]
                    exclude = "This is an accepted version of this page"
                    wikimages = page_soup.findAll('img', {'src': re.compile(r"\.(jpg|jpeg|png|gif|webp)", re.IGNORECASE)})
                    wikimage_src = "static/clippy.png"
                    for img in wikimages:
                        # 1. Get the parent tags to check if it's a top-page indicator icon (like the lock)
                        parent_classes = img.find_parent(class_="mw-indicator")
                        
                        # 2. Check if the image text or alt attribute contains protection keywords
                        alt_text = img.get('alt', '')
                        is_protection_icon = "protected" in alt_text.lower() or "indicator" in img.get('class', [])
                        
                        if parent_classes or is_protection_icon:
                            continue # Skip this icon and move to the next image
                            
                        # 3. If it's a valid article image, grab it and stop looping
                        wikimage_src = img['src']
                        break

                    # Ensure the URL is fully qualified if it starts with '//'
                    if wikimage_src.startswith("//"):
                        wikimage_src = "https:" + wikimage_src

                    for p in paragraphs:
                        paragraph_text = p.get_text().lower()
                         # Skip this paragraph if it is the "accepted version" notice
                        if exclude.lower() in paragraph_text:
                            continue

                        # Skip it if it doesn't contain any of the phrases we want
                        if not any(phrase in paragraph_text for phrase in filter_phrases):
                            continue
                        text_with_notations = p.get_text()
                        cleaned_text = re.sub(r'\[\d+\]', '', text_with_notations)
                        wiki_description = cleaned_text
                        print()
                        print("The International Space Station is currently near "+iss['countryName'])
                        print()
                        print(cleaned_text)
                        break
                else:
                    print()
                    cleaned_text = "The International Space Station is currently near "+iss['countryName']
        else:
            my_url = "https://en.wikipedia.org/wiki/"+iss['locality']
            headers = {
                "User-Agent": "Maattthhhh ({my_email}) Python-requests"
            }
            response = requests.get(my_url, headers=headers)

            if response.status_code == 200:
                page_soup = soup(response.content, "html.parser")
                paragraphs = page_soup.findAll('p')
                filter_phrases = ["was the", "is the", "are the", "was a", "is a", "are a"]
                exclude = "This is an accepted version of this page"
                wikimages = page_soup.findAll('img', {'src': re.compile(r"\.(jpg|jpeg|png|gif|webp)", re.IGNORECASE)})
                wikimage_src = "static/clippy.png"
                for img in wikimages:
                    # 1. Get the parent tags to check if it's a top-page indicator icon (like the lock)
                    parent_classes = img.find_parent(class_="mw-indicator")
                    
                    # 2. Check if the image text or alt attribute contains protection keywords
                    alt_text = img.get('alt', '')
                    is_protection_icon = "protected" in alt_text.lower() or "indicator" in img.get('class', [])
                    
                    if parent_classes or is_protection_icon:
                        continue # Skip this icon and move to the next image
                        
                    # 3. If it's a valid article image, grab it and stop looping
                    wikimage_src = img['src']
                    break

                # Ensure the URL is fully qualified if it starts with '//'
                if wikimage_src.startswith("//"):
                    wikimage_src = "https:" + wikimage_src

                for p in paragraphs:
                    paragraph_text = p.get_text().lower()
                     # Skip this paragraph if it is the "accepted version" notice
                    if exclude.lower() in paragraph_text:
                        continue

                    # Skip it if it doesn't contain any of the phrases we want
                    if not any(phrase in paragraph_text for phrase in filter_phrases):
                        continue
                    text_with_notations = p.get_text()
                    cleaned_text = re.sub(r'\[\d+\]', '', text_with_notations)
                    wiki_description = cleaned_text
                    print()
                    print("The International Space Station is currently near "+iss['locality']+", "+iss['countryName']+".")
                    print()
                    print(cleaned_text)
                    break
            else:
                print()
                try:
                    city = iss['locality']
                    encoded_city = urllib.parse.quote(city)
                    condition = get_condition(encoded_city)
                    print("The International Space Station is currently near "+iss['locality']+", "+iss['countryName']+".")
                    cleaned_text = "The current weather in " + city + " is " + condition
                except Exception as e:
                    cleaned_text = "The International Space Station is currently near "+iss['locality']+", "+iss['countryName']+"."
    if response is not None and response.status_code == 200 and page_soup is not None:
        heading = page_soup.find(id="firstHeading")
        wiki_title = heading.get_text(strip=True) if heading else None
        wiki_url = response.url
        wiki_image = wikimage_src

    return render_template(
        'index.html',
        cleaned_text=cleaned_text,
        wikimage_src=wikimage_src,
        wiki_title=wiki_title,
        wiki_url=wiki_url,
        wiki_description=wiki_description,
        wiki_image=wiki_image
    )
@app.route('/save_history', methods=['POST'])
def save_history():
    data = request.get_json()
    connection = sqlite3.connect("iss_history.db")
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
        datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        data['latitude'],
        data['longitude'],
        data['location'],
        data['weather'],
        data['temperature'],
        data.get('wiki_title'),
        data.get('wiki_url'),
        data.get('wiki_description'),
        data.get('wiki_image')
    ))
    connection.commit()
    connection.close()
    return jsonify({"status": "success"})

@app.route('/get_all_history')
def get_all_history():
    connection = sqlite3.connect("iss_history.db")
    connection.row_factory = sqlite3.Row
    records = connection.execute("""
        SELECT *
        FROM iss_records
        ORDER BY id DESC
    """).fetchall()
    connection.close()
    return jsonify([dict(row) for row in records])

@app.route('/static/<path:filename>')
def serve_static(filename):
    return send_from_directory('static', filename)

if __name__ == '__main__':
    app.run(debug=True)