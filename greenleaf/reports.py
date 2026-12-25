"""Pandas-powered analytics, KPI computation, forecasting, and Plotly chart builders."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from typing import Any

import pandas as pd

from greenleaf.models import ProductModel
from greenleaf.utils import rows_to_csv_bytes

BRAND_PALETTE = [
    "#15803d",
    "#0f766e",
    "#2563eb",
    "#d97706",
    "#dc2626",
    "#7c3aed",
    "#0891b2",
    "#65a30d",
]


def load_sales_dataframes(
    db: sqlite3.Connection,
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load sales, line-items (joined with products), and full product catalog into pandas DataFrames."""
    sales_clauses: list[str] = []
    params: list[Any] = []
    if start_date:
        sales_clauses.append("s.sale_date >= ?")
        params.append(start_date)
    if end_date:
        sales_clauses.append("s.sale_date <= ?")
        params.append(end_date)
    where_sql = f"WHERE {' AND '.join(sales_clauses)}" if sales_clauses else ""

    sales_df = pd.read_sql_query(
        f"""
        SELECT s.sale_id, s.invoice_no, s.sale_date, s.sale_time,
               s.user_id, u.username, u.full_name AS cashier_name,
               s.subtotal, s.discount_percent, s.discount_amount,
               s.total_amount, s.payment_method
        FROM sales s
        JOIN users u ON u.user_id = s.user_id
        {where_sql}
        ORDER BY s.sale_date ASC, s.sale_time ASC
        """,
        db,
        params=params,
    )

    items_df = pd.read_sql_query(
        f"""
        SELECT si.sale_item_id, si.sale_id, s.sale_date,
               si.product_id, p.name AS product_name, p.category,
               p.unit, si.quantity, si.price, si.line_total
        FROM sale_items si
        JOIN sales s ON s.sale_id = si.sale_id
        JOIN products p ON p.product_id = si.product_id
        {where_sql}
        """,
        db,
        params=params,
    )

    products_df = pd.read_sql_query(
        """
        SELECT p.product_id, p.sku, p.name, p.category,
               p.unit_price, p.cost_price, p.stock_qty,
               p.reorder_level, p.unit, p.expiry_date,
               COALESCE(s.name, 'Unassigned') AS supplier_name
        FROM products p
        LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
        """,
        db,
    )
    return sales_df, items_df, products_df


def compute_date_bounds(db: sqlite3.Connection) -> tuple[str, str]:
    """Return min and max sale dates present in the database (defaulting to today)."""
    row = db.execute(
        "SELECT MIN(sale_date) AS min_d, MAX(sale_date) AS max_d FROM sales"
    ).fetchone()
    today_iso = date.today().isoformat()
    if not row or not row["min_d"] or not row["max_d"]:
        return today_iso, today_iso
    return str(row["min_d"]), str(row["max_d"])


def compute_daily_sales(sales_df: pd.DataFrame, items_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate revenue, bills count, and units sold per day."""
    if sales_df.empty:
        return pd.DataFrame(columns=["sale_date", "revenue", "bills_count", "units_sold", "avg_bill"])

    daily = (
        sales_df.groupby("sale_date", as_index=False)
        .agg(revenue=("total_amount", "sum"), bills_count=("sale_id", "nunique"))
        .sort_values("sale_date")
    )
    if not items_df.empty:
        units = (
            items_df.groupby("sale_date", as_index=False)
            .agg(units_sold=("quantity", "sum"))
        )
        daily = daily.merge(units, on="sale_date", how="left")
        daily["units_sold"] = daily["units_sold"].fillna(0).astype(int)
    else:
        daily["units_sold"] = 0

    daily["revenue"] = daily["revenue"].round(2)
    daily["avg_bill"] = (daily["revenue"] / daily["bills_count"]).round(2)
    return daily


def compute_monthly_sales(sales_df: pd.DataFrame, items_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate revenue, bills count, and units sold per calendar month (YYYY-MM)."""
    if sales_df.empty:
        return pd.DataFrame(columns=["month", "revenue", "bills_count", "units_sold", "avg_bill"])

    df = sales_df.copy()
    df["month"] = df["sale_date"].astype(str).str.slice(0, 7)
    monthly = (
        df.groupby("month", as_index=False)
        .agg(revenue=("total_amount", "sum"), bills_count=("sale_id", "nunique"))
        .sort_values("month")
    )
    if not items_df.empty:
        idf = items_df.copy()
        idf["month"] = idf["sale_date"].astype(str).str.slice(0, 7)
        units = idf.groupby("month", as_index=False).agg(units_sold=("quantity", "sum"))
        monthly = monthly.merge(units, on="month", how="left")
        monthly["units_sold"] = monthly["units_sold"].fillna(0).astype(int)
    else:
        monthly["units_sold"] = 0

    monthly["revenue"] = monthly["revenue"].round(2)
    monthly["avg_bill"] = (monthly["revenue"] / monthly["bills_count"]).round(2)
    return monthly


def compute_top_products(items_df: pd.DataFrame, limit: int = 10, by: str = "revenue") -> pd.DataFrame:
    """Return top selling products ranked by revenue or quantity."""
    if items_df.empty:
        return pd.DataFrame(
            columns=["product_id", "product_name", "category", "quantity_sold", "revenue"]
        )
    grouped = (
        items_df.groupby(["product_id", "product_name", "category"], as_index=False)
        .agg(quantity_sold=("quantity", "sum"), revenue=("line_total", "sum"))
    )
    grouped["revenue"] = grouped["revenue"].round(2)
    grouped["quantity_sold"] = grouped["quantity_sold"].astype(int)
    sort_col = "quantity_sold" if by == "quantity" else "revenue"
    return grouped.sort_values(sort_col, ascending=False).head(limit).reset_index(drop=True)


def compute_category_share(items_df: pd.DataFrame) -> pd.DataFrame:
    """Compute category-wise sales share by revenue and quantity."""
    if items_df.empty:
        return pd.DataFrame(
            columns=["category", "revenue", "quantity_sold", "revenue_share_pct", "quantity_share_pct"]
        )
    grouped = (
        items_df.groupby("category", as_index=False)
        .agg(revenue=("line_total", "sum"), quantity_sold=("quantity", "sum"))
        .sort_values("revenue", ascending=False)
        .reset_index(drop=True)
    )
    total_rev = float(grouped["revenue"].sum())
    total_qty = float(grouped["quantity_sold"].sum())
    grouped["revenue"] = grouped["revenue"].round(2)
    grouped["quantity_sold"] = grouped["quantity_sold"].astype(int)
    grouped["revenue_share_pct"] = (
        (grouped["revenue"] / total_rev * 100).round(2) if total_rev > 0 else 0.0
    )
    grouped["quantity_share_pct"] = (
        (grouped["quantity_sold"] / total_qty * 100).round(2) if total_qty > 0 else 0.0
    )
    return grouped


def compute_slow_moving_products(
    db: sqlite3.Connection,
    days: int = 30,
    max_qty: int = 3,
    reference_date: date | None = None,
) -> pd.DataFrame:
    """Find products with little or no sales (<= max_qty units) in the last `days` days."""
    ref = reference_date or date.today()
    cutoff = (ref - timedelta(days=days)).isoformat()

    products_df = pd.read_sql_query(
        """
        SELECT p.product_id, p.name AS product_name, p.category,
               p.stock_qty, p.unit_price, p.expiry_date,
               COALESCE(s.name, 'Unassigned') AS supplier_name
        FROM products p
        LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
        """,
        db,
    )
    if products_df.empty:
        return pd.DataFrame(
            columns=[
                "product_id", "product_name", "category", "stock_qty",
                "unit_price", "units_sold_30d", "stock_value", "expiry_date", "supplier_name",
            ]
        )

    recent_df = pd.read_sql_query(
        """
        SELECT si.product_id, SUM(si.quantity) AS units_sold_30d
        FROM sale_items si
        JOIN sales s ON s.sale_id = si.sale_id
        WHERE s.sale_date >= ? AND s.sale_date <= ?
        GROUP BY si.product_id
        """,
        db,
        params=[cutoff, ref.isoformat()],
    )
    merged = products_df.merge(recent_df, on="product_id", how="left")
    merged["units_sold_30d"] = merged["units_sold_30d"].fillna(0).astype(int)
    merged["stock_value"] = (merged["stock_qty"] * merged["unit_price"]).round(2)
    slow = (
        merged[merged["units_sold_30d"] <= max_qty]
        .sort_values(["units_sold_30d", "stock_value"], ascending=[True, False])
        .reset_index(drop=True)
    )
    return slow


def compute_sales_forecast(daily_df: pd.DataFrame, horizon_days: int = 7) -> pd.DataFrame:
    """Forecast next `horizon_days` revenue using a 7-day weighted moving average + weekday trend."""
    if daily_df.empty:
        return pd.DataFrame(columns=["sale_date", "forecast_revenue", "forecast_units"])

    df = daily_df.copy()
    df["dt"] = pd.to_datetime(df["sale_date"])
    df = df.set_index("dt").sort_index()

    # Reindex to continuous calendar days so gaps count accurately as 0 sales
    full_idx = pd.date_range(df.index.min(), df.index.max(), freq="D")
    df = df.reindex(full_idx).fillna({"revenue": 0.0, "units_sold": 0})
    df.index.name = "dt"

    window = df.tail(min(28, len(df)))
    recent_7 = df.tail(min(7, len(df)))
    base_rev = float(recent_7["revenue"].mean())
    base_units = float(recent_7["units_sold"].mean())

    # Mild weekday adjustment when at least 14 days of history exist
    weekday_factors_rev: dict[int, float] = {}
    weekday_factors_units: dict[int, float] = {}
    if len(window) >= 14 and window["revenue"].mean() > 0:
        overall_rev = float(window["revenue"].mean())
        overall_units = max(float(window["units_sold"].mean()), 1e-6)
        wd_means = window.groupby(window.index.dayofweek)[["revenue", "units_sold"]].mean()
        for wd in range(7):
            if wd in wd_means.index:
                raw_r = float(wd_means.loc[wd, "revenue"]) / overall_rev
                raw_u = float(wd_means.loc[wd, "units_sold"]) / overall_units
                weekday_factors_rev[wd] = min(max(raw_r, 0.7), 1.35)
                weekday_factors_units[wd] = min(max(raw_u, 0.7), 1.35)

    last_date = df.index.max().date()
    rows: list[dict[str, Any]] = []
    for offset in range(1, horizon_days + 1):
        target = last_date + timedelta(days=offset)
        wd = target.weekday()
        f_rev = base_rev * weekday_factors_rev.get(wd, 1.0)
        f_units = base_units * weekday_factors_units.get(wd, 1.0)
        rows.append(
            {
                "sale_date": target.isoformat(),
                "forecast_revenue": round(max(f_rev, 0.0), 2),
                "forecast_units": int(round(max(f_units, 0.0))),
            }
        )
    return pd.DataFrame(rows)


def compute_kpis(
    sales_df: pd.DataFrame,
    items_df: pd.DataFrame,
    products_df: pd.DataFrame,
    category_df: pd.DataFrame,
    expiry_days: int = 15,
) -> dict[str, Any]:
    """Compute core KPI metrics for the dashboard and reports."""
    total_revenue = round(float(sales_df["total_amount"].sum()), 2) if not sales_df.empty else 0.0
    total_bills = int(sales_df["sale_id"].nunique()) if not sales_df.empty else 0
    avg_bill_value = round(total_revenue / total_bills, 2) if total_bills > 0 else 0.0
    total_units_sold = int(items_df["quantity"].sum()) if not items_df.empty else 0

    if not products_df.empty:
        low_stock_count = int(
            (products_df["stock_qty"] <= products_df["reorder_level"]).sum()
        )
        out_of_stock_count = int((products_df["stock_qty"] == 0).sum())
        total_products = int(len(products_df))
        current_stock_units = int(products_df["stock_qty"].sum())
        inventory_value = round(
            float((products_df["stock_qty"] * products_df["unit_price"]).sum()), 2
        )
        cutoff = (date.today() + timedelta(days=expiry_days)).isoformat()
        exp_series = products_df["expiry_date"].dropna()
        expiring_count = int((exp_series <= cutoff).sum())
    else:
        low_stock_count = 0
        out_of_stock_count = 0
        total_products = 0
        current_stock_units = 0
        inventory_value = 0.0
        expiring_count = 0

    # Stock turnover = Units Sold / Average Inventory Units (approximated by current + half sold)
    avg_inventory_units = current_stock_units + (total_units_sold / 2.0)
    stock_turnover = (
        round(total_units_sold / avg_inventory_units, 2) if avg_inventory_units > 0 else 0.0
    )

    if not category_df.empty:
        top_cat = category_df.iloc[0]
        top_category_name = str(top_cat["category"])
        top_category_share = float(top_cat["revenue_share_pct"])
    else:
        top_category_name = "—"
        top_category_share = 0.0

    return {
        "total_revenue": total_revenue,
        "total_bills": total_bills,
        "avg_bill_value": avg_bill_value,
        "total_units_sold": total_units_sold,
        "stock_turnover": stock_turnover,
        "low_stock_count": low_stock_count,
        "out_of_stock_count": out_of_stock_count,
        "expiring_count": expiring_count,
        "total_products": total_products,
        "inventory_value": inventory_value,
        "top_category_name": top_category_name,
        "top_category_share": top_category_share,
    }


def build_analytics_payload(
    db: sqlite3.Connection,
    start_date: str | None = None,
    end_date: str | None = None,
    expiry_days: int = 15,
    slow_days: int = 30,
    slow_max_qty: int = 3,
) -> dict[str, Any]:
    """Assemble all analytics tables, KPIs, alerts, forecast, and chart JSON."""
    sales_df, items_df, products_df = load_sales_dataframes(db, start_date, end_date)
    daily_df = compute_daily_sales(sales_df, items_df)
    monthly_df = compute_monthly_sales(sales_df, items_df)
    top_rev_df = compute_top_products(items_df, limit=10, by="revenue")
    top_qty_df = compute_top_products(items_df, limit=10, by="quantity")
    category_df = compute_category_share(items_df)
    slow_df = compute_slow_moving_products(db, days=slow_days, max_qty=slow_max_qty)
    forecast_df = compute_sales_forecast(daily_df, horizon_days=7)
    kpis = compute_kpis(sales_df, items_df, products_df, category_df, expiry_days=expiry_days)

    low_stock = ProductModel.get_low_stock(db)
    expiring = ProductModel.get_expiring(db, within_days=expiry_days)

    # Chart-ready data (rendered interactively via Plotly.js)
    charts = {
        "daily": {
            "dates": daily_df["sale_date"].tolist(),
            "revenue": daily_df["revenue"].tolist(),
            "quantity": daily_df["units_sold"].tolist(),
            "bills": daily_df["bills_count"].tolist(),
        },
        "monthly": {
            "months": monthly_df["month"].tolist(),
            "revenue": monthly_df["revenue"].tolist(),
            "quantity": monthly_df["units_sold"].tolist(),
            "bills": monthly_df["bills_count"].tolist(),
        },
        "top_revenue": {
            "names": top_rev_df["product_name"].tolist()[::-1],
            "values": top_rev_df["revenue"].tolist()[::-1],
            "categories": top_rev_df["category"].tolist()[::-1],
        },
        "top_quantity": {
            "names": top_qty_df["product_name"].tolist()[::-1],
            "values": top_qty_df["quantity_sold"].tolist()[::-1],
            "categories": top_qty_df["category"].tolist()[::-1],
        },
        "categories": {
            "labels": category_df["category"].tolist(),
            "revenue": category_df["revenue"].tolist(),
            "quantity": category_df["quantity_sold"].tolist(),
            "colors": BRAND_PALETTE[: len(category_df)],
        },
        "forecast": {
            "dates": forecast_df["sale_date"].tolist(),
            "revenue": forecast_df["forecast_revenue"].tolist(),
            "quantity": forecast_df["forecast_units"].tolist(),
        },
    }

    return {
        "kpis": kpis,
        "daily": daily_df.to_dict(orient="records"),
        "daily_recent_desc": daily_df.sort_values("sale_date", ascending=False).to_dict(orient="records"),
        "monthly": monthly_df.to_dict(orient="records"),
        "top_products": top_rev_df.to_dict(orient="records"),
        "top_products_qty": top_qty_df.to_dict(orient="records"),
        "categories": category_df.to_dict(orient="records"),
        "slow_moving": slow_df.to_dict(orient="records"),
        "forecast": forecast_df.to_dict(orient="records"),
        "low_stock": low_stock,
        "expiring": expiring,
        "charts": charts,
        "charts_json": json.dumps(charts),
    }


def export_report_csv(
    db: sqlite3.Connection,
    report_type: str,
    start_date: str | None = None,
    end_date: str | None = None,
    expiry_days: int = 15,
    slow_days: int = 30,
    slow_max_qty: int = 3,
) -> tuple[str, bytes]:
    """Generate a downloadable CSV report by report_type."""
    sales_df, items_df, _ = load_sales_dataframes(db, start_date, end_date)
    stamp = date.today().isoformat()

    if report_type == "daily":
        df = compute_daily_sales(sales_df, items_df)
        return (
            f"greenleaf_daily_sales_{stamp}.csv",
            rows_to_csv_bytes(
                ["Date", "Bills", "Units Sold", "Revenue", "Avg Bill Value"],
                df[["sale_date", "bills_count", "units_sold", "revenue", "avg_bill"]].values.tolist(),
            ),
        )
    if report_type == "monthly":
        df = compute_monthly_sales(sales_df, items_df)
        return (
            f"greenleaf_monthly_sales_{stamp}.csv",
            rows_to_csv_bytes(
                ["Month", "Bills", "Units Sold", "Revenue", "Avg Bill Value"],
                df[["month", "bills_count", "units_sold", "revenue", "avg_bill"]].values.tolist(),
            ),
        )
    if report_type == "top_products":
        df = compute_top_products(items_df, limit=25, by="revenue")
        return (
            f"greenleaf_top_products_{stamp}.csv",
            rows_to_csv_bytes(
                ["Product ID", "Product", "Category", "Quantity Sold", "Revenue"],
                df[["product_id", "product_name", "category", "quantity_sold", "revenue"]].values.tolist(),
            ),
        )
    if report_type == "categories":
        df = compute_category_share(items_df)
        return (
            f"greenleaf_category_share_{stamp}.csv",
            rows_to_csv_bytes(
                ["Category", "Revenue", "Quantity Sold", "Revenue Share (%)", "Quantity Share (%)"],
                df[
                    ["category", "revenue", "quantity_sold", "revenue_share_pct", "quantity_share_pct"]
                ].values.tolist(),
            ),
        )
    if report_type == "slow_moving":
        df = compute_slow_moving_products(db, days=slow_days, max_qty=slow_max_qty)
        return (
            f"greenleaf_slow_moving_{stamp}.csv",
            rows_to_csv_bytes(
                ["Product ID", "Product", "Category", "Stock Qty", "Unit Price", "Units Sold (30d)", "Stock Value", "Expiry Date", "Supplier"],
                df[
                    [
                        "product_id", "product_name", "category", "stock_qty",
                        "unit_price", "units_sold_30d", "stock_value", "expiry_date", "supplier_name",
                    ]
                ].values.tolist(),
            ),
        )
    if report_type == "low_stock":
        rows = ProductModel.get_low_stock(db)
        return (
            f"greenleaf_low_stock_{stamp}.csv",
            rows_to_csv_bytes(
                ["Product ID", "SKU", "Product", "Category", "Stock Qty", "Reorder Level", "Unit Price", "Supplier", "Supplier Phone"],
                [
                    [
                        r["product_id"], r.get("sku") or "", r["name"], r["category"],
                        r["stock_qty"], r["reorder_level"], r["unit_price"],
                        r.get("supplier_name") or "", r.get("supplier_phone") or "",
                    ]
                    for r in rows
                ],
            ),
        )
    if report_type == "expiry":
        rows = ProductModel.get_expiring(db, within_days=expiry_days)
        return (
            f"greenleaf_expiry_report_{stamp}.csv",
            rows_to_csv_bytes(
                ["Product ID", "SKU", "Product", "Category", "Stock Qty", "Expiry Date", "Days Remaining", "Status", "Supplier"],
                [
                    [
                        r["product_id"], r.get("sku") or "", r["name"], r["category"],
                        r["stock_qty"], r["expiry_date"], r["days_to_expiry"],
                        "EXPIRED" if r["is_expired"] else "Expiring Soon",
                        r.get("supplier_name") or "",
                    ]
                    for r in rows
                ],
            ),
        )
    if report_type == "forecast":
        df = compute_sales_forecast(compute_daily_sales(sales_df, items_df), horizon_days=7)
        return (
            f"greenleaf_forecast_7d_{stamp}.csv",
            rows_to_csv_bytes(
                ["Date", "Forecast Revenue", "Forecast Units"],
                df[["sale_date", "forecast_revenue", "forecast_units"]].values.tolist(),
            ),
        )
    raise ValueError(f"Unknown report type: {report_type}")
