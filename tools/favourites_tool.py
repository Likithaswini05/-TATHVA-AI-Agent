
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

FAVOURITES_FILE = BASE_DIR / "data" / "favourites.json"
PRODUCT_FILE = BASE_DIR / "data" / "products.json"


def load_favourites():
    if not FAVOURITES_FILE.exists():
        return {}

    with open(FAVOURITES_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_favourites(favourites):
    FAVOURITES_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(FAVOURITES_FILE, "w", encoding="utf-8") as file:
        json.dump(favourites, file, indent=4, ensure_ascii=False)


def load_products():
    with open(PRODUCT_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def add_to_favourites(customer_id, product_name):
    if not isinstance(customer_id, str) or not customer_id.strip():
        return {"success": False, "message": "Invalid customer ID."}

    if not isinstance(product_name, str) or not product_name.strip():
        return {"success": False, "message": "Invalid product name."}

    products = load_products()

    product = next(
        (
            p for p in products
            if p["name"].lower() == product_name.strip().lower()
        ),
        None
    )

    if not product:
        return {"success": False, "message": "Product not found."}

    favourites = load_favourites()
    customer_favourites = favourites.setdefault(customer_id, {})

    product_key = product["id"]

    if product_key in customer_favourites:
        return {
            "success": False,
            "message": "This product is already in your favourites."
        }

    customer_favourites[product_key] = {
        "product_id": product["id"],
        "product_name": product["name"],
        "category": product["category"],
        "price": product["price"],
        "colour": product.get("colour", product.get("color", "Not specified"))
    }

    save_favourites(favourites)

    return {
        "success": True,
        "message": f"{product['name']} added to your favourites."
    }


def view_favourites(customer_id):
    favourites = load_favourites()
    customer_favourites = favourites.get(customer_id, {})

    if not customer_favourites:
        return {
            "success": True,
            "message": "Your favourites list is empty.",
            "items": [],
            "total_items": 0
        }

    items = list(customer_favourites.values())

    return {
        "success": True,
        "items": items,
        "total_items": len(items)
    }


def remove_from_favourites(customer_id, product_name):
    if not isinstance(product_name, str) or not product_name.strip():
        return {"success": False, "message": "Invalid product name."}

    favourites = load_favourites()
    customer_favourites = favourites.get(customer_id, {})

    if not customer_favourites:
        return {
            "success": False,
            "message": "Your favourites list is empty."
        }

    product_key = next(
        (
            key for key, item in customer_favourites.items()
            if item["product_name"].lower() == product_name.strip().lower()
        ),
        None
    )

    if product_key is None:
        return {
            "success": False,
            "message": "Product not found in your favourites."
        }

    removed_product = customer_favourites.pop(product_key)

    if not customer_favourites:
        favourites.pop(customer_id, None)

    save_favourites(favourites)

    return {
        "success": True,
        "message": f"{removed_product['product_name']} removed from your favourites."
    }


def clear_favourites(customer_id):
    favourites = load_favourites()

    if customer_id not in favourites:
        return {
            "success": False,
            "message": "Your favourites list is already empty."
        }

    del favourites[customer_id]
    save_favourites(favourites)

    return {
        "success": True,
        "message": "Your favourites list has been cleared."
    }
