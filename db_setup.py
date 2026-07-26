"""
db_setup.py
------------
Creates and seeds a sample e-commerce SQLite database (sample.db) used to
demo the Text-to-SQL Query Assistant.

Schema:
    customers(customer_id, name, email, city, signup_date)
    products(product_id, name, category, price)
    orders(order_id, customer_id, order_date, status)
    order_items(order_item_id, order_id, product_id, quantity, unit_price)

Run directly to (re)build the database:
    python db_setup.py
"""

import sqlite3
import random
from datetime import date, timedelta

DB_PATH = "sample.db"

CITIES = ["Pune", "Mumbai", "Bengaluru", "Delhi", "Hyderabad", "Chennai", "Kolkata", "Ahmedabad"]

CATEGORIES = {
    "Electronics": ["Wireless Earbuds", "Bluetooth Speaker", "Smartwatch", "Laptop Stand", "USB-C Hub"],
    "Home & Kitchen": ["Air Fryer", "Ceramic Mug Set", "LED Desk Lamp", "Non-Stick Pan", "Water Bottle"],
    "Apparel": ["Cotton T-Shirt", "Running Shoes", "Denim Jacket", "Wool Sweater", "Formal Shirt"],
    "Books": ["Data Science Handbook", "Sci-Fi Novel", "Cookbook", "Self-Help Guide", "History of India"],
    "Sports": ["Yoga Mat", "Dumbbell Set", "Cricket Bat", "Football", "Resistance Bands"],
}

FIRST_NAMES = ["Aarav", "Vivaan", "Aditi", "Diya", "Kabir", "Meera", "Rohan", "Sujal", "Ananya",
               "Ishaan", "Priya", "Karan", "Neha", "Arjun", "Riya", "Sameer", "Tanya", "Yash"]
LAST_NAMES = ["Sharma", "Verma", "Patel", "Iyer", "Reddy", "Nair", "Bhavsar", "Kulkarni",
              "Mehta", "Gupta", "Joshi", "Das", "Rao", "Chopra"]

STATUSES = ["Completed", "Completed", "Completed", "Completed", "Pending", "Cancelled"]

random.seed(42)


def build_database():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.executescript(
        """
        DROP TABLE IF EXISTS order_items;
        DROP TABLE IF EXISTS orders;
        DROP TABLE IF EXISTS products;
        DROP TABLE IF EXISTS customers;

        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY,
            name        TEXT NOT NULL,
            email       TEXT NOT NULL,
            city        TEXT NOT NULL,
            signup_date TEXT NOT NULL
        );

        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY,
            name       TEXT NOT NULL,
            category   TEXT NOT NULL,
            price      REAL NOT NULL
        );

        CREATE TABLE orders (
            order_id    INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL,
            order_date  TEXT NOT NULL,
            status      TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
        );

        CREATE TABLE order_items (
            order_item_id INTEGER PRIMARY KEY,
            order_id      INTEGER NOT NULL,
            product_id    INTEGER NOT NULL,
            quantity      INTEGER NOT NULL,
            unit_price    REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id),
            FOREIGN KEY (product_id) REFERENCES products(product_id)
        );
        """
    )

    # ---- customers ----
    start = date(2023, 1, 1)
    customers = []
    for i in range(1, 121):
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        email = name.lower().replace(" ", ".") + f"{i}@example.com"
        city = random.choice(CITIES)
        signup = start + timedelta(days=random.randint(0, 900))
        customers.append((i, name, email, city, signup.isoformat()))
    cur.executemany("INSERT INTO customers VALUES (?,?,?,?,?)", customers)

    # ---- products ----
    products = []
    pid = 1
    for category, items in CATEGORIES.items():
        for item in items:
            price = round(random.uniform(199, 4999), 2)
            products.append((pid, item, category, price))
            pid += 1
    cur.executemany("INSERT INTO products VALUES (?,?,?,?)", products)

    # ---- orders + order_items ----
    orders = []
    order_items = []
    oid = 1
    item_id = 1
    for _ in range(500):
        cust_id = random.randint(1, 120)
        order_date = start + timedelta(days=random.randint(0, 950))
        status = random.choice(STATUSES)
        orders.append((oid, cust_id, order_date.isoformat(), status))

        for _ in range(random.randint(1, 4)):
            prod = random.choice(products)
            qty = random.randint(1, 3)
            order_items.append((item_id, oid, prod[0], qty, prod[3]))
            item_id += 1
        oid += 1

    cur.executemany("INSERT INTO orders VALUES (?,?,?,?)", orders)
    cur.executemany("INSERT INTO order_items VALUES (?,?,?,?,?)", order_items)

    conn.commit()
    conn.close()
    print(f"Sample database built at {DB_PATH}")
    print(f"  customers:   {len(customers)}")
    print(f"  products:    {len(products)}")
    print(f"  orders:      {len(orders)}")
    print(f"  order_items: {len(order_items)}")


if __name__ == "__main__":
    build_database()
