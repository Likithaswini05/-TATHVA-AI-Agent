
from tools.wishlist_tool import (
    add_to_wishlist,
    view_wishlist,
    remove_from_wishlist,
    clear_wishlist
)

customer_id = "TEST_CUSTOMER001"

print("\n--- ADD TO WISHLIST ---")
print(add_to_wishlist(
    customer_id,
    "Designer Silk Saree"
))

print("\n--- VIEW WISHLIST ---")
print(view_wishlist(customer_id))

print("\n--- REMOVE FROM WISHLIST ---")
print(remove_from_wishlist(
    customer_id,
    "Designer Silk Saree"
))

print("\n--- VIEW AFTER REMOVAL ---")
print(view_wishlist(customer_id))

print("\n--- ADD TWO PRODUCTS ---")
print(add_to_wishlist(
    customer_id,
    "Anarkali Dress"
))
print(add_to_wishlist(
    customer_id,
    "Designer Kurti"
))

print("\n--- CLEAR WISHLIST ---")
print(clear_wishlist(customer_id))

print("\n--- FINAL WISHLIST ---")
print(view_wishlist(customer_id))
