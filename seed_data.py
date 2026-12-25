"""Seed GreenLeaf Grocers SQLite database with realistic demo data.

Creates:
- 3 user accounts (1 admin, 2 cashiers)
- 8 suppliers
- 60 products across 8 categories (including low-stock & near-expiry items)
- 650 sales bills with ~2,000+ line items spanning the last 180 days

Usage:
    python seed_data.py           # seeds only if database is empty
    python seed_data.py --reset   # drops existing data and re-seeds cleanly
"""

from __future__ import annotations

import argparse
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from config import Config
from greenleaf.database import connect_db, init_db
from greenleaf.utils import build_invoice_number, hash_password

SUPPLIERS = [
    ("FreshFarm Produce", "+91 98450 11223", "orders@freshfarm.example", "Hoskote Agro Hub, Bengaluru"),
    ("Valley Dairy Co.", "+91 98450 22334", "supply@valleydairy.example", "Whitefield Milk Park"),
    ("GoldenCrust Bakery", "+91 98450 33445", "sales@goldencrust.example", "Indiranagar Bakehouse"),
    ("Harvest Grains Ltd.", "+91 98450 44556", "dispatch@harvestgrains.example", "Yeshwanthpur APMC Yard"),
    ("GreenSip Beverages", "+91 98450 55667", "orders@greensip.example", "Electronic City Phase 1"),
    ("CrunchCraft Snacks", "+91 98450 66778", "care@crunchcraft.example", "Peenya Industrial Estate"),
    ("SpiceRoot Naturals", "+91 98450 77889", "info@spiceroot.example", "Malleswaram Market Lane"),
    ("PureHome Essentials", "+91 98450 88990", "b2b@purehome.example", "Bommanahalli Logistics"),
]

# (sku, name, category, unit_price, stock_qty, reorder_level, unit, expiry_offset_days, supplier_idx, demand_weight)
# demand_weight: high => fast moving, very low => slow moving (30d report demo)
PRODUCT_CATALOG = [
    # Fruits & Vegetables (10)
    ("GL-101", "Organic Tomatoes", "Fruits & Vegetables", 48.0, 62, 15, "kg", 6, 0, 5.0),
    ("GL-102", "Fresh Bananas (Robusta)", "Fruits & Vegetables", 55.0, 44, 15, "dozen", 5, 0, 5.2),
    ("GL-103", "Shimla Apples", "Fruits & Vegetables", 180.0, 38, 12, "kg", 14, 0, 3.6),
    ("GL-104", "Baby Spinach Bunch", "Fruits & Vegetables", 32.0, 8, 12, "pack", 3, 0, 3.4),
    ("GL-105", "Red Onions", "Fruits & Vegetables", 42.0, 85, 20, "kg", 30, 0, 5.0),
    ("GL-106", "Farm Potatoes", "Fruits & Vegetables", 36.0, 92, 20, "kg", 40, 0, 4.8),
    ("GL-107", "English Cucumber", "Fruits & Vegetables", 50.0, 26, 10, "kg", 7, 0, 2.5),
    ("GL-108", "Hass Avocado", "Fruits & Vegetables", 220.0, 14, 8, "pcs", 9, 0, 0.25),
    ("GL-109", "Sweet Corn Pack", "Fruits & Vegetables", 45.0, 6, 10, "pack", 8, 0, 2.1),
    ("GL-110", "Exotic Dragon Fruit", "Fruits & Vegetables", 160.0, 18, 6, "pcs", 11, 0, 0.15),

    # Dairy & Eggs (8)
    ("GL-201", "Toned Fresh Milk 1L", "Dairy & Eggs", 56.0, 72, 25, "pack", 4, 1, 6.2),
    ("GL-202", "Full Cream Milk 1L", "Dairy & Eggs", 68.0, 48, 20, "pack", 4, 1, 4.8),
    ("GL-203", "Farm Brown Eggs (12s)", "Dairy & Eggs", 98.0, 34, 12, "tray", 12, 1, 4.2),
    ("GL-204", "Greek Yogurt Plain 400g", "Dairy & Eggs", 125.0, 9, 10, "cup", 10, 1, 2.2),
    ("GL-205", "Salted Butter 500g", "Dairy & Eggs", 275.0, 22, 8, "pack", 45, 1, 2.6),
    ("GL-206", "Malai Paneer 200g", "Dairy & Eggs", 95.0, 5, 12, "pack", 5, 1, 3.8),
    ("GL-207", "Cheddar Cheese Block 200g", "Dairy & Eggs", 185.0, 24, 8, "pack", 60, 1, 1.5),
    ("GL-208", "Artisan Brie Wheel 125g", "Dairy & Eggs", 340.0, 11, 5, "pack", 13, 1, 0.12),

    # Bakery (7)
    ("GL-301", "Whole Wheat Bread", "Bakery", 52.0, 28, 12, "loaf", 3, 2, 4.6),
    ("GL-302", "Multigrain Sourdough", "Bakery", 120.0, 14, 6, "loaf", 4, 2, 1.9),
    ("GL-303", "Pav Buns (6 pcs)", "Bakery", 35.0, 22, 10, "pack", 2, 2, 3.2),
    ("GL-304", "Butter Croissant (2s)", "Bakery", 90.0, 6, 8, "pack", 2, 2, 1.8),
    ("GL-305", "Garlic Breadsticks", "Bakery", 85.0, 16, 6, "pack", 10, 2, 1.4),
    ("GL-306", "Ragi Cookies 250g", "Bakery", 110.0, 26, 8, "pack", 75, 2, 1.3),
    ("GL-307", "Matcha Almond Biscotti", "Bakery", 260.0, 15, 5, "pack", 90, 2, 0.1),

    # Grains & Pulses (8)
    ("GL-401", "Basmati Rice Classic 5kg", "Grains & Pulses", 580.0, 32, 10, "bag", 280, 3, 2.4),
    ("GL-402", "Chakki Fresh Atta 5kg", "Grains & Pulses", 265.0, 40, 12, "bag", 180, 3, 3.6),
    ("GL-403", "Toor Dal Unpolished 1kg", "Grains & Pulses", 165.0, 45, 14, "pack", 240, 3, 3.1),
    ("GL-404", "Moong Dal Yellow 1kg", "Grains & Pulses", 138.0, 36, 12, "pack", 220, 3, 2.5),
    ("GL-405", "Rolled Oats 1kg", "Grains & Pulses", 195.0, 28, 10, "pack", 200, 3, 2.2),
    ("GL-406", "Organic Quinoa 500g", "Grains & Pulses", 245.0, 19, 6, "pack", 260, 3, 0.18),
    ("GL-407", "Kabuli Chana 1kg", "Grains & Pulses", 148.0, 7, 10, "pack", 230, 3, 1.8),
    ("GL-408", "Red Poha 500g", "Grains & Pulses", 68.0, 30, 10, "pack", 150, 3, 1.9),

    # Beverages (7)
    ("GL-501", "Assam Gold Tea 500g", "Beverages", 260.0, 29, 10, "pack", 290, 4, 2.6),
    ("GL-502", "Filter Coffee Blend 250g", "Beverages", 190.0, 24, 8, "pack", 210, 4, 2.3),
    ("GL-503", "Cold Pressed Orange Juice 1L", "Beverages", 155.0, 8, 10, "bottle", 7, 4, 2.1),
    ("GL-504", "Coconut Water 200ml", "Beverages", 40.0, 58, 18, "pack", 120, 4, 3.5),
    ("GL-505", "Sparkling Water 750ml", "Beverages", 65.0, 34, 12, "bottle", 300, 4, 1.6),
    ("GL-506", "Oat Milk Barista 1L", "Beverages", 240.0, 16, 6, "pack", 140, 4, 0.2),
    ("GL-507", "Green Tea Bags (25s)", "Beverages", 145.0, 27, 8, "box", 270, 4, 1.5),

    # Snacks (7)
    ("GL-601", "Roasted Almonds 250g", "Snacks", 265.0, 21, 8, "pack", 170, 5, 1.9),
    ("GL-602", "Salted Cashews 250g", "Snacks", 295.0, 18, 8, "pack", 160, 5, 1.7),
    ("GL-603", "Sea Salt Kettle Chips", "Snacks", 60.0, 48, 15, "pack", 110, 5, 3.4),
    ("GL-604", "Dark Chocolate 70% 100g", "Snacks", 150.0, 22, 8, "bar", 190, 5, 2.1),
    ("GL-605", "Peri Peri Makhana 90g", "Snacks", 115.0, 0, 10, "pack", 100, 5, 2.4),
    ("GL-606", "Peanut Butter Creamy 500g", "Snacks", 220.0, 20, 8, "jar", 185, 5, 1.8),
    ("GL-607", "Wasabi Edamame Mix 150g", "Snacks", 230.0, 19, 6, "pack", 130, 5, 0.14),

    # Spices & Oils (7)
    ("GL-701", "Cold Pressed Sunflower Oil 1L", "Spices & Oils", 185.0, 35, 12, "bottle", 260, 6, 3.0),
    ("GL-702", "Extra Virgin Olive Oil 500ml", "Spices & Oils", 540.0, 16, 6, "bottle", 320, 6, 0.9),
    ("GL-703", "Organic Turmeric Powder 200g", "Spices & Oils", 82.0, 32, 10, "pack", 300, 6, 2.0),
    ("GL-704", "Kashmiri Red Chilli 200g", "Spices & Oils", 125.0, 24, 8, "pack", 290, 6, 1.7),
    ("GL-705", "Garam Masala Jar 100g", "Spices & Oils", 98.0, 28, 8, "jar", 270, 6, 1.8),
    ("GL-706", "Rock Salt Pink 1kg", "Spices & Oils", 78.0, 30, 10, "pack", 400, 6, 1.6),
    ("GL-707", "Saffron Strands 1g", "Spices & Oils", 420.0, 9, 4, "box", 365, 6, 0.08),

    # Household (6)
    ("GL-801", "Dishwash Liquid Lemon 500ml", "Household", 128.0, 32, 10, "bottle", None, 7, 2.1),
    ("GL-802", "Laundry Detergent 2kg", "Household", 345.0, 22, 8, "pack", None, 7, 1.6),
    ("GL-803", "Kitchen Paper Towels (2 rolls)", "Household", 110.0, 4, 10, "pack", None, 7, 2.5),
    ("GL-804", "Garbage Bags Biodegradable (30s)", "Household", 95.0, 30, 10, "roll", None, 7, 2.2),
    ("GL-805", "Handwash Aloe Vera 250ml", "Household", 89.0, 26, 8, "bottle", None, 7, 1.9),
    ("GL-806", "Citrus Floor Cleaner 1L", "Household", 140.0, 0, 8, "bottle", None, 7, 1.5),
]


def seed_database(db_path: Path, reset: bool = False, seed: int = 42, num_sales: int = 650) -> None:
    rng = random.Random(seed)
    init_db(db_path)
    conn = connect_db(db_path)

    try:
        existing_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if existing_users > 0 and not reset:
            print(f"Database at {db_path} already has data. Use --reset to re-seed.")
            return

        if reset:
            conn.executescript(
                """
                DELETE FROM sale_items;
                DELETE FROM sales;
                DELETE FROM products;
                DELETE FROM suppliers;
                DELETE FROM users;
                DELETE FROM sqlite_sequence;
                """
            )
            conn.commit()

        # 1. Users
        users_seed = [
            ("admin", "Priya Nair", "admin123", "admin"),
            ("cashier", "Arjun Mehta", "cashier123", "cashier"),
            ("cashier2", "Sneha Rao", "cashier123", "cashier"),
        ]
        cashier_ids: list[int] = []
        for username, full_name, password, role in users_seed:
            cur = conn.execute(
                "INSERT INTO users (username, full_name, password_hash, role) VALUES (?, ?, ?, ?)",
                (username, full_name, hash_password(password), role),
            )
            if role == "cashier":
                cashier_ids.append(int(cur.lastrowid))
        conn.commit()

        # 2. Suppliers
        supplier_ids: list[int] = []
        for name, phone, email, address in SUPPLIERS:
            cur = conn.execute(
                "INSERT INTO suppliers (name, phone, email, address) VALUES (?, ?, ?, ?)",
                (name, phone, email, address),
            )
            supplier_ids.append(int(cur.lastrowid))
        conn.commit()

        # 3. Products
        today = date.today()
        product_records: list[dict] = []
        product_weights: list[float] = []
        for (sku, name, cat, price, stock, reorder, unit, exp_offset, sup_idx, weight) in PRODUCT_CATALOG:
            expiry_date = (
                (today + timedelta(days=exp_offset)).isoformat()
                if exp_offset is not None
                else None
            )
            cost_price = round(price * rng.uniform(0.68, 0.80), 2)
            cur = conn.execute(
                """
                INSERT INTO products
                    (sku, name, category, unit_price, cost_price, stock_qty,
                     reorder_level, unit, expiry_date, supplier_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sku, name, cat, price, cost_price, stock, reorder, unit, expiry_date, supplier_ids[sup_idx]),
            )
            product_records.append(
                {
                    "product_id": int(cur.lastrowid),
                    "price": price,
                    "weight": weight,
                }
            )
            product_weights.append(weight)
        conn.commit()

        # 4. Sales spread over 180 days (more volume on weekends & recent months)
        start_date = today - timedelta(days=179)
        day_candidates: list[date] = []
        day_weights: list[float] = []
        for offset in range(180):
            d = start_date + timedelta(days=offset)
            weekend_boost = 1.45 if d.weekday() in (5, 6) else 1.0
            growth_trend = 0.8 + 0.45 * (offset / 179.0)
            day_candidates.append(d)
            day_weights.append(weekend_boost * growth_trend)

        sale_dates = sorted(rng.choices(day_candidates, weights=day_weights, k=num_sales))
        payment_choices = ["UPI", "Cash", "Card"]
        payment_weights = [0.46, 0.34, 0.20]
        discount_choices = [0, 0, 0, 0, 5, 10, 12]

        for idx, sdate in enumerate(sale_dates, start=1):
            sale_date_str = sdate.isoformat()
            hour = rng.randint(8, 21)
            minute = rng.randint(0, 59)
            second = rng.randint(0, 59)
            sale_time_str = f"{hour:02d}:{minute:02d}:{second:02d}"
            uid = rng.choice(cashier_ids)
            payment_method = rng.choices(payment_choices, weights=payment_weights, k=1)[0]
            discount_pct = float(rng.choice(discount_choices))

            n_items = rng.choices([1, 2, 3, 4, 5, 6], weights=[12, 24, 28, 20, 11, 5], k=1)[0]
            picked_indices: set[int] = set()
            while len(picked_indices) < n_items:
                picked = rng.choices(range(len(product_records)), weights=product_weights, k=1)[0]
                picked_indices.add(picked)

            lines: list[tuple[int, int, float, float]] = []
            subtotal = 0.0
            for p_idx in picked_indices:
                prod = product_records[p_idx]
                # Keep slow-moving products rarely sold in recent 30 days
                if prod["weight"] <= 0.25 and (today - sdate).days <= 30:
                    if rng.random() > 0.12:
                        continue
                    qty = 1
                else:
                    qty = rng.choices([1, 2, 3, 4], weights=[48, 30, 15, 7], k=1)[0]
                line_total = round(prod["price"] * qty, 2)
                subtotal += line_total
                lines.append((prod["product_id"], qty, prod["price"], line_total))

            if not lines:
                fallback = product_records[0]
                qty = 1
                lt = fallback["price"]
                subtotal = lt
                lines.append((fallback["product_id"], qty, fallback["price"], lt))

            subtotal = round(subtotal, 2)
            discount_amt = round(subtotal * (discount_pct / 100.0), 2)
            total_amt = round(max(subtotal - discount_amt, 0.0), 2)
            invoice_no = build_invoice_number(idx, sale_date_str)

            cur = conn.execute(
                """
                INSERT INTO sales
                    (invoice_no, sale_date, sale_time, user_id, subtotal,
                     discount_percent, discount_amount, total_amount, payment_method)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    invoice_no,
                    sale_date_str,
                    sale_time_str,
                    uid,
                    subtotal,
                    discount_pct,
                    discount_amt,
                    total_amt,
                    payment_method,
                ),
            )
            sale_id = int(cur.lastrowid)
            conn.executemany(
                """
                INSERT INTO sale_items (sale_id, product_id, quantity, price, line_total)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(sale_id, pid, qty, price, lt) for pid, qty, price, lt in lines],
            )
        conn.commit()

        print(f"Seeded GreenLeaf Grocers database at: {db_path}")
        print(f"  Users:     {len(users_seed)}")
        print(f"  Suppliers: {len(SUPPLIERS)}")
        print(f"  Products:  {len(PRODUCT_CATALOG)}")
        print(f"  Sales:     {num_sales} bills over 180 days")
        print("  Demo login -> Admin: admin / admin123 | Cashier: cashier / cashier123")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed GreenLeaf Grocers database.")
    parser.add_argument("--reset", action="store_true", help="Clear existing data before seeding.")
    parser.add_argument("--sales", type=int, default=650, help="Number of historical sales bills.")
    args = parser.parse_args()
    seed_database(Config.DATABASE_PATH, reset=args.reset, num_sales=args.sales)


if __name__ == "__main__":
    main()
