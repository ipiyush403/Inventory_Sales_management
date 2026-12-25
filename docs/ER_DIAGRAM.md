# Entity-Relationship Diagram & Normalization Notes

## ER Diagram

```mermaid
erDiagram
    USERS ||--o{ SALES : "records"
    SUPPLIERS ||--o{ PRODUCTS : "supplies"
    SALES ||--|{ SALE_ITEMS : "contains"
    PRODUCTS ||--o{ SALE_ITEMS : "sold_in"

    USERS {
        INTEGER user_id PK
        TEXT username UK "NOT NULL, NOCASE"
        TEXT full_name "NOT NULL"
        TEXT password_hash "NOT NULL (Werkzeug salted hash)"
        TEXT role "CHECK IN ('admin','cashier')"
        TEXT created_at "NOT NULL"
    }

    SUPPLIERS {
        INTEGER supplier_id PK
        TEXT name UK "NOT NULL, NOCASE"
        TEXT phone "NOT NULL"
        TEXT email
        TEXT address
        TEXT created_at "NOT NULL"
    }

    PRODUCTS {
        INTEGER product_id PK
        TEXT sku UK "Barcode / SKU (nullable)"
        TEXT name "NOT NULL"
        TEXT category "NOT NULL"
        REAL unit_price "NOT NULL, CHECK >= 0"
        REAL cost_price "NOT NULL, CHECK >= 0"
        INTEGER stock_qty "NOT NULL, CHECK >= 0"
        INTEGER reorder_level "NOT NULL, CHECK >= 0"
        TEXT unit "NOT NULL (kg, L, pack, pcs)"
        TEXT expiry_date "ISO YYYY-MM-DD (nullable)"
        INTEGER supplier_id FK "ON DELETE SET NULL"
        TEXT created_at "NOT NULL"
        TEXT updated_at "NOT NULL"
    }

    SALES {
        INTEGER sale_id PK
        TEXT invoice_no UK "GL-YYYYMMDD-NNNN"
        TEXT sale_date "NOT NULL (YYYY-MM-DD)"
        TEXT sale_time "NOT NULL (HH:MM:SS)"
        INTEGER user_id FK "ON DELETE RESTRICT"
        REAL subtotal "NOT NULL, CHECK >= 0"
        REAL discount_percent "CHECK 0..100"
        REAL discount_amount "CHECK >= 0"
        REAL total_amount "NOT NULL, CHECK >= 0"
        TEXT payment_method "CHECK IN ('Cash','UPI','Card')"
        TEXT created_at "NOT NULL"
    }

    SALE_ITEMS {
        INTEGER sale_item_id PK
        INTEGER sale_id FK "ON DELETE CASCADE"
        INTEGER product_id FK "ON DELETE RESTRICT"
        INTEGER quantity "NOT NULL, CHECK > 0"
        REAL price "Historical unit price, CHECK >= 0"
        REAL line_total "NOT NULL, CHECK >= 0"
    }
```

## Normalization Summary

- **1NF (First Normal Form):** Every column stores atomic values. Multi-item bills are split out into individual rows inside `sale_items` rather than storing comma-separated product lists inside `sales`.
- **2NF (Second Normal Form):** All tables use single-column surrogate primary keys (`user_id`, `supplier_id`, `product_id`, `sale_id`, `sale_item_id`), eliminating partial dependencies on composite keys.
- **3NF (Third Normal Form):**
  - Supplier contact details (`phone`, `email`, `address`) live in `suppliers`, referenced from `products.supplier_id`.
  - Cashier identity (`username`, `full_name`, `role`) lives in `users`, referenced from `sales.user_id`.
  - `sale_items.price` intentionally snapshots the **historical selling price at the time of sale** so future catalog price updates never corrupt past revenue reports.
  - `sales.subtotal`, `discount_amount`, and `total_amount` preserve the exact settled bill values issued to the customer.

## Constraints & Referential Integrity

- `PRAGMA foreign_keys = ON` is enforced on every SQLite connection.
- `CHECK` constraints protect against negative stock, negative prices, zero/negative quantities, invalid roles, invalid payment methods, and out-of-range discounts.
- Indexes exist on `products(category)`, `products(name)`, `products(expiry_date)`, `sales(sale_date)`, `sales(user_id)`, `sale_items(sale_id)`, and `sale_items(product_id)` for fast search and analytics queries.
