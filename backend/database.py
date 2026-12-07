"""SQLite database initialization and seeding for Smart Canteen."""

import hashlib
import hmac
import os
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "canteen.db"

# Exact 36 items matching ml/datasets/daily_item_sales.csv (Chicken Biryani excluded)
INITIAL_MENU = [
    ("Black Tea", "beverages", 10, 1, 2),
    ("Buttermilk", "beverages", 15, 1, 2),
    ("Cold Coffee", "beverages", 35, 1, 4),
    ("Filter Coffee", "beverages", 15, 1, 2),
    ("Fresh Lime Juice", "beverages", 20, 1, 3),
    ("Masala Tea", "beverages", 12, 1, 2),
    ("Mosambi Juice", "beverages", 25, 1, 3),
    ("Watermelon Juice", "beverages", 25, 1, 3),
    ("Bread Omelette", "breakfast", 30, 0, 5),
    ("Idli Sambar (2 pcs)", "breakfast", 25, 1, 4),
    ("Masala Dosa", "breakfast", 35, 1, 6),
    ("Plain Dosa", "breakfast", 25, 1, 5),
    ("Poori Bhaji", "breakfast", 30, 1, 6),
    ("Upma", "breakfast", 20, 1, 5),
    ("Vada (2 pcs)", "breakfast", 20, 1, 4),
    ("Butterscotch Cup", "ice-cream", 25, 1, 1),
    ("Chocolate Cup", "ice-cream", 25, 1, 1),
    ("Gulab Jamun (2 pcs)", "ice-cream", 20, 1, 1),
    ("Kulfi Stick", "ice-cream", 20, 1, 1),
    ("Vanilla Cup", "ice-cream", 20, 1, 1),
    ("Chapati with Curry (2 pcs)", "lunch", 35, 1, 5),
    ("Curd Rice", "lunch", 30, 1, 3),
    ("Rajma Rice", "lunch", 40, 1, 5),
    ("Veg Biryani", "lunch", 50, 1, 8),
    ("Veg Meals (Full)", "lunch", 55, 1, 3),
    ("Chapati Roll", "lunch", 30, 1, 5),
    ("Egg Bhurji with Chapati", "lunch", 40, 0, 6),
    ("Fried Rice", "lunch", 45, 1, 7),
    ("Noodles", "lunch", 45, 1, 7),
    ("Chicken Roll", "snacks", 45, 0, 6),
    ("Chilli Bajji (4 pcs)", "snacks", 25, 1, 5),
    ("Maggi Noodles", "snacks", 30, 1, 6),
    ("Onion Pakoda", "snacks", 25, 1, 5),
    ("Samosa (2 pcs)", "snacks", 20, 1, 2),
    ("Veg Puff", "snacks", 20, 1, 2),
    ("Veg Sandwich", "snacks", 30, 1, 4),
]


def hash_password(password: str) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 and a random salt."""
    salt = os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against its stored salted hash."""
    try:
        salt, digest = stored_hash.split("$", 1)
    except ValueError:
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(check, digest)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """Create tables and seed menu catalog and demo login accounts (no fake orders)."""
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                campus_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('student', 'staff', 'manager')),
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS menu_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_name TEXT UNIQUE NOT NULL,
                category_slug TEXT NOT NULL,
                price REAL NOT NULL,
                is_veg INTEGER NOT NULL DEFAULT 1,
                prep_time INTEGER NOT NULL,
                available INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token_number TEXT UNIQUE NOT NULL,
                user_id INTEGER NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Placed', 'Preparing', 'Ready for Pickup', 'Collected', 'Cancelled')),
                total_amount REAL NOT NULL,
                payment_method TEXT NOT NULL,
                payment_status TEXT NOT NULL,
                payment_reference TEXT NOT NULL DEFAULT '',
                pickup_slot TEXT NOT NULL,
                predicted_wait_minutes REAL NOT NULL,
                orders_ahead_at_order INTEGER NOT NULL,
                ml_model_used TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY(user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                menu_item_id INTEGER NOT NULL,
                item_name TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                prep_time INTEGER NOT NULL,
                FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE,
                FOREIGN KEY(menu_item_id) REFERENCES menu_items(id)
            );
            """
        )

        # Safe column migration for existing canteen.db
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(orders)").fetchall()]
        if "payment_reference" not in cols:
            conn.execute("ALTER TABLE orders ADD COLUMN payment_reference TEXT NOT NULL DEFAULT ''")

        existing_menu = conn.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0]
        if existing_menu == 0:
            conn.executemany(
                "INSERT INTO menu_items (item_name, category_slug, price, is_veg, prep_time) VALUES (?, ?, ?, ?, ?)",
                INITIAL_MENU,
            )
        else:
            conn.execute("UPDATE menu_items SET category_slug = 'lunch' WHERE category_slug = 'night'")

        demo_users = [
            ("Aarav Student", "student@campus.edu", "1RV22CS001", "student", hash_password("student123")),
            ("Canteen Staff", "staff@canteen.com", "9876543210", "staff", hash_password("staff123")),
            ("Canteen Manager", "manager@canteen.com", "9876543211", "manager", hash_password("manager123")),
        ]
        for full_name, email, campus_id, role, pw_hash in demo_users:
            conn.execute(
                "INSERT OR IGNORE INTO users (full_name, email, campus_id, role, password_hash) VALUES (?, ?, ?, ?, ?)",
                (full_name, email.lower(), campus_id, role, pw_hash),
            )

        conn.commit()
    finally:
        conn.close()
