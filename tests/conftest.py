"""Shared pytest fixtures using an isolated temporary SQLite test database."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from config import TestConfig
from greenleaf import create_app
from greenleaf.database import connect_db, init_db
from greenleaf.models import ProductModel, SupplierModel, UserModel


@pytest.fixture()
def app(tmp_path: Path):
    db_file = tmp_path / "test_greenleaf.db"

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = db_file

    application = create_app(LocalTestConfig)
    init_db(db_file)

    with application.app_context():
        db = connect_db(db_file)
        try:
            admin_id = UserModel.create(db, "admin", "admin123", "admin", "Admin User")
            cashier_id = UserModel.create(db, "cashier", "cashier123", "cashier", "Cashier One")
            supplier_id = SupplierModel.create(
                db, "FreshFarm", "+91 98000 11111", "farm@example.com", "Bengaluru"
            )
            today = date.today()
            p1 = ProductModel.create(
                db,
                {
                    "sku": "TST-001",
                    "name": "Test Milk 1L",
                    "category": "Dairy & Eggs",
                    "unit_price": 60.0,
                    "cost_price": 45.0,
                    "stock_qty": 20,
                    "reorder_level": 10,
                    "unit": "pack",
                    "expiry_date": (today + timedelta(days=5)).isoformat(),
                    "supplier_id": supplier_id,
                },
            )
            p2 = ProductModel.create(
                db,
                {
                    "sku": "TST-002",
                    "name": "Test Apples",
                    "category": "Fruits & Vegetables",
                    "unit_price": 150.0,
                    "cost_price": 110.0,
                    "stock_qty": 4,  # intentionally low stock
                    "reorder_level": 10,
                    "unit": "kg",
                    "expiry_date": (today + timedelta(days=30)).isoformat(),
                    "supplier_id": supplier_id,
                },
            )
            p3 = ProductModel.create(
                db,
                {
                    "sku": "TST-003",
                    "name": "Test Saffron",
                    "category": "Spices & Oils",
                    "unit_price": 400.0,
                    "cost_price": 300.0,
                    "stock_qty": 15,
                    "reorder_level": 5,
                    "unit": "box",
                    "expiry_date": (today - timedelta(days=2)).isoformat(),  # expired
                    "supplier_id": supplier_id,
                },
            )
            application.config["SEED_IDS"] = {
                "admin_id": admin_id,
                "cashier_id": cashier_id,
                "supplier_id": supplier_id,
                "p1": p1,
                "p2": p2,
                "p3": p3,
            }
        finally:
            db.close()

    yield application


@pytest.fixture()
def db_conn(app):
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture()
def client(app):
    return app.test_client()


def login_as(client, username: str, password: str):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )


@pytest.fixture()
def admin_client(app):
    c = app.test_client()
    login_as(c, "admin", "admin123")
    return c


@pytest.fixture()
def cashier_client(app):
    c = app.test_client()
    login_as(c, "cashier", "cashier123")
    return c
