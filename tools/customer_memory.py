import json
import os
import re
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent.parent
MEMORY_FILE = BASE_DIR / "memory" / "customer_memory.json"


def load_memory():
    if not MEMORY_FILE.exists():
        return {}

    with open(MEMORY_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def _write_memory(memory):
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = MEMORY_FILE.with_suffix(".json.tmp")
    with open(tmp_path, "w", encoding="utf-8") as file:
        json.dump(memory, file, indent=4, ensure_ascii=False)
    os.replace(tmp_path, MEMORY_FILE)


def save_customer_preference(customer_id, preference, value):
    if not all(
        isinstance(item, str) and item.strip()
        for item in [customer_id, preference, value]
    ):
        return {"success": False, "message": "Invalid memory details."}

    memory = load_memory()
    cid = customer_id.strip()

    if cid not in memory:
        memory[cid] = {}

    memory[cid][preference.strip()] = value.strip()
    memory[cid]["last_updated"] = datetime.now().isoformat()

    _write_memory(memory)

    return {
        "success": True,
        "message": "Customer preference saved successfully."
    }


def get_customer_memory(customer_id):
    if not isinstance(customer_id, str) or not customer_id.strip():
        return {}
    memory = load_memory()
    return memory.get(customer_id.strip(), {})


def save_delivery_address(
    customer_id,
    house_number,
    street,
    city,
    state,
    pincode,
    customer_name="",
    formatted_address="",
    latitude=None,
    longitude=None,
):
    """Save a validated delivery address into the customer's persistent profile."""
    if not isinstance(customer_id, str) or not customer_id.strip():
        return {"success": False, "message": "Customer mobile number is required."}

    required = [house_number, street, city, state]
    if not all(isinstance(f, str) and f.strip() for f in required):
        return {
            "success": False,
            "message": "Complete delivery address (house number, street, city, state) is required.",
        }

    pin = (pincode or "").strip()
    if not re.fullmatch(r"[1-9]\d{5}", pin):
        return {"success": False, "message": "Enter a valid 6-digit Indian PIN code."}

    memory = load_memory()
    cid = customer_id.strip()
    profile = memory.setdefault(cid, {})

    address_record = {
        "house_number": house_number.strip(),
        "street": street.strip(),
        "city": city.strip(),
        "state": state.strip(),
        "pincode": pin,
    }
    if formatted_address and isinstance(formatted_address, str):
        address_record["formatted_address"] = formatted_address.strip()
    if latitude is not None and longitude is not None:
        address_record["latitude"] = float(latitude)
        address_record["longitude"] = float(longitude)

    profile["delivery_address"] = address_record
    if isinstance(customer_name, str) and customer_name.strip():
        profile["customer_name"] = customer_name.strip()
    profile["last_updated"] = datetime.now().isoformat()

    _write_memory(memory)

    return {
        "success": True,
        "message": "Delivery address saved to your customer profile.",
        "delivery_address": address_record,
        "customer_name": profile.get("customer_name", ""),
    }


def get_delivery_address(customer_id):
    """Retrieve a customer's saved delivery address and name from profile memory."""
    profile = get_customer_memory(customer_id)
    if not isinstance(profile, dict):
        return {}
    address = profile.get("delivery_address", {})
    if not isinstance(address, dict) or not address:
        return {}
    return {
        "customer_name": profile.get("customer_name", ""),
        **address,
    }
