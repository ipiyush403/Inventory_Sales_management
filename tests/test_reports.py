"""Unit and route tests for pandas analytics, KPIs, alerts, forecasting, and CSV exports."""

from __future__ import annotations

from datetime import datetime, timedelta

from greenleaf.models import SaleModel
from greenleaf.reports import build_analytics_payload, compute_slow_moving_products


def _seed_sample_sales(app, db_conn):
    ids = app.config["SEED_IDS"]
    now = datetime.now()
    # Day -5: p1 x4 (240)
    SaleModel.create_bill(
        db_conn,
        ids["cashier_id"],
        [{"product_id": ids["p1"], "quantity": 4}],
        discount_percent=0,
        payment_method="UPI",
        sale_dt=now - timedelta(days=5),
    )
    # Day -1: p2 x2 (300) + p1 x1 (60) => 360
    SaleModel.create_bill(
        db_conn,
        ids["cashier_id"],
        [
            {"product_id": ids["p2"], "quantity": 2},
            {"product_id": ids["p1"], "quantity": 1},
        ],
        discount_percent=0,
        payment_method="Cash",
        sale_dt=now - timedelta(days=1),
    )


def test_analytics_kpis_and_reports(app, db_conn):
    _seed_sample_sales(app, db_conn)
    analytics = build_analytics_payload(db_conn, expiry_days=15, slow_days=30, slow_max_qty=3)

    kpis = analytics["kpis"]
    assert kpis["total_revenue"] == 600.0
    assert kpis["total_bills"] == 2
    assert kpis["avg_bill_value"] == 300.0
    assert kpis["total_units_sold"] == 7
    assert kpis["low_stock_count"] == 1  # p2 started at 4, sold 2 => 2 <= 10
    assert kpis["expiring_count"] == 2   # p1 (+5d) and p3 (-2d expired)
    assert len(analytics["forecast"]) == 7

    # Top product by revenue should be Test Apples (300) tie with Test Milk 1L (300)
    names = {r["product_name"] for r in analytics["top_products"]}
    assert {"Test Milk 1L", "Test Apples"} <= names


def test_slow_moving_products_identifies_unsold_items(app, db_conn):
    _seed_sample_sales(app, db_conn)
    slow_df = compute_slow_moving_products(db_conn, days=30, max_qty=3)
    slow_names = set(slow_df["product_name"].tolist())
    assert "Test Saffron" in slow_names  # 0 sold in 30 days
    assert "Test Milk 1L" not in slow_names  # 5 sold in 30 days


def test_reports_page_and_csv_exports(app, db_conn, admin_client):
    _seed_sample_sales(app, db_conn)
    page = admin_client.get("/reports")
    assert page.status_code == 200
    assert b"Analytics" in page.data

    for rtype in ("daily", "monthly", "top_products", "categories", "slow_moving", "low_stock", "expiry", "forecast"):
        resp = admin_client.get(f"/reports/export/{rtype}")
        assert resp.status_code == 200, f"CSV export failed for {rtype}"
        assert resp.mimetype == "text/csv"
        assert len(resp.data) > 10
