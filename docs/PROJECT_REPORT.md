# Project Report — GreenLeaf Grocers Inventory & Sales Management System

## 1. Overview
GreenLeaf Grocers is a full-stack Python web application built with **Flask**, **SQLite**, **pandas**, **Plotly**, and **ReportLab** to replace paper registers and fragmented spreadsheets in a small-to-mid-sized grocery store. It unifies inventory control, supplier records, role-based billing (POS), automated stock deduction, low-stock/near-expiry alerts, and interactive sales analytics inside one modular application.

## 2. System Design & Architecture
The codebase separates responsibilities cleanly:

- `config.py` — environment-driven configuration for runtime and isolated test databases.
- `greenleaf/database.py` — SQLite connection management, foreign-key enforcement, schema DDL, and indexing.
- `greenleaf/models.py` — data-access layer (`UserModel`, `SupplierModel`, `ProductModel`, `SaleModel`), including atomic multi-item billing transactions.
- `greenleaf/utils.py` — Werkzeug password hashing, role-based decorators, input/date/CSV validators, CSV/PDF invoice generators, and optional SMTP low-stock email helper.
- `greenleaf/reports.py` — pandas analytics engine computing KPIs, daily/monthly trends, top-10 products, category sales share, slow-moving products (≤3 units in 30 days), and a 7-day weekday-adjusted moving-average forecast.
- `greenleaf/routes/` — Flask blueprints (`auth`, `dashboard`, `products`, `billing`, `reports`).
- `templates/` & `static/` — responsive botanical-green UI, live POS cart with barcode/SKU scan support, print-ready invoice CSS, and interactive Plotly charts with a Revenue/Quantity toggle.

## 3. Key Technical Decisions & Challenges
1. **Preventing Overselling & Partial Writes:** Billing runs inside a single SQLite transaction. Stock levels are verified before inserting `sales`/`sale_items`, and each `UPDATE products SET stock_qty = stock_qty - ? WHERE product_id = ? AND stock_qty >= ?` guards against concurrent races. Any failure rolls back the entire bill.
2. **Historical Report Integrity:** `sale_items` snapshots the unit price at sale time, and products referenced by existing sales cannot be hard-deleted (`ON DELETE RESTRICT`). Instead, users receive a friendly message advising them to set stock to zero.
3. **Graceful Validation:** All negative quantities, invalid dates, oversell attempts, discounts over 100%, duplicate SKUs/usernames, and malformed CSV rows return clear user-facing messages rather than unhandled 500 errors.
4. **Role Isolation:** Admin users access dashboard, inventory, suppliers, staff accounts, billing, and analytics. Cashiers are routed straight to `/billing` and receive HTTP `403` on management/analytics endpoints. They can only view/download their own bills.
5. **7-Day Sales Forecasting (Bonus):** Missing calendar dates are reindexed to zero before computing a 7-day rolling baseline adjusted by bounded weekday seasonality factors (0.7× to 1.35×) derived from up to 28 recent days.

## 4. Testing Strategy
Automated tests live in `tests/` and use a fresh temporary SQLite database per test (`tmp_path`) so production/demo data is never touched. Coverage includes:
- Password hashing, login/logout, invalid credentials, and role-based access enforcement (`test_auth.py`).
- Product CRUD, search/filtering, duplicate SKU handling, supplier CRUD, and CSV import validation (`test_products.py`).
- Multi-item billing math, discount calculation, atomic stock deduction, overselling rejection, and PDF/CSV invoice generation (`test_billing.py`).
- pandas KPIs, daily/monthly revenue, top products, category shares, slow-moving detection, low-stock & expiry alerts, CSV report exports, and 7-day forecasting (`test_reports.py`).

## 5. Key Learnings
- Enforcing `PRAGMA foreign_keys = ON` per connection in SQLite is essential for real referential integrity.
- Combining SQL constraints (`CHECK`, `UNIQUE`, `FOREIGN KEY`) with explicit Python validation delivers both data safety and friendly UX.
- Keeping analytics inside pure `pandas` functions detached from Flask routes makes reporting easy to unit test and reuse for both HTML dashboards and CSV downloads.

## 6. Future Enhancements
- Barcode camera scanning via WebRTC/QuaggaJS in mobile browsers.
- Batch/lot tracking so multiple expiry dates can exist per SKU.
- Scheduled cron/Celery worker for automated daily email digests of low-stock and near-expiry items.
- PostgreSQL migration path for multi-branch retail chains.
