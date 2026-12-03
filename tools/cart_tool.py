from datetime import datetime
import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

CART_FILE = BASE_DIR / "data" / "cart.json"
PRODUCT_FILE = BASE_DIR / "data" / "products.json"


def load_cart():
    if not CART_FILE.exists():
        return {}

    with open(CART_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_cart(cart):
    CART_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CART_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as file:
        json.dump(cart, file, indent=4)
    os.replace(tmp, CART_FILE)


def add_to_cart(customer_id, product_name, size, quantity=1):
    if not all(isinstance(x, str) and x.strip() for x in
               [customer_id, product_name, size]):
        return {"success": False, "message": "Invalid customer or product details."}

    if type(quantity) is not int or quantity < 1:
        return {"success": False, "message": "Quantity must be a positive whole number."}

    with open(PRODUCT_FILE, "r", encoding="utf-8") as file:
        products = json.load(file)

    product = next(
        (p for p in products if p["name"].lower() == product_name.strip().lower()),
        None
    )

    if not product:
        return {"success": False, "message": "Product not found."}

    available_size = next(
        (s for s in product["sizes"] if s.lower() == size.strip().lower()),
        None
    )

    if not available_size:
        return {"success": False, "message": "Selected size is unavailable."}

    cart = load_cart()
    customer_cart = cart.setdefault(customer_id, {})

    key = f"{product['name']}|{available_size}"

    current_quantity = customer_cart.get(key, {}).get("quantity", 0)
    new_quantity = current_quantity + quantity

    if new_quantity > product["stock"]:
        return {
            "success": False,
            "message": f"Only {product['stock']} items are available."
        }

    now_iso = datetime.now().isoformat()
    customer_cart[key] = {
        "product_name": product["name"],
        "size": available_size,
        "quantity": new_quantity,
        "unit_price": product["price"],
        "added_at": customer_cart.get(key, {}).get("added_at", now_iso),
        "updated_at": now_iso,
    }

    save_cart(cart)

    return {
        "success": True,
        "message": f"{product['name']} added to your cart successfully."
    }


def view_cart(customer_id):
    cart = load_cart()
    customer_cart = cart.get(customer_id, {})

    if not customer_cart:
        return {"success": True, "message": "Your cart is empty.", "items": [], "total": 0}

    items = []
    total = 0

    for item in customer_cart.values():
        subtotal = item["unit_price"] * item["quantity"]
        total += subtotal

        items.append({
            **item,
            "subtotal": subtotal
        })

    return {
        "success": True,
        "items": items,
        "total": total
    }


def remove_from_cart(customer_id, product_name, size):
    cart = load_cart()
    customer_cart = cart.get(customer_id, {})

    key = f"{product_name}|{size}"

    if key not in customer_cart:
        return {"success": False, "message": "Product not found in your cart."}

    del customer_cart[key]

    if not customer_cart:
        cart.pop(customer_id, None)

    save_cart(cart)

    return {"success": True, "message": "Product removed from your cart."}


def clear_cart(customer_id):
    cart = load_cart()

    if customer_id not in cart:
        return {"success": False, "message": "Your cart is already empty."}

    del cart[customer_id]
    save_cart(cart)

    return {"success": True, "message": "Your cart has been cleared."}