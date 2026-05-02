"""
Demo SQLite database for the Text-to-SQL helper.
Creates a small e-commerce schema with realistic sample data.
"""
import os
from sqlalchemy import create_engine, text

DB_PATH = os.path.join(os.path.dirname(__file__), "demo.db")
DB_URL = f"sqlite:///{DB_PATH}"


def get_engine():
    return create_engine(DB_URL)


def get_db_schema(engine):
    """Return a structured dict of all tables, columns, and sample rows."""
    schema = {}
    with engine.connect() as conn:
        tables = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        ).fetchall()
        for (table_name,) in tables:
            cols = conn.execute(text(f"PRAGMA table_info('{table_name}')")).fetchall()
            columns = [
                {"name": c[1], "type": c[2], "nullable": not c[3], "pk": bool(c[5])}
                for c in cols
            ]
            sample = conn.execute(text(f"SELECT * FROM {table_name} LIMIT 3")).fetchall()
            col_names = [c[1] for c in cols]
            sample_rows = [dict(zip(col_names, row)) for row in sample]
            row_count = conn.execute(
                text(f"SELECT COUNT(*) FROM {table_name}")
            ).scalar()
            schema[table_name] = {
                "columns": columns,
                "sample_rows": sample_rows,
                "row_count": row_count,
            }
    return schema


def init_database():
    """Create tables and seed with demo data."""
    engine = get_engine()
    with engine.connect() as conn:
        # -- Customers
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                city TEXT,
                country TEXT,
                joined_date TEXT
            )
        """))
        # -- Products
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT,
                price REAL NOT NULL,
                stock INTEGER DEFAULT 0
            )
        """))
        # -- Orders
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                order_date TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                total REAL,
                FOREIGN KEY (customer_id) REFERENCES customers(id)
            )
        """))
        # -- Order Items
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (product_id) REFERENCES products(id)
            )
        """))

        # Check if already seeded
        count = conn.execute(text("SELECT COUNT(*) FROM customers")).scalar()
        if count > 0:
            conn.commit()
            return engine

        # -- Seed Customers
        customers = [
            ("Lina Al-Rashid", "lina@example.com", "Dubai", "UAE", "2024-01-15"),
            ("Omar Khaled", "omar@example.com", "Riyadh", "Saudi Arabia", "2024-02-20"),
            ("Sara Tanaka", "sara@example.com", "Tokyo", "Japan", "2024-03-10"),
            ("Alex Novak", "alex@example.com", "Prague", "Czech Republic", "2024-04-05"),
            ("Fatima Hassan", "fatima@example.com", "Cairo", "Egypt", "2024-05-12"),
            ("James O'Brien", "james@example.com", "Dublin", "Ireland", "2024-06-18"),
            ("Yuki Mori", "yuki@example.com", "Osaka", "Japan", "2024-07-22"),
            ("Carlos Vega", "carlos@example.com", "Madrid", "Spain", "2024-08-01"),
            ("Noor Abbasi", "noor@example.com", "Lahore", "Pakistan", "2024-09-14"),
            ("Emily Chen", "emily@example.com", "Vancouver", "Canada", "2024-10-30"),
        ]
        for c in customers:
            conn.execute(
                text("INSERT INTO customers (name, email, city, country, joined_date) VALUES (:n,:e,:ci,:co,:d)"),
                {"n": c[0], "e": c[1], "ci": c[2], "co": c[3], "d": c[4]},
            )

        # -- Seed Products
        products = [
            ("Wireless Earbuds Pro", "Electronics", 79.99, 150),
            ("Organic Matcha Powder", "Food & Drink", 24.50, 300),
            ("Mechanical Keyboard", "Electronics", 129.99, 80),
            ("Leather Notebook A5", "Stationery", 18.00, 200),
            ("Smart Water Bottle", "Lifestyle", 34.99, 120),
            ("USB-C Hub 7-in-1", "Electronics", 49.99, 95),
            ("Bamboo Desk Organizer", "Home", 27.50, 60),
            ("Cold Brew Coffee Kit", "Food & Drink", 42.00, 110),
            ("Noise-Cancel Headphones", "Electronics", 199.99, 45),
            ("Minimalist Backpack", "Lifestyle", 89.99, 70),
            ("Ceramic Pour-Over Set", "Food & Drink", 36.00, 85),
            ("Ergonomic Mouse", "Electronics", 59.99, 130),
        ]
        for p in products:
            conn.execute(
                text("INSERT INTO products (name, category, price, stock) VALUES (:n,:c,:p,:s)"),
                {"n": p[0], "c": p[1], "p": p[2], "s": p[3]},
            )

        # -- Seed Orders
        orders = [
            (1, "2024-11-01", "delivered", 159.98),
            (2, "2024-11-03", "delivered", 129.99),
            (3, "2024-11-05", "shipped", 103.49),
            (1, "2024-11-08", "delivered", 89.99),
            (4, "2024-11-10", "processing", 199.99),
            (5, "2024-11-12", "delivered", 67.50),
            (6, "2024-11-15", "shipped", 234.98),
            (7, "2024-11-18", "delivered", 42.00),
            (3, "2024-11-20", "delivered", 149.98),
            (8, "2024-11-22", "processing", 79.99),
            (9, "2024-11-25", "delivered", 84.49),
            (10, "2024-11-28", "shipped", 269.98),
            (2, "2024-12-01", "pending", 59.99),
            (5, "2024-12-03", "delivered", 129.99),
            (1, "2024-12-05", "processing", 36.00),
        ]
        for o in orders:
            conn.execute(
                text("INSERT INTO orders (customer_id, order_date, status, total) VALUES (:c,:d,:s,:t)"),
                {"c": o[0], "d": o[1], "s": o[2], "t": o[3]},
            )

        # -- Seed Order Items
        items = [
            (1, 1, 2, 79.99), (2, 3, 1, 129.99), (3, 2, 1, 24.50),
            (3, 1, 1, 79.99), (4, 10, 1, 89.99), (5, 4, 1, 199.99),
            (6, 4, 1, 18.00), (6, 6, 1, 49.99), (7, 9, 1, 199.99),
            (7, 5, 1, 34.99), (8, 8, 1, 42.00), (9, 3, 1, 129.99),
            (9, 4, 1, 18.00), (9, 12, 1, 59.99), (10, 1, 1, 79.99),
            (11, 5, 1, 34.99), (11, 6, 1, 49.99), (12, 9, 1, 199.99),
            (12, 10, 1, 89.99), (13, 12, 1, 59.99), (14, 3, 1, 129.99),
            (15, 11, 1, 36.00),
        ]
        for it in items:
            conn.execute(
                text("INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (:o,:p,:q,:u)"),
                {"o": it[0], "p": it[1], "q": it[2], "u": it[3]},
            )

        conn.commit()
    return engine


if __name__ == "__main__":
    init_database()
    print("✓ Demo database created and seeded.")
