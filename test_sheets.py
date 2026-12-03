
from tools.sheets_tool import send_order_to_sheet

test_order = {
    "order_id": "TATHVA-TEST001",
    "customer_name": "Test Customer",
    "phone": "9876543210",
    "delivery_address": {
        "house_number": "10",
        "street": "Test Road",
        "city": "Ongole",
        "state": "Andhra Pradesh",
        "pincode": "523001"
    },
    "product_name": "Test Product",
    "size": "M",
    "quantity": 1,
    "unit_price": 100,
    "total_price": 100,
    "order_date": "2026-12-02",
    "status": "Test"
}

result = send_order_to_sheet(test_order)

print("Google Sheets Test Result:")
print(result)
