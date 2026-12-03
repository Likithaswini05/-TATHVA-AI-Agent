
from pathlib import Path

from tools.file_utils import atomic_write_json, locked_read_json, scoped_customer_key
from tools.product_tool import load_products as _load_scoped_products

BASE_DIR = Path(__file__).resolve().parent.parent

FAVOURITES_FILE = BASE_DIR / "data" / "favourites.json"
PRODUCT_FILE = BASE_DIR / "data" / "products.json"


def load_favourites():
    return locked_read_json(FAVOURITES_FILE, {})


def save_favourites(favourites):
    atomic_write_json(FAVOURITES_FILE, favourites, indent=4, ensure_ascii=False)


def load_products(dealer_id=None):
    return _load_scoped_products(dealer_id=dealer_id)


def add_to_favourites(customer_id, product_name, dealer_id=None):
    if not isinstance(customer_id, str) or not customer_id.strip():
        return {"success": False, "message": "Invalid customer ID."}

    if not isinstance(product_name, str) or not product_name.strip():
        return {"success": False, "message": "Invalid product name."}

    products = load_products(dealer_id=dealer_id)

    product = next(
        (p for p in products if p["name"].lower() == product_name.strip().lower()),
        None,
    )

    if not product:
        return {"success": False, "message": "Product not found."}

    favourites = load_favourites()
    ckey = scoped_customer_key(customer_id, dealer_id)
    customer_favourites = favourites.setdefault(ckey, {})

    product_key = product["id"]

    if product_key in customer_favourites:
        return {"success": False, "message": "This product is already in your favourites."}

    customer_favourites[product_key] = {
        "product_id": product["id"],
        "product_name": product["name"],
        "category": product["category"],
        "price": product["price"],
        "colour": product.get("colour", product.get("color", "Not specified")),
        "dealer_id": product.get("dealer_id", "tathva_default"),
    }

    save_favourites(favourites)

    return {"success": True, "message": f"{product['name']} added to your favourites."}


def view_favourites(customer_id, dealer_id=None):
    favourites = load_favourites()
    ckey = scoped_customer_key(customer_id, dealer_id)
    customer_favourites = favourites.get(ckey, {})

    if not customer_favourites:
        return {
            "success": True,
            "message": "Your favourites list is empty.",
            "items": [],
            "total_items": 0,
        }

    items = list(customer_favourites.values())

    return {"success": True, "items": items, "total_items": len(items)}


def remove_from_favourites(customer_id, product_name, dealer_id=None):
    if not isinstance(product_name, str) or not product_name.strip():
        return {"success": False, "message": "Invalid product name."}

    favourites = load_favourites()
    ckey = scoped_customer_key(customer_id, dealer_id)
    customer_favourites = favourites.get(ckey, {})

    if not customer_favourites:
        return {"success": False, "message": "Your favourites list is empty."}

    product_key = next(
        (
            key for key, item in customer_favourites.items()
            if item["product_name"].lower() == product_name.strip().lower()
        ),
        None,
    )

    if product_key is None:
        return {"success": False, "message": "Product not found in your favourites."}

    removed_product = customer_favourites.pop(product_key)

    if not customer_favourites:
        favourites.pop(ckey, None)

    save_favourites(favourites)

    return {
        "success": True,
        "message": f"{removed_product['product_name']} removed from your favourites.",
    }


def clear_favourites(customer_id, dealer_id=None):
    favourites = load_favourites()
    ckey = scoped_customer_key(customer_id, dealer_id)

    if ckey not in favourites:
        return {"success": False, "message": "Your favourites list is already empty."}

    del favourites[ckey]
    save_favourites(favourites)

    return {"success": True, "message": "Your favourites list has been cleared."}
