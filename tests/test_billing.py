"""Unit and integration tests for billing logic, atomic stock deduction, and exports."""

from __future__ import annotations

import json

import pytest

from greenleaf.models import ProductModel, SaleModel
from greenleaf.utils import ValidationError


def test_create_bill_calculates_discount_and_deducts_stock(app, db_conn):
    ids = app.config["SEED_IDS"]
    sale = SaleModel.create_bill(
        db=db_conn,
        user_id=ids["cashier_id"],
        items=[
            {"product_id": ids["p1"], "quantity": 3},  # 3 * 60 = 180
            {"product_id": ids["p2"], "quantity": 2},  # 2 * 150 = 300
        ],
        discount_percent=10.0,
        payment_method="UPI",
    )
    assert sale["subtotal"] == 480.0
    assert sale["discount_amount"] == 48.0
    assert sale["total_amount"] == 432.0
    assert sale["invoice_no"].startswith("GL-")
    assert len(sale["items"]) == 2

    # Verify automatic stock deduction
    assert ProductModel.get_by_id(db_conn, ids["p1"])["stock_qty"] == 17
    assert ProductModel.get_by_id(db_conn, ids["p2"])["stock_qty"] == 2


def test_overselling_rejected_and_rolls_back_atomically(app, db_conn):
    ids = app.config["SEED_IDS"]
    with pytest.raises(ValidationError, match="Insufficient stock"):
        SaleModel.create_bill(
            db=db_conn,
            user_id=ids["cashier_id"],
            items=[
                {"product_id": ids["p1"], "quantity": 2},  # valid
                {"product_id": ids["p2"], "quantity": 99},  # exceeds stock (4)
            ],
            discount_percent=0,
            payment_method="Cash",
        )
    # Neither product's stock should change
    assert ProductModel.get_by_id(db_conn, ids["p1"])["stock_qty"] == 20
    assert ProductModel.get_by_id(db_conn, ids["p2"])["stock_qty"] == 4
    assert db_conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 0


def test_rejects_negative_quantity_and_empty_cart(app, db_conn):
    ids = app.config["SEED_IDS"]
    with pytest.raises(ValidationError, match="empty bill"):
        SaleModel.create_bill(db_conn, ids["cashier_id"], [], 0, "Cash")

    with pytest.raises(ValidationError, match="greater than zero"):
        SaleModel.create_bill(
            db_conn, ids["cashier_id"], [{"product_id": ids["p1"], "quantity": -2}], 0, "Cash"
        )


def test_cannot_delete_product_with_existing_sales(app, db_conn):
    ids = app.config["SEED_IDS"]
    SaleModel.create_bill(
        db_conn, ids["cashier_id"], [{"product_id": ids["p1"], "quantity": 1}], 0, "Cash"
    )
    with pytest.raises(ValidationError, match="Cannot delete this product"):
        ProductModel.delete(db_conn, ids["p1"])


def test_pos_checkout_and_pdf_csv_invoice_downloads(app, cashier_client):
    ids = app.config["SEED_IDS"]
    resp = cashier_client.post(
        "/billing",
        data={
            "cart_json": json.dumps([{"product_id": ids["p1"], "quantity": 2}]),
            "discount_percent": "5",
            "payment_method": "Card",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    invoice_url = resp.headers["Location"]

    html_resp = cashier_client.get(invoice_url)
    assert html_resp.status_code == 200
    assert b"Test Milk 1L" in html_resp.data

    csv_resp = cashier_client.get(f"{invoice_url}/csv")
    assert csv_resp.status_code == 200
    assert csv_resp.mimetype == "text/csv"
    assert b"Grand Total" in csv_resp.data

    pdf_resp = cashier_client.get(f"{invoice_url}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.mimetype == "application/pdf"
    assert pdf_resp.data.startswith(b"%PDF")


def test_barcode_lookup_endpoint(cashier_client):
    resp = cashier_client.get("/billing/api/barcode/TST-001")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["found"] is True
    assert payload["product"]["name"] == "Test Milk 1L"

    miss = cashier_client.get("/billing/api/barcode/DOES-NOT-EXIST")
    assert miss.status_code == 404
