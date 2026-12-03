
from tools.favourites_tool import (
    add_to_favourites,
    view_favourites,
    remove_from_favourites,
    clear_favourites
)

customer_id = "TEST_CUSTOMER001"

print("\n1. ADD TO FAVOURITES")
print(add_to_favourites(customer_id, "Designer Silk Saree"))

print("\n2. VIEW FAVOURITES")
print(view_favourites(customer_id))

print("\n3. REMOVE FROM FAVOURITES")
print(remove_from_favourites(customer_id, "Designer Silk Saree"))

print("\n4. VIEW AFTER REMOVE")
print(view_favourites(customer_id))

print("\n5. ADD TWO PRODUCTS")
print(add_to_favourites(customer_id, "Anarkali Dress"))
print(add_to_favourites(customer_id, "Designer Kurti"))

print("\n6. CLEAR FAVOURITES")
print(clear_favourites(customer_id))

print("\n7. FINAL CHECK")
print(view_favourites(customer_id))
