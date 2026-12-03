
from tools.customer_memory import (
    save_customer_preference,
    get_customer_memory
)

customer_id = "CUSTOMER001"

preferences = {
    "preferred_colour": "Pink",
    "preferred_size": "M",
    "preferred_style": "Anarkali"
}

for key, value in preferences.items():
    result = save_customer_preference(
        customer_id,
        key,
        value
    )
    print(result)

print("\nAll Customer Preferences:")
print(get_customer_memory(customer_id))
