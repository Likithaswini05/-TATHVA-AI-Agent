
import json
import csv
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ORDER_FILE = BASE_DIR / "data" / "orders.json"
EXPORT_FILE = BASE_DIR / "data" / "TATHVA_Orders.csv"


def export_orders():
    if not ORDER_FILE.exists():
        print("No orders file found.")
        return

    with open(ORDER_FILE, "r", encoding="utf-8") as file:
        orders = json.load(file)

    columns = [
        "order_id",
        "customer_name",
        "phone",
        "house_number",
        "street",
        "city",
        "state",
        "pincode",
        "product_name",
        "size",
        "quantity",
        "unit_price",
        "total_price",
        "order_date",
        "status"
    ]

    with open(EXPORT_FILE, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()

        for order in orders:
            address = order.get("delivery_address", {})

            row = {
                **order,
                "house_number": address.get("house_number", ""),
                "street": address.get("street", ""),
                "city": address.get("city", ""),
                "state": address.get("state", ""),
                "pincode": address.get("pincode", "")
            }

            writer.writerow({
                column: row.get(column, "")
                for column in columns
            })

    print("Orders exported successfully!")
    print(f"File location: {EXPORT_FILE}")


if __name__ == "__main__":
    export_orders()
