
import os
import requests
from dotenv import load_dotenv

load_dotenv()

GOOGLE_SCRIPT_URL = os.getenv("GOOGLE_SCRIPT_URL")
GOOGLE_SHEETS_TOKEN = os.getenv("GOOGLE_SHEETS_TOKEN")


def send_order_to_sheet(order):
    if not GOOGLE_SCRIPT_URL or not GOOGLE_SHEETS_TOKEN:
        return {
            "success": False,
            "message": "Google Sheets configuration missing in .env"
        }

    payload = {
        "token": GOOGLE_SHEETS_TOKEN,
        "order": order
    }

    try:
        response = requests.post(
            GOOGLE_SCRIPT_URL,
            json=payload,
            timeout=30
        )

        response.raise_for_status()
        result = response.json()

        return result

    except requests.RequestException as error:
        return {
            "success": False,
            "message": str(error)
        }
    except ValueError:
        return {
            "success": False,
            "message": "Invalid response from Google Apps Script"
        }
