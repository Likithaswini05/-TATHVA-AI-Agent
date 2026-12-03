import re
from datetime import datetime
from pathlib import Path

from tools.db_store import sync_customer_to_db
from tools.file_utils import atomic_write_json, locked_read_json, scoped_customer_key

BASE_DIR = Path(__file__).resolve().parent.parent
MEMORY_FILE = BASE_DIR / "memory" / "customer_memory.json"


def load_memory():
    return locked_read_json(MEMORY_FILE, {})


def _write_memory(memory):
    atomic_write_json(MEMORY_FILE, memory, indent=4, ensure_ascii=False)


def save_customer_preference(customer_id, preference, value, dealer_id=None):
    if not all(
        isinstance(item, str) and item.strip()
        for item in [customer_id, preference, value]
    ):
        return {"success": False, "message": "Invalid memory details."}

    memory = load_memory()
    ckey = scoped_customer_key(customer_id, dealer_id)

    if ckey not in memory:
        memory[ckey] = {}

    memory[ckey][preference.strip()] = value.strip()
    if dealer_id:
        memory[ckey]["dealer_id"] = str(dealer_id).strip().lower()
    memory[ckey]["last_updated"] = datetime.now().isoformat()

    _write_memory(memory)
    try:
        sync_customer_to_db(ckey, memory[ckey])
    except Exception:
        pass

    return {
        "success": True,
        "message": "Customer preference saved successfully.",
    }


def get_customer_memory(customer_id, dealer_id=None):
    if not isinstance(customer_id, str) or not customer_id.strip():
        return {}
    memory = load_memory()
    ckey = scoped_customer_key(customer_id, dealer_id)
    return memory.get(ckey, {})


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
    dealer_id=None,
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
    ckey = scoped_customer_key(customer_id, dealer_id)
    profile = memory.setdefault(ckey, {})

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
    if dealer_id:
        profile["dealer_id"] = str(dealer_id).strip().lower()
    profile["last_updated"] = datetime.now().isoformat()

    _write_memory(memory)
    try:
        sync_customer_to_db(ckey, profile)
    except Exception:
        pass

    return {
        "success": True,
        "message": "Delivery address saved to your customer profile.",
        "delivery_address": address_record,
        "customer_name": profile.get("customer_name", ""),
    }


def get_delivery_address(customer_id, dealer_id=None):
    """Retrieve a customer's saved delivery address and name from profile memory."""
    profile = get_customer_memory(customer_id, dealer_id=dealer_id)
    if not isinstance(profile, dict):
        return {}
    address = profile.get("delivery_address", {})
    if not isinstance(address, dict) or not address:
        return {}
    return {
        "customer_name": profile.get("customer_name", ""),
        **address,
    }
