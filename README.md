# GreenLeaf Grocers — Inventory & Sales Management System

A full-stack **Flask + SQLite + pandas + Plotly** web application for managing products, suppliers, stock levels, role-based billing (POS), expiry/reorder alerts, and sales analytics for **GreenLeaf Grocers**.

---

## Features

- **Role-Based Authentication:** Salted password hashing via `werkzeug.security`.
  - **Admin:** Full access to Dashboard, Products, CSV Import, Suppliers, Staff Accounts, Billing, and Analytics Reports.
  - **Cashier:** Restricted to POS Billing, barcode lookup, and their own Sales History / invoices.
- **Inventory & Supplier Management:** Add, edit, delete, search, and filter products by category, stock status, or expiry status; manage linked suppliers; bulk **import products from CSV** with row-by-row validation.
- **Point of Sale (POS) Billing:** Multi-item cart, live **barcode/SKU quick scan** (bonus), percentage discount calculation, Cash/UPI/Card support, **atomic stock deduction**, oversell prevention, printable invoice view, and **PDF / CSV invoice downloads**.
- **Inventory Alerts:** Automatic badges and tables for **low-stock** items (`stock_qty <= reorder_level`) and **near-expiry** items (within 15 days, plus expired flag).
- **Analytics & Reports (`pandas` + `Plotly`):**
  - Date-range picker with `7D`, `30D`, `90D`, and `All Data` presets
  - **Revenue / Quantity** toggle across all interactive charts
  - KPIs: Total Revenue, Average Bill Value, Stock Turnover, Low-Stock Count, Top Category Share (%)
  - Reports: Daily Sales, Monthly Sales, Top 10 Products, Category Sales Share, Slow-Moving Products (≤3 units in 30 days), Low Stock, Expiry Report
  - One-click **CSV export** for every report
- **Bonus Features Included:**
  - **7-day Sales Forecast** (pandas moving average + bounded weekday seasonality)
  - **Barcode / SKU input** on POS and product catalog (`/billing/api/barcode/<code>`)
  - **Optional SMTP Low-Stock Email Alert** trigger in Reports (dry-run preview when SMTP env vars are unset)
  - **Docker deployment** (`Dockerfile` + `.dockerignore`)

---

## Screenshots

### Store Dashboard
![GreenLeaf Grocers Store Dashboard](docs/screenshots/dashboard.png)

### Analytics & Reports
![GreenLeaf Grocers Analytics & Reports](docs/screenshots/reports.png)

---

## Project Structure

```text
GreenLeafGrocers/
├── app.py                     # Flask entry point
├── config.py                  # App & test configuration
├── seed_data.py               # Seeds 3 users, 8 suppliers, 60 products, 650 sales (180 days)
├── requirements.txt
├── Dockerfile
├── pytest.ini
├── greenleaf/
│   ├── __init__.py            # Application factory, filters, error handlers
│   ├── database.py            # SQLite schema, FK enforcement, indexes
│   ├── models.py              # User, Supplier, Product, Sale models
│   ├── reports.py             # pandas analytics, KPIs, forecast, CSV export
│   ├── utils.py               # Auth, validation, CSV/PDF exporters, SMTP helper
│   └── routes/                # auth, dashboard, products, billing, reports blueprints
├── templates/                 # Jinja2 templates (auth, dashboard, products, billing, reports, errors)
├── static/
│   ├── css/style.css          # Responsive design system + print receipt CSS
│   └── js/                    # billing.js (POS cart) & reports.js (Plotly charts)
├── sample_data/
│   └── sample_products_import.csv
├── docs/
│   ├── ER_DIAGRAM.md          # Mermaid ER diagram & normalization notes
│   └── PROJECT_REPORT.md      # Short project report
└── tests/                     # 20+ pytest unit & integration tests (isolated temp DB)
```

---

## Quick Start

### 1. Create a virtual environment & install dependencies

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Seed the sample database

```bash
python seed_data.py --reset
```

This creates `instance/greenleaf.db` with:
- **3 staff accounts**
- **8 suppliers**
- **60 grocery products** across 8 categories (including low-stock, out-of-stock, near-expiry, and slow-moving items)
- **650 historical sales bills** spread across the last 180 days

### 3. Run the web application

```bash
python app.py
```

Open **http://127.0.0.1:5000** in your browser.

### Demo Credentials

| Role | Username | Password | Access |
| --- | --- | --- | --- |
| Admin | `admin` | `admin123` | Full access (Dashboard, Inventory, Reports, Billing) |
| Cashier | `cashier` | `cashier123` | Billing (POS) & own Sales History only |
| Cashier | `cashier2` | `cashier123` | Billing (POS) & own Sales History only |

---

## Running Tests

Tests automatically spin up an isolated temporary SQLite database and never modify `instance/greenleaf.db`:

```bash
pytest
```

Latest saved test report (**21 passed**): [docs/TEST_REPORT.txt](docs/TEST_REPORT.txt)

---

## Optional: Low-Stock Email Alerts (SMTP)

Set these environment variables before starting the app to enable real email alerts from **Reports → Send Low-Stock Alert Email**:

```bash
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@example.com
SMTP_PASSWORD=your-app-password
ALERT_RECIPIENT_EMAIL=owner@greenleafgrocers.com
```

---

## Optional: Run with Docker

```bash
docker build -t greenleaf-grocers .
docker run -p 5000:5000 greenleaf-grocers
```

---

## Database Schema & Report

- ER Diagram & Normalization: [docs/ER_DIAGRAM.md](docs/ER_DIAGRAM.md)
- Project Report (design, challenges, learnings): [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md)
- Sample Import CSV: [sample_data/sample_products_import.csv](sample_data/sample_products_import.csv)
