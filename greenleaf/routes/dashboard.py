"""Role-based home dashboard."""

from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, redirect, render_template, session, url_for

from greenleaf.database import get_db
from greenleaf.models import SaleModel
from greenleaf.reports import build_analytics_payload
from greenleaf.utils import login_required

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
@login_required
def index():
    # Cashiers go straight to the billing POS interface
    if session.get("role") != "admin":
        return redirect(url_for("billing.pos"))

    db = get_db()
    today = date.today()
    start_30 = (today - timedelta(days=29)).isoformat()
    today_iso = today.isoformat()

    analytics = build_analytics_payload(
        db,
        start_date=start_30,
        end_date=today_iso,
        expiry_days=15,
        slow_days=30,
    )
    today_sales = SaleModel.list_recent(db, limit=100, start_date=today_iso, end_date=today_iso)
    today_revenue = round(sum(s["total_amount"] for s in today_sales), 2)
    today_bills = len(today_sales)
    recent_sales = SaleModel.list_recent(db, limit=8)

    return render_template(
        "dashboard/index.html",
        analytics=analytics,
        today_revenue=today_revenue,
        today_bills=today_bills,
        recent_sales=recent_sales,
        period_label=f"Last 30 days ({start_30} to {today_iso})",
    )
