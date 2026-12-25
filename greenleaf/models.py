"""Data access layer (CRUD & transactional billing) for GreenLeaf Grocers."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from typing import Any

from greenleaf.utils import (
    VALID_PAYMENT_METHODS,
    VALID_ROLES,
    ValidationError,
    build_invoice_number,
    days_until,
    hash_password,
    validate_discount,
    verify_password,
)


def _rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

class UserModel:
    @staticmethod
    def get_by_id(db: sqlite3.Connection, user_id: int) -> dict[str, Any] | None:
        row = db.execute(
            "SELECT user_id, username, full_name, role, created_at FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_username(db: sqlite3.Connection, username: str) -> dict[str, Any] | None:
        row = db.execute(
            "SELECT user_id, username, full_name, password_hash, role, created_at "
            "FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_all(db: sqlite3.Connection) -> list[dict[str, Any]]:
        rows = db.execute(
            "SELECT user_id, username, full_name, role, created_at FROM users ORDER BY role, username"
        ).fetchall()
        return _rows_to_dicts(rows)

    @staticmethod
    def create(
        db: sqlite3.Connection,
        username: str,
        password: str,
        role: str,
        full_name: str = "",
    ) -> int:
        uname = (username or "").strip()
        if not uname or len(uname) < 3:
            raise ValidationError("Username must be at least 3 characters long.")
        if role not in VALID_ROLES:
            raise ValidationError(f"Role must be one of: {', '.join(VALID_ROLES)}.")
        pw_hash = hash_password(password)
        try:
            cur = db.execute(
                "INSERT INTO users (username, full_name, password_hash, role) VALUES (?, ?, ?, ?)",
                (uname, (full_name or uname).strip(), pw_hash, role),
            )
            db.commit()
            return int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Username '{uname}' is already taken.") from exc

    @staticmethod
    def authenticate(db: sqlite3.Connection, username: str, password: str) -> dict[str, Any] | None:
        user = UserModel.get_by_username(db, username)
        if not user or not verify_password(user["password_hash"], password):
            return None
        user.pop("password_hash", None)
        return user

    @staticmethod
    def delete(db: sqlite3.Connection, user_id: int) -> None:
        try:
            db.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
            db.commit()
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                "Cannot delete this user because they have recorded sales."
            ) from exc


# ---------------------------------------------------------------------------
# Suppliers
# ---------------------------------------------------------------------------

class SupplierModel:
    @staticmethod
    def list_all(db: sqlite3.Connection) -> list[dict[str, Any]]:
        rows = db.execute(
            """
            SELECT s.*, COUNT(p.product_id) AS product_count
            FROM suppliers s
            LEFT JOIN products p ON p.supplier_id = s.supplier_id
            GROUP BY s.supplier_id
            ORDER BY s.name ASC
            """
        ).fetchall()
        return _rows_to_dicts(rows)

    @staticmethod
    def get_by_id(db: sqlite3.Connection, supplier_id: int) -> dict[str, Any] | None:
        row = db.execute(
            "SELECT * FROM suppliers WHERE supplier_id = ?", (supplier_id,)
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_name(db: sqlite3.Connection, name: str) -> dict[str, Any] | None:
        row = db.execute(
            "SELECT * FROM suppliers WHERE name = ?", (name.strip(),)
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def create(
        db: sqlite3.Connection, name: str, phone: str, email: str = "", address: str = ""
    ) -> int:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValidationError("Supplier name is required.")
        try:
            cur = db.execute(
                "INSERT INTO suppliers (name, phone, email, address) VALUES (?, ?, ?, ?)",
                (clean_name, phone.strip(), email.strip(), address.strip()),
            )
            db.commit()
            return int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Supplier '{clean_name}' already exists.") from exc

    @staticmethod
    def update(
        db: sqlite3.Connection,
        supplier_id: int,
        name: str,
        phone: str,
        email: str = "",
        address: str = "",
    ) -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValidationError("Supplier name is required.")
        try:
            cur = db.execute(
                """
                UPDATE suppliers
                SET name = ?, phone = ?, email = ?, address = ?
                WHERE supplier_id = ?
                """,
                (clean_name, phone.strip(), email.strip(), address.strip(), supplier_id),
            )
            if cur.rowcount == 0:
                raise ValidationError("Supplier not found.")
            db.commit()
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Supplier '{clean_name}' already exists.") from exc

    @staticmethod
    def delete(db: sqlite3.Connection, supplier_id: int) -> None:
        db.execute("DELETE FROM suppliers WHERE supplier_id = ?", (supplier_id,))
        db.commit()


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------

class ProductModel:
    @staticmethod
    def list_categories(db: sqlite3.Connection) -> list[str]:
        rows = db.execute(
            "SELECT DISTINCT category FROM products ORDER BY category ASC"
        ).fetchall()
        return [r["category"] for r in rows]

    @staticmethod
    def search(
        db: sqlite3.Connection,
        query: str = "",
        category: str = "",
        status: str = "",
        expiry_days: int = 15,
    ) -> list[dict[str, Any]]:
        sql = [
            """
            SELECT p.*, s.name AS supplier_name
            FROM products p
            LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE 1 = 1
            """
        ]
        params: list[Any] = []

        if query:
            like = f"%{query.strip()}%"
            sql.append("AND (p.name LIKE ? OR p.sku LIKE ? OR p.category LIKE ?)")
            params.extend([like, like, like])
        if category:
            sql.append("AND p.category = ?")
            params.append(category.strip())
        if status == "low":
            sql.append("AND p.stock_qty <= p.reorder_level AND p.stock_qty > 0")
        elif status == "out":
            sql.append("AND p.stock_qty = 0")
        elif status == "reorder":
            sql.append("AND p.stock_qty <= p.reorder_level")
        elif status == "expiring":
            cutoff = (date.today() + timedelta(days=expiry_days)).isoformat()
            sql.append("AND p.expiry_date IS NOT NULL AND p.expiry_date <= ?")
            params.append(cutoff)
        elif status == "expired":
            sql.append("AND p.expiry_date IS NOT NULL AND p.expiry_date < ?")
            params.append(date.today().isoformat())

        sql.append("ORDER BY p.name ASC")
        rows = db.execute(" ".join(sql), params).fetchall()
        results = _rows_to_dicts(rows)
        today = date.today()
        for item in results:
            item["is_low_stock"] = item["stock_qty"] <= item["reorder_level"]
            item["days_to_expiry"] = days_until(item["expiry_date"], today)
            item["is_expired"] = item["days_to_expiry"] is not None and item["days_to_expiry"] < 0
            item["is_expiring_soon"] = (
                item["days_to_expiry"] is not None and 0 <= item["days_to_expiry"] <= expiry_days
            )
        return results

    @staticmethod
    def get_by_id(db: sqlite3.Connection, product_id: int) -> dict[str, Any] | None:
        row = db.execute(
            """
            SELECT p.*, s.name AS supplier_name
            FROM products p
            LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.product_id = ?
            """,
            (product_id,),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_sku(db: sqlite3.Connection, sku: str) -> dict[str, Any] | None:
        row = db.execute(
            "SELECT * FROM products WHERE sku = ? COLLATE NOCASE", (sku.strip(),)
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def create(db: sqlite3.Connection, data: dict[str, Any]) -> int:
        try:
            cur = db.execute(
                """
                INSERT INTO products
                    (sku, name, category, unit_price, cost_price, stock_qty,
                     reorder_level, unit, expiry_date, supplier_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.get("sku"),
                    data["name"],
                    data["category"],
                    data["unit_price"],
                    data.get("cost_price", 0.0),
                    data["stock_qty"],
                    data["reorder_level"],
                    data.get("unit", "pcs"),
                    data.get("expiry_date"),
                    data.get("supplier_id"),
                ),
            )
            db.commit()
            return int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            msg = str(exc)
            if "sku" in msg.lower():
                raise ValidationError(f"SKU / Barcode '{data.get('sku')}' already exists.") from exc
            raise ValidationError("Invalid supplier or constraint violation.") from exc

    @staticmethod
    def update(db: sqlite3.Connection, product_id: int, data: dict[str, Any]) -> None:
        try:
            cur = db.execute(
                """
                UPDATE products
                SET sku = ?, name = ?, category = ?, unit_price = ?, cost_price = ?,
                    stock_qty = ?, reorder_level = ?, unit = ?, expiry_date = ?,
                    supplier_id = ?, updated_at = datetime('now', 'localtime')
                WHERE product_id = ?
                """,
                (
                    data.get("sku"),
                    data["name"],
                    data["category"],
                    data["unit_price"],
                    data.get("cost_price", 0.0),
                    data["stock_qty"],
                    data["reorder_level"],
                    data.get("unit", "pcs"),
                    data.get("expiry_date"),
                    data.get("supplier_id"),
                    product_id,
                ),
            )
            if cur.rowcount == 0:
                raise ValidationError("Product not found.")
            db.commit()
        except sqlite3.IntegrityError as exc:
            msg = str(exc)
            if "sku" in msg.lower():
                raise ValidationError(f"SKU / Barcode '{data.get('sku')}' already exists.") from exc
            raise ValidationError("Invalid supplier or constraint violation.") from exc

    @staticmethod
    def delete(db: sqlite3.Connection, product_id: int) -> None:
        try:
            cur = db.execute("DELETE FROM products WHERE product_id = ?", (product_id,))
            if cur.rowcount == 0:
                raise ValidationError("Product not found.")
            db.commit()
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                "Cannot delete this product because it appears in existing sales records. "
                "Set its stock to 0 instead to keep historical reports accurate."
            ) from exc

    @staticmethod
    def get_low_stock(db: sqlite3.Connection) -> list[dict[str, Any]]:
        rows = db.execute(
            """
            SELECT p.*, s.name AS supplier_name, s.phone AS supplier_phone
            FROM products p
            LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.stock_qty <= p.reorder_level
            ORDER BY (p.stock_qty - p.reorder_level) ASC, p.stock_qty ASC, p.name ASC
            """
        ).fetchall()
        return _rows_to_dicts(rows)

    @staticmethod
    def get_expiring(db: sqlite3.Connection, within_days: int = 15) -> list[dict[str, Any]]:
        cutoff = (date.today() + timedelta(days=within_days)).isoformat()
        rows = db.execute(
            """
            SELECT p.*, s.name AS supplier_name
            FROM products p
            LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.expiry_date IS NOT NULL AND p.expiry_date <= ?
            ORDER BY p.expiry_date ASC, p.name ASC
            """,
            (cutoff,),
        ).fetchall()
        results = _rows_to_dicts(rows)
        today = date.today()
        for item in results:
            item["days_to_expiry"] = days_until(item["expiry_date"], today)
            item["is_expired"] = item["days_to_expiry"] is not None and item["days_to_expiry"] < 0
        return results

    @staticmethod
    def bulk_import(
        db: sqlite3.Connection, rows: list[dict[str, Any]]
    ) -> tuple[int, int, list[str]]:
        """Insert or update products from validated CSV rows.

        Returns (inserted_count, updated_count, errors).
        """
        inserted = 0
        updated = 0
        errors: list[str] = []

        for idx, row in enumerate(rows, start=1):
            supplier_id = row.get("supplier_id")
            supplier_name = (row.get("supplier_name") or "").strip()
            if not supplier_id and supplier_name:
                existing_sup = SupplierModel.get_by_name(db, supplier_name)
                if existing_sup:
                    supplier_id = existing_sup["supplier_id"]
                else:
                    cur_s = db.execute(
                        "INSERT INTO suppliers (name, phone, email) VALUES (?, ?, ?)",
                        (supplier_name, "N/A", ""),
                    )
                    supplier_id = int(cur_s.lastrowid)

            row_data = {**row, "supplier_id": supplier_id}
            try:
                existing = None
                if row_data.get("sku"):
                    existing = ProductModel.get_by_sku(db, row_data["sku"])
                if existing:
                    db.execute(
                        """
                        UPDATE products
                        SET name = ?, category = ?, unit_price = ?, cost_price = ?,
                            stock_qty = ?, reorder_level = ?, unit = ?, expiry_date = ?,
                            supplier_id = ?, updated_at = datetime('now', 'localtime')
                        WHERE product_id = ?
                        """,
                        (
                            row_data["name"],
                            row_data["category"],
                            row_data["unit_price"],
                            row_data["cost_price"],
                            row_data["stock_qty"],
                            row_data["reorder_level"],
                            row_data["unit"],
                            row_data["expiry_date"],
                            row_data["supplier_id"],
                            existing["product_id"],
                        ),
                    )
                    updated += 1
                else:
                    db.execute(
                        """
                        INSERT INTO products
                            (sku, name, category, unit_price, cost_price, stock_qty,
                             reorder_level, unit, expiry_date, supplier_id)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            row_data.get("sku"),
                            row_data["name"],
                            row_data["category"],
                            row_data["unit_price"],
                            row_data["cost_price"],
                            row_data["stock_qty"],
                            row_data["reorder_level"],
                            row_data["unit"],
                            row_data["expiry_date"],
                            row_data["supplier_id"],
                        ),
                    )
                    inserted += 1
            except sqlite3.IntegrityError as exc:
                errors.append(f"Item {idx} ({row.get('name')}): {exc}")
        db.commit()
        return inserted, updated, errors


# ---------------------------------------------------------------------------
# Sales & Billing (atomic transaction with automatic stock deduction)
# ---------------------------------------------------------------------------

class SaleModel:
    @staticmethod
    def create_bill(
        db: sqlite3.Connection,
        user_id: int,
        items: list[dict[str, Any]],
        discount_percent: float = 0.0,
        payment_method: str = "Cash",
        sale_dt: datetime | None = None,
    ) -> dict[str, Any]:
        """Atomically record a sale, line items, and deduct product stock.

        items: list of {'product_id': int, 'quantity': int}
        """
        if not items:
            raise ValidationError("Cannot create an empty bill. Add at least one product.")
        discount = validate_discount(discount_percent)
        if payment_method not in VALID_PAYMENT_METHODS:
            raise ValidationError(
                f"Payment method must be one of: {', '.join(VALID_PAYMENT_METHODS)}."
            )

        # Aggregate duplicate product entries in the same cart
        merged: dict[int, int] = {}
        for entry in items:
            try:
                pid = int(entry["product_id"])
                qty = int(entry["quantity"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValidationError("Invalid product or quantity in cart.") from exc
            if qty <= 0:
                raise ValidationError("Quantity must be greater than zero for every item.")
            merged[pid] = merged.get(pid, 0) + qty

        now = sale_dt or datetime.now()
        sale_date = now.strftime("%Y-%m-%d")
        sale_time = now.strftime("%H:%M:%S")

        try:
            # Verify products and available stock before modifying anything
            line_rows: list[dict[str, Any]] = []
            subtotal = 0.0
            for pid, qty in merged.items():
                product = db.execute(
                    "SELECT product_id, name, unit_price, stock_qty FROM products WHERE product_id = ?",
                    (pid,),
                ).fetchone()
                if not product:
                    raise ValidationError(f"Product ID {pid} does not exist.")
                if qty > product["stock_qty"]:
                    raise ValidationError(
                        f"Insufficient stock for '{product['name']}': "
                        f"requested {qty}, available {product['stock_qty']}."
                    )
                line_total = round(product["unit_price"] * qty, 2)
                subtotal += line_total
                line_rows.append(
                    {
                        "product_id": pid,
                        "product_name": product["name"],
                        "price": float(product["unit_price"]),
                        "quantity": qty,
                        "line_total": line_total,
                    }
                )

            subtotal = round(subtotal, 2)
            discount_amount = round(subtotal * (discount / 100.0), 2)
            total_amount = round(max(subtotal - discount_amount, 0.0), 2)

            temp_invoice = f"TMP-{now.timestamp():.6f}"
            cur = db.execute(
                """
                INSERT INTO sales
                    (invoice_no, sale_date, sale_time, user_id, subtotal,
                     discount_percent, discount_amount, total_amount, payment_method)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    temp_invoice,
                    sale_date,
                    sale_time,
                    user_id,
                    subtotal,
                    discount,
                    discount_amount,
                    total_amount,
                    payment_method,
                ),
            )
            sale_id = int(cur.lastrowid)
            invoice_no = build_invoice_number(sale_id, sale_date)
            db.execute(
                "UPDATE sales SET invoice_no = ? WHERE sale_id = ?",
                (invoice_no, sale_id),
            )

            for line in line_rows:
                db.execute(
                    """
                    INSERT INTO sale_items (sale_id, product_id, quantity, price, line_total)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        sale_id,
                        line["product_id"],
                        line["quantity"],
                        line["price"],
                        line["line_total"],
                    ),
                )
                updated = db.execute(
                    """
                    UPDATE products
                    SET stock_qty = stock_qty - ?,
                        updated_at = datetime('now', 'localtime')
                    WHERE product_id = ? AND stock_qty >= ?
                    """,
                    (line["quantity"], line["product_id"], line["quantity"]),
                )
                if updated.rowcount != 1:
                    raise ValidationError(
                        f"Stock changed concurrently for '{line['product_name']}'. Please retry."
                    )

            db.commit()
            return SaleModel.get_with_items(db, sale_id)  # type: ignore[return-value]
        except Exception:
            db.rollback()
            raise

    @staticmethod
    def get_with_items(db: sqlite3.Connection, sale_id: int) -> dict[str, Any] | None:
        sale_row = db.execute(
            """
            SELECT s.*, u.username, u.full_name AS cashier_name
            FROM sales s
            JOIN users u ON u.user_id = s.user_id
            WHERE s.sale_id = ?
            """,
            (sale_id,),
        ).fetchone()
        if not sale_row:
            return None
        sale = dict(sale_row)
        item_rows = db.execute(
            """
            SELECT si.*, p.name AS product_name, p.category, p.unit, p.sku
            FROM sale_items si
            JOIN products p ON p.product_id = si.product_id
            WHERE si.sale_id = ?
            ORDER BY si.sale_item_id ASC
            """,
            (sale_id,),
        ).fetchall()
        sale["items"] = _rows_to_dicts(item_rows)
        return sale

    @staticmethod
    def list_recent(
        db: sqlite3.Connection,
        limit: int = 50,
        user_id: int | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        search: str = "",
    ) -> list[dict[str, Any]]:
        sql = [
            """
            SELECT s.*, u.username, u.full_name AS cashier_name,
                   COALESCE(SUM(si.quantity), 0) AS items_count
            FROM sales s
            JOIN users u ON u.user_id = s.user_id
            LEFT JOIN sale_items si ON si.sale_id = s.sale_id
            WHERE 1 = 1
            """
        ]
        params: list[Any] = []
        if user_id is not None:
            sql.append("AND s.user_id = ?")
            params.append(user_id)
        if start_date:
            sql.append("AND s.sale_date >= ?")
            params.append(start_date)
        if end_date:
            sql.append("AND s.sale_date <= ?")
            params.append(end_date)
        if search:
            like = f"%{search.strip()}%"
            sql.append("AND (s.invoice_no LIKE ? OR u.username LIKE ? OR u.full_name LIKE ?)")
            params.extend([like, like, like])
        sql.append("GROUP BY s.sale_id ORDER BY s.sale_date DESC, s.sale_time DESC, s.sale_id DESC")
        sql.append("LIMIT ?")
        params.append(limit)
        return _rows_to_dicts(db.execute(" ".join(sql), params).fetchall())
