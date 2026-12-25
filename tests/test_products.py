"""Unit and route tests for product CRUD, validation, suppliers, and CSV import."""

from __future__ import annotations

import io

import pytest

from greenleaf.models import ProductModel, SupplierModel
from greenleaf.utils import ValidationError, parse_products_csv, validate_product_payload


def test_product_crud_lifecycle(db_conn):
    pid = ProductModel.create(
        db_conn,
        {
            "sku": "CRUD-1",
            "name": "Organic Oats 500g",
            "category": "Grains & Pulses",
            "unit_price": 120.0,
            "cost_price": 90.0,
            "stock_qty": 30,
            "reorder_level": 8,
            "unit": "pack",
            "expiry_date": "2027-12-31",
            "supplier_id": None,
        },
    )
    created = ProductModel.get_by_id(db_conn, pid)
    assert created is not None and created["name"] == "Organic Oats 500g"

    ProductModel.update(
        db_conn,
        pid,
        {**created, "unit_price": 135.0, "stock_qty": 25},
    )
    updated = ProductModel.get_by_id(db_conn, pid)
    assert updated is not None and updated["unit_price"] == 135.0 and updated["stock_qty"] == 25

    ProductModel.delete(db_conn, pid)
    assert ProductModel.get_by_id(db_conn, pid) is None


def test_rejects_negative_stock_and_invalid_date():
    with pytest.raises(ValidationError, match="cannot be negative"):
        validate_product_payload(
            {"name": "Bad Item", "category": "Dairy", "unit_price": "50", "stock_qty": "-5"}
        )

    with pytest.raises(ValidationError, match="YYYY-MM-DD"):
        validate_product_payload(
            {
                "name": "Bad Date",
                "category": "Dairy",
                "unit_price": "50",
                "stock_qty": "10",
                "expiry_date": "31-12-2027",
            }
        )


def test_duplicate_sku_rejected(db_conn):
    with pytest.raises(ValidationError, match="already exists"):
        ProductModel.create(
            db_conn,
            {
                "sku": "TST-001",
                "name": "Duplicate SKU",
                "category": "Dairy & Eggs",
                "unit_price": 10.0,
                "cost_price": 5.0,
                "stock_qty": 5,
                "reorder_level": 2,
                "unit": "pcs",
                "expiry_date": None,
                "supplier_id": None,
            },
        )


def test_csv_import_handles_valid_and_invalid_rows(admin_client, db_conn):
    csv_content = (
        "sku,name,category,unit_price,stock_qty,reorder_level,unit,expiry_date,supplier\n"
        "CSV-101,Brown Sugar 1kg,Grains & Pulses,85.00,40,10,pack,2027-08-01,SweetCo\n"
        "CSV-102,Bad Price Item,Snacks,-20.00,10,5,pack,,SweetCo\n"
        "TST-001,Test Milk 1L Updated,Dairy & Eggs,62.00,50,10,pack,2027-05-01,FreshFarm\n"
    ).encode("utf-8")

    resp = admin_client.post(
        "/products/import",
        data={"csv_file": (io.BytesIO(csv_content), "products.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    assert b"Inserted: 1" in resp.data
    assert b"Updated: 1" in resp.data
    assert b"Row 3" in resp.data
    assert ProductModel.get_by_sku(db_conn, "CSV-101") is not None
    assert SupplierModel.get_by_name(db_conn, "SweetCo") is not None
    milk = ProductModel.get_by_sku(db_conn, "TST-001")
    assert milk is not None and milk["unit_price"] == 62.0 and milk["stock_qty"] == 50


def test_parse_products_csv_missing_required_column():
    with pytest.raises(ValidationError, match="missing required column"):
        parse_products_csv(b"name,category\nMilk,Dairy\n")
