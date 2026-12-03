import re
import requests

NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
REQUEST_HEADERS = {
    "User-Agent": "TATHVA-Fashion-Assistant/1.0 (https://github.com/tathva-fashion)",
    "Accept-Language": "en-IN,en;q=0.9",
}
REQUEST_TIMEOUT = 12


def _extract_indian_pincode(raw_postcode):
    if not raw_postcode:
        return ""
    cleaned = re.sub(r"\s+", "", str(raw_postcode))
    match = re.search(r"[1-9]\d{5}", cleaned)
    return match.group(0) if match else ""


def _parse_nominatim_address(payload):
    addr = payload.get("address", {}) or {}
    house_number = (
        addr.get("house_number")
        or addr.get("house_name")
        or addr.get("building")
        or ""
    )

    street_parts = []
    for key in ("road", "pedestrian", "residential", "neighbourhood", "suburb", "quarter", "locality"):
        val = addr.get(key)
        if val and val not in street_parts:
            street_parts.append(val)
    street = ", ".join(street_parts[:2])

    city = (
        addr.get("city")
        or addr.get("town")
        or addr.get("village")
        or addr.get("municipality")
        or addr.get("city_district")
        or addr.get("state_district")
        or addr.get("county")
        or ""
    )

    state = addr.get("state") or addr.get("region") or ""
    pincode = _extract_indian_pincode(addr.get("postcode", ""))

    return {
        "house_number": house_number.strip(),
        "street": street.strip(),
        "city": city.strip(),
        "state": state.strip(),
        "pincode": pincode,
        "display_name": payload.get("display_name", "").strip(),
    }


def reverse_geocode(latitude, longitude):
    """
    Reverse geocode real browser GPS coordinates using OpenStreetMap Nominatim.
    Never returns fabricated address data on failure.
    """
    try:
        lat = float(latitude)
        lon = float(longitude)
    except (TypeError, ValueError):
        return {"success": False, "error": "Invalid coordinates provided."}

    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return {"success": False, "error": "Coordinates out of valid geographic range."}

    try:
        resp = requests.get(
            NOMINATIM_REVERSE_URL,
            params={
                "lat": lat,
                "lon": lon,
                "format": "jsonv2",
                "addressdetails": 1,
                "zoom": 18,
            },
            headers=REQUEST_HEADERS,
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.Timeout:
        return {
            "success": False,
            "error": "Location lookup timed out. Please try again or enter your address manually.",
        }
    except requests.RequestException as exc:
        return {
            "success": False,
            "error": f"Could not reach geocoding service: {exc}",
        }
    except ValueError:
        return {
            "success": False,
            "error": "Received an invalid response from the geocoding service.",
        }

    if not isinstance(data, dict) or data.get("error"):
        return {
            "success": False,
            "error": data.get("error", "Could not resolve an address for these coordinates.")
            if isinstance(data, dict)
            else "Could not resolve address.",
        }

    parsed = _parse_nominatim_address(data)
    parsed["latitude"] = lat
    parsed["longitude"] = lon
    return {"success": True, "address": parsed}


def search_location(query, limit=5, country_codes="in"):
    """
    Search for real delivery addresses/localities via OpenStreetMap Nominatim.
    """
    if not isinstance(query, str) or len(query.strip()) < 3:
        return {
            "success": False,
            "error": "Please enter at least 3 characters (area, street, city, or PIN code).",
            "results": [],
        }

    params = {
        "q": query.strip(),
        "format": "jsonv2",
        "addressdetails": 1,
        "limit": max(1, min(int(limit), 8)),
    }
    if country_codes:
        params["countrycodes"] = country_codes

    try:
        resp = requests.get(
            NOMINATIM_SEARCH_URL,
            params=params,
            headers=REQUEST_HEADERS,
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        items = resp.json()
    except requests.Timeout:
        return {
            "success": False,
            "error": "Address search timed out. Please try again.",
            "results": [],
        }
    except requests.RequestException as exc:
        return {
            "success": False,
            "error": f"Address search service unavailable: {exc}",
            "results": [],
        }
    except ValueError:
        return {
            "success": False,
            "error": "Invalid response from address search service.",
            "results": [],
        }

    if not isinstance(items, list) or not items:
        return {
            "success": False,
            "error": "No matching locations found. Try adding your city or PIN code.",
            "results": [],
        }

    results = []
    for item in items:
        parsed = _parse_nominatim_address(item)
        try:
            parsed["latitude"] = float(item.get("lat"))
            parsed["longitude"] = float(item.get("lon"))
        except (TypeError, ValueError):
            parsed["latitude"] = None
            parsed["longitude"] = None
        results.append(parsed)

    return {"success": True, "results": results}
