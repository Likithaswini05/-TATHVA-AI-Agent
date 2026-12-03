
from pathlib import Path

from tools.file_utils import atomic_write_json, locked_read_json, scoped_customer_key
from tools.product_tool import load_products as _load_scoped_products

BASE_DIR = Path(__file__).resolve().parent.parent

WISHLIST_FILE = BASE_DIR / "data" / "wishlist.json"
PRODUCT_FILE = BASE_DIR / "data" / "products.json"


def load_wishlist():
    return locked_read_json(WISHLIST_FILE, {})


def save_wishlist(wishlist):
    atomic_write_json(WISHLIST_FILE, wishlist, indent=4, ensure_ascii=False)


def load_products(dealer_id=None):
    return _load_scoped_products(dealer_id=dealer_id)


def add_to_wishlist(customer_id, product_name, dealer_id=None):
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

    wishlist = load_wishlist()
    ckey = scoped_customer_key(customer_id, dealer_id)
    customer_wishlist = wishlist.setdefault(ckey, {})

    product_key = product["id"]

    if product_key in customer_wishlist:
        return {"success": False, "message": "This product is already in your wishlist."}

    customer_wishlist[product_key] = {
        "product_id": product["id"],
        "product_name": product["name"],
        "category": product["category"],
        "price": product["price"],
        "colour": product.get("colour", product.get("color", "Not specified")),
        "dealer_id": product.get("dealer_id", "tathva_default"),
    }

    save_wishlist(wishlist)

    return {"success": True, "message": f"{product['name']} added to your wishlist."}


def view_wishlist(customer_id, dealer_id=None):
    wishlist = load_wishlist()
    ckey = scoped_customer_key(customer_id, dealer_id)
    customer_wishlist = wishlist.get(ckey, {})

    if not customer_wishlist:
        return {
            "success": True,
            "message": "Your wishlist is empty.",
            "items": [],
            "total_items": 0,
        }

    items = list(customer_wishlist.values())

    return {"success": True, "items": items, "total_items": len(items)}


def remove_from_wishlist(customer_id, product_name, dealer_id=None):
    if not isinstance(product_name, str) or not product_name.strip():
        return {"success": False, "message": "Invalid product name."}

    wishlist = load_wishlist()
    ckey = scoped_customer_key(customer_id, dealer_id)
    customer_wishlist = wishlist.get(ckey, {})

    if not customer_wishlist:
        return {"success": False, "message": "Your wishlist is empty."}

    product_key = next(
        (
            key for key, item in customer_wishlist.items()
            if item["product_name"].lower() == product_name.strip().lower()
        ),
        None,
    )

    if product_key is None:
        return {"success": False, "message": "Product not found in your wishlist."}

    removed_product = customer_wishlist.pop(product_key)

    if not customer_wishlist:
        wishlist.pop(ckey, None)

    save_wishlist(wishlist)

    return {
        "success": True,
        "message": f"{removed_product['product_name']} removed from your wishlist.",
    }


def clear_wishlist(customer_id, dealer_id=None):
    wishlist = load_wishlist()
    ckey = scoped_customer_key(customer_id, dealer_id)

    if ckey not in wishlist:
        return {"success": False, "message": "Your wishlist is already empty."}

    del wishlist[ckey]
    save_wishlist(wishlist)

    return {"success": True, "message": "Your wishlist has been cleared."}
