from atproto import Client
from getpass import getpass

handle = input("Bluesky handle: ").strip()
password = getpass("Bluesky app password: ").strip()

client = Client()

try:
    client.login(handle, password)
    print("SUCCESS! Bluesky authentication works.")
except Exception as e:
    print("LOGIN FAILED:", type(e).__name__, str(e))