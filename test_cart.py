from tools.cart_tool import (
    add_to_cart,
    view_cart,
    remove_from_cart,
    clear_cart
)

customer_id = "TEST_CUSTOMER001"

print("\n--- ADD TO CART ---")
print(add_to_cart(
    customer_id,
    "Designer Silk Saree",
    "Free Size",
    1
))

print("\n--- VIEW CART ---")
print(view_cart(customer_id))

print("\n--- REMOVE FROM CART ---")
print(remove_from_cart(
    customer_id,
    "Designer Silk Saree",
    "Free Size"
))

print("\n--- VIEW CART AFTER REMOVAL ---")
print(view_cart(customer_id))