import os
import sqlite3
from datetime import datetime, timezone, timedelta
from atproto import Client

DB_NAME = "iss_history.db"

def post_iss_update():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bluesky_posts (
            iss_record_id INTEGER PRIMARY KEY,
            posted_at TEXT NOT NULL,
            post_uri TEXT
        )
    """)

    cursor.execute("""
        SELECT id, recorded_at, latitude, longitude,
               location, weather, temperature
        FROM iss_records
        ORDER BY id DESC
        LIMIT 1
    """)

    record = cursor.fetchone()

    if not record:
        print("No ISS observations found.")
        conn.close()
        return

    cursor.execute(
        "SELECT iss_record_id FROM bluesky_posts WHERE iss_record_id = ?",
        (record["id"],)
    )

    if cursor.fetchone():
        print("This ISS observation has already been posted.")
        conn.close()
        return

    recorded_at = datetime.fromisoformat(
        str(record["recorded_at"]).replace("Z", "+00:00")
    )

    if recorded_at.tzinfo is None:
        recorded_at = recorded_at.replace(tzinfo=timezone.utc)

    if datetime.now(timezone.utc) - recorded_at > timedelta(hours=26):
        print("Latest ISS observation is too old. Skipping post.")
        conn.close()
        return

    client = Client()

    handle = os.environ.get("BLUESKY_HANDLE", "")
    password = os.environ.get("BLUESKY_APP_PASSWORD", "")

    print("Handle secret exists:", bool(handle))
    print("Handle has @ prefix:", handle.startswith("@"))
    print("Handle contains spaces:", any(c.isspace() for c in handle))
    print("Password secret exists:", bool(password))
    print("Password length:", len(password))
    print("Password hyphen count:", password.count("-"))
    print("Password has surrounding whitespace:", password != password.strip())

    client.login(handle.strip(), password.strip())

    print("Bluesky authentication successful!")

    post_text = (
        f"🛰️ ISS Tracker Update\n\n"
        f"📍 Location: {record['location']}\n"
        f"🌐 Coordinates: {record['latitude']}, "
        f"{record['longitude']}\n"
        f"🌤️ Weather: {record['weather']}\n"
        f"🌡️ Temperature: {record['temperature']}\n\n"
        f"#ISS #Space #Tracking"
    )

    response = client.send_post(text=post_text)

    cursor.execute("""
        INSERT INTO bluesky_posts (iss_record_id, posted_at, post_uri)
        VALUES (?, ?, ?)
    """, (
        record["id"],
        datetime.now(timezone.utc).isoformat(),
        response.uri
    ))

    conn.commit()
    conn.close()

    print("ISS update successfully published to Bluesky!")

if __name__ == "__main__":
    post_iss_update()