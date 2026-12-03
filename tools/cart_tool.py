from datetime import datetime
from pathlib import Path

from tools.file_utils import atomic_write_json, locked_read_json, scoped_customer_key
from tools.product_tool import load_products

BASE_DIR = Path(__file__).resolve().parent.parent

CART_FILE = BASE_DIR / "data" / "cart.json"
PRODUCT_FILE = BASE_DIR / "data" / "products.json"


def load_cart():
    return locked_read_json(CART_FILE, {})


def save_cart(cart):
    atomic_write_json(CART_FILE, cart, indent=4, ensure_ascii=False)


def add_to_cart(customer_id, product_name, size, quantity=1, dealer_id=None):
    if not all(isinstance(x, str) and x.strip() for x in [customer_id, product_name, size]):
        return {"success": False, "message": "Invalid customer or product details."}

    if type(quantity) is not int or quantity < 1:
        return {"success": False, "message": "Quantity must be a positive whole number."}

    products = load_products(dealer_id=dealer_id)

    product = next(
        (p for p in products if p["name"].lower() == product_name.strip().lower()),
        None,
    )

    if not product:
        return {"success": False, "message": "Product not found."}

    available_size = next(
        (s for s in product["sizes"] if s.lower() == size.strip().lower()),
        None,
    )

    if not available_size:
        return {"success": False, "message": "Selected size is unavailable."}

    cart = load_cart()
    ckey = scoped_customer_key(customer_id, dealer_id)
    customer_cart = cart.setdefault(ckey, {})

    key = f"{product['name']}|{available_size}"

    current_quantity = customer_cart.get(key, {}).get("quantity", 0)
    new_quantity = current_quantity + quantity

    if new_quantity > product["stock"]:
        return {
            "success": False,
            "message": f"Only {product['stock']} items are available.",
        }

    now_iso = datetime.now().isoformat()
    customer_cart[key] = {
        "product_name": product["name"],
        "product_id": product.get("id", ""),
        "dealer_id": product.get("dealer_id", "tathva_default"),
        "size": available_size,
        "quantity": new_quantity,
        "unit_price": product["price"],
        "added_at": customer_cart.get(key, {}).get("added_at", now_iso),
        "updated_at": now_iso,
    }

    save_cart(cart)

    return {
        "success": True,
        "message": f"{product['name']} added to your cart successfully.",
    }


def view_cart(customer_id, dealer_id=None):
    cart = load_cart()
    ckey = scoped_customer_key(customer_id, dealer_id)
    customer_cart = cart.get(ckey, {})

    if not customer_cart:
        return {"success": True, "message": "Your cart is empty.", "items": [], "total": 0}

    items = []
    total = 0

    for item in customer_cart.values():
        subtotal = item["unit_price"] * item["quantity"]
        total += subtotal

        items.append({**item, "subtotal": subtotal})

    return {
        "success": True,
        "items": items,
        "total": total,
    }


def remove_from_cart(customer_id, product_name, size, dealer_id=None):
    cart = load_cart()
    ckey = scoped_customer_key(customer_id, dealer_id)
    customer_cart = cart.get(ckey, {})

    key = f"{product_name}|{size}"

    if key not in customer_cart:
        return {"success": False, "message": "Product not found in your cart."}

    del customer_cart[key]

    if not customer_cart:
        cart.pop(ckey, None)

    save_cart(cart)

    return {"success": True, "message": "Product removed from your cart."}


def clear_cart(customer_id, dealer_id=None):
    cart = load_cart()
    ckey = scoped_customer_key(customer_id, dealer_id)

    if ckey not in cart:
        return {"success": False, "message": "Your cart is already empty."}

    del cart[ckey]
    save_cart(cart)

    return {"success": True, "message": "Your cart has been cleared."}