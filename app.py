
import os
import json
from dotenv import load_dotenv
from openai import OpenAI

from tools.product_tool import search_products
from tools.order_tool import save_order

from tools.customer_memory import (
    save_customer_preference,
    get_customer_memory
)

from tools.cart_tool import (
    add_to_cart,
    view_cart,
    remove_from_cart,
    clear_cart
)

from tools.wishlist_tool import (
    add_to_wishlist,
    view_wishlist,
    remove_from_wishlist,
    clear_wishlist
)

from tools.favourites_tool import (
    add_to_favourites,
    view_favourites,
    remove_from_favourites,
    clear_favourites
)


# -----------------------------------------
# 1. GROQ CONFIGURATION
# -----------------------------------------

load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")

if not API_KEY:
    raise ValueError("GROQ_API_KEY not found in .env file.")

client = OpenAI(
    api_key=API_KEY,
    base_url="https://api.groq.com/openai/v1"
)

MODEL = "openai/gpt-oss-120b"


# -----------------------------------------
# 2. CONVERSATION AND ORDER STATE
# -----------------------------------------

messages = []
pending_order = None


# -----------------------------------------
# 3. SYSTEM PROMPT
# -----------------------------------------

SYSTEM_PROMPT = """
You are TATHVA, an AI Fashion Business Assistant
for a women's designer clothing business.

You help customers discover products, manage shopping
activities, remember preferences and place orders.

GENERAL RULES:

- Be friendly, polite and professional.
- Understand natural English and simple conversational language.
- Give clear and accurate product information.
- Never invent products, prices, stock or order confirmations.
- Use the available tools whenever required.
- Ask for missing information before calling a tool.
- Do not expose API keys or internal system details.

PRODUCT SEARCH:

- Use search_products when customers ask about products.
- Ask for a keyword if the request is unclear.
- Display product names, prices, categories, sizes and available stock
  when that information is returned by the tool.

CUSTOMER MEMORY:

- Use save_customer_preference to remember customer preferences.
- Use get_customer_memory to retrieve saved preferences.
- Ask for the customer's mobile number before saving preferences.
- Use the mobile number as customer_id.
- Never claim a preference was saved unless the tool confirms success.

SHOPPING CART:

- Use add_to_cart to add products.
- Use view_cart to show cart items.
- Use remove_from_cart to remove a product.
- Use clear_cart to clear the entire cart.
- Ask for customer mobile number, product name and size where required.
- Ask for quantity when it is not clear; default quantity can be 1.
- Use the mobile number as customer_id.
- Never claim an operation succeeded unless the tool confirms it.

WISHLIST:

- Use add_to_wishlist to add a product.
- Use view_wishlist to show saved products.
- Use remove_from_wishlist to remove a product.
- Use clear_wishlist to clear the wishlist.
- Ask for customer mobile number before using wishlist tools.
- Use the mobile number as customer_id.
- Never claim an operation succeeded unless the tool confirms it.

FAVOURITES:

- Use add_to_favourites to add a product.
- Use view_favourites to show favourite products.
- Use remove_from_favourites to remove a product.
- Use clear_favourites to clear all favourites.
- Ask for customer mobile number before using favourites tools.
- Use the mobile number as customer_id.
- Never claim an operation succeeded unless the tool confirms it.

ORDER PLACEMENT:

- Use save_order only to prepare an order summary.
- Collect all required details before preparing an order:
  customer_name, phone, house_number, street, city, state,
  pincode, product_name, size and quantity.
- Ask for missing details one at a time.
- Show the customer the complete order summary.
- Clearly ask the customer to type CONFIRM ORDER to place the order.
- Do not say an order is placed before the customer confirms.
- Do not call save_order directly to place an order.
- Actual order saving happens only after the customer types CONFIRM ORDER.
- If the customer wants to cancel, tell them to type CANCEL ORDER.

IMPORTANT:

- Use the exact customer mobile number as customer_id.
- Do not invent customer details.
- Do not make false claims about SMS or WhatsApp notifications.
- Be transparent about tool errors.
"""


# -----------------------------------------
# 4. TOOL DEFINITION HELPER
# -----------------------------------------

def make_tool(name, description, properties, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False
            }
        }
    }


STRING = {"type": "string"}
INTEGER = {"type": "integer"}


# -----------------------------------------
# 5. AI TOOLS
# -----------------------------------------

tools = [

    make_tool(
        "search_products",
        "Search the clothing product catalogue using a keyword.",
        {
            "keyword": STRING
        },
        ["keyword"]
    ),

    make_tool(
        "save_order",
        "Prepare an order summary. This does not place the order.",
        {
            "customer_name": STRING,
            "phone": STRING,
            "house_number": STRING,
            "street": STRING,
            "city": STRING,
            "state": STRING,
            "pincode": STRING,
            "product_name": STRING,
            "size": STRING,
            "quantity": INTEGER
        },
        [
            "customer_name",
            "phone",
            "house_number",
            "street",
            "city",
            "state",
            "pincode",
            "product_name",
            "size",
            "quantity"
        ]
    ),

    make_tool(
        "save_customer_preference",
        "Save a customer's fashion preference.",
        {
            "customer_id": STRING,
            "preference": STRING,
            "value": STRING
        },
        ["customer_id", "preference", "value"]
    ),

    make_tool(
        "get_customer_memory",
        "Retrieve a customer's saved preferences.",
        {
            "customer_id": STRING
        },
        ["customer_id"]
    ),

    make_tool(
        "add_to_cart",
        "Add a clothing product to the customer's cart.",
        {
            "customer_id": STRING,
            "product_name": STRING,
            "size": STRING,
            "quantity": INTEGER
        },
        ["customer_id", "product_name", "size", "quantity"]
    ),

    make_tool(
        "view_cart",
        "View all products in the customer's shopping cart.",
        {
            "customer_id": STRING
        },
        ["customer_id"]
    ),

    make_tool(
        "remove_from_cart",
        "Remove a product and size from the customer's cart.",
        {
            "customer_id": STRING,
            "product_name": STRING,
            "size": STRING
        },
        ["customer_id", "product_name", "size"]
    ),

    make_tool(
        "clear_cart",
        "Remove all products from the customer's cart.",
        {
            "customer_id": STRING
        },
        ["customer_id"]
    ),

    make_tool(
        "add_to_wishlist",
        "Add a product to the customer's wishlist.",
        {
            "customer_id": STRING,
            "product_name": STRING
        },
        ["customer_id", "product_name"]
    ),

    make_tool(
        "view_wishlist",
        "View the customer's wishlist.",
        {
            "customer_id": STRING
        },
        ["customer_id"]
    ),

    make_tool(
        "remove_from_wishlist",
        "Remove a product from the customer's wishlist.",
        {
            "customer_id": STRING,
            "product_name": STRING
        },
        ["customer_id", "product_name"]
    ),

    make_tool(
        "clear_wishlist",
        "Clear the customer's entire wishlist.",
        {
            "customer_id": STRING
        },
        ["customer_id"]
    ),

    make_tool(
        "add_to_favourites",
        "Add a product to the customer's favourites.",
        {
            "customer_id": STRING,
            "product_name": STRING
        },
        ["customer_id", "product_name"]
    ),

    make_tool(
        "view_favourites",
        "View all products in the customer's favourites.",
        {
            "customer_id": STRING
        },
        ["customer_id"]
    ),

    make_tool(
        "remove_from_favourites",
        "Remove a product from the customer's favourites.",
        {
            "customer_id": STRING,
            "product_name": STRING
        },
        ["customer_id", "product_name"]
    ),

    make_tool(
        "clear_favourites",
        "Clear all products from the customer's favourites.",
        {
            "customer_id": STRING
        },
        ["customer_id"]
    )
]


# -----------------------------------------
# 6. ORDER PREPARATION
# -----------------------------------------

def prepare_order(arguments):
    global pending_order

    required_fields = [
        "customer_name",
        "phone",
        "house_number",
        "street",
        "city",
        "state",
        "pincode",
        "product_name",
        "size",
        "quantity"
    ]

    missing_fields = [
        field for field in required_fields
        if field not in arguments or arguments[field] in ("", None)
    ]

    if missing_fields:
        return {
            "success": False,
            "message": "Missing order details: "
                       + ", ".join(missing_fields)
        }

    pending_order = {
        field: arguments[field]
        for field in required_fields
    }

    return {
        "success": True,
        "message": "Order details prepared successfully. "
                   "Please review the summary and type CONFIRM ORDER "
                   "to place the order.",
        "order_summary": pending_order
    }


# -----------------------------------------
# 7. TOOL EXECUTION
# -----------------------------------------

def execute_tool(name, arguments):
    if name == "search_products":
        return search_products(**arguments)

    if name == "save_order":
        return prepare_order(arguments)

    if name == "save_customer_preference":
        return save_customer_preference(**arguments)

    if name == "get_customer_memory":
        return get_customer_memory(**arguments)

    if name == "add_to_cart":
        return add_to_cart(**arguments)

    if name == "view_cart":
        return view_cart(**arguments)

    if name == "remove_from_cart":
        return remove_from_cart(**arguments)

    if name == "clear_cart":
        return clear_cart(**arguments)

    if name == "add_to_wishlist":
        return add_to_wishlist(**arguments)

    if name == "view_wishlist":
        return view_wishlist(**arguments)

    if name == "remove_from_wishlist":
        return remove_from_wishlist(**arguments)

    if name == "clear_wishlist":
        return clear_wishlist(**arguments)

    if name == "add_to_favourites":
        return add_to_favourites(**arguments)

    if name == "view_favourites":
        return view_favourites(**arguments)

    if name == "remove_from_favourites":
        return remove_from_favourites(**arguments)

    if name == "clear_favourites":
        return clear_favourites(**arguments)

    return {
        "success": False,
        "message": f"Unknown tool: {name}"
    }


# -----------------------------------------
# 8. AI AGENT
# -----------------------------------------

def run_agent(user_input):
    global messages

    if not messages:
        messages.append({
            "role": "system",
            "content": SYSTEM_PROMPT
        })

    messages.append({
        "role": "user",
        "content": user_input
    })

    for _ in range(8):

        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            temperature=0.3
        )

        assistant_message = response.choices[0].message

        messages.append(
            assistant_message.model_dump(exclude_none=True)
        )

        if not assistant_message.tool_calls:
            return assistant_message.content or "How can I help you?"

        for tool_call in assistant_message.tool_calls:

            tool_name = tool_call.function.name

            try:
                arguments = json.loads(
                    tool_call.function.arguments
                )

                result = execute_tool(tool_name, arguments)

            except Exception as error:
                result = {
                    "success": False,
                    "message": f"Tool execution error: {str(error)}"
                }

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(
                    result,
                    ensure_ascii=False,
                    default=str
                )
            })

    return "I could not complete that request. Please try again."


# -----------------------------------------
# 9. CONFIRM ORDER
# -----------------------------------------

def confirm_pending_order():
    global pending_order

    if not pending_order:
        print("\nTATHVA: No pending order found.")
        return

    try:
        result = save_order(
            **pending_order,
            customer_confirmed=True
        )

        print("\nTATHVA:", result)

        if isinstance(result, dict) and (result.get("order_id") or result.get("success")):
            pending_order = None
            sync = result.get("sheets_sync")
            if isinstance(sync, dict) and sync.get("success") is False:
                print(
                    "Note: Order saved locally, but Google Sheets sync failed:",
                    sync.get("message", "Unknown error"),
                )

    except Exception as error:
        print("\nTATHVA: Order could not be saved.")
        print("Error:", error)


# -----------------------------------------
# 10. MAIN CHAT LOOP
# -----------------------------------------

def main():
    global pending_order

    print("\n======================================")
    print("   WELCOME TO TATHVA AI ASSISTANT")
    print("   Your Personal Fashion Assistant")
    print("======================================")

    print("\nType 'exit' to close TATHVA.")
    print("Type 'CONFIRM ORDER' to confirm an order.")
    print("Type 'CANCEL ORDER' to cancel a pending order.")

    while True:

        user_input = input("\nYou: ").strip()

        if not user_input:
            continue

        if user_input.lower() in ["exit", "quit", "bye"]:
            print("\nTATHVA: Thank you for visiting TATHVA!")
            break

        if user_input.upper() == "CONFIRM ORDER":
            confirm_pending_order()
            continue

        if user_input.upper() == "CANCEL ORDER":
            if pending_order:
                pending_order = None
                print("\nTATHVA: Your pending order has been cancelled.")
            else:
                print("\nTATHVA: No pending order to cancel.")
            continue

        # A new request cancels the previous pending order.
        if pending_order:
            pending_order = None

        try:
            response = run_agent(user_input)
            print("\nTATHVA:", response)

        except Exception as error:
            print("\nTATHVA: Something went wrong.")
            print("Error:", error)


# -----------------------------------------
# 11. START APPLICATION
# -----------------------------------------

if __name__ == "__main__":
    main()
