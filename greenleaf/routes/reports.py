"""Analytics reports dashboard, CSV exports, and optional low-stock email alert route."""

from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, Response, current_app, flash, redirect, render_template, request, url_for

from greenleaf.database import get_db
from greenleaf.models import ProductModel
from greenleaf.reports import build_analytics_payload, compute_date_bounds, export_report_csv
from greenleaf.utils import ValidationError, roles_required, send_low_stock_email, validate_date_range

reports_bp = Blueprint("reports", __name__)


@reports_bp.route("/reports")
@roles_required("admin")
def index():
    db = get_db()
    min_date, max_date = compute_date_bounds(db)
    preset = request.args.get("preset", "").strip()
    start_raw = request.args.get("start_date", "").strip()
    end_raw = request.args.get("end_date", "").strip()

    today = date.today()
    if preset == "7d":
        start_date, end_date = (today - timedelta(days=6)).isoformat(), today.isoformat()
    elif preset == "30d":
        start_date, end_date = (today - timedelta(days=29)).isoformat(), today.isoformat()
    elif preset == "90d":
        start_date, end_date = (today - timedelta(days=89)).isoformat(), today.isoformat()
    elif preset == "all":
        start_date, end_date = min_date, max_date
    else:
        try:
            start_date, end_date = validate_date_range(start_raw or None, end_raw or None)
        except ValidationError as exc:
            flash(str(exc), "danger")
            start_date, end_date = min_date, max_date
        if not start_date:
            start_date = min_date
        if not end_date:
            end_date = max_date

    analytics = build_analytics_payload(
        db,
        start_date=start_date,
        end_date=end_date,
        expiry_days=current_app.config["EXPIRY_ALERT_DAYS"],
        slow_days=current_app.config["SLOW_MOVING_DAYS"],
        slow_max_qty=current_app.config["SLOW_MOVING_MAX_QTY"],
    )

    return render_template(
        "reports/index.html",
        analytics=analytics,
        start_date=start_date,
        end_date=end_date,
        min_date=min_date,
        max_date=max_date,
        active_preset=preset,
    )


@reports_bp.route("/reports/export/<report_type>")
@roles_required("admin")
def export_csv(report_type: str):
    db = get_db()
    start_raw = request.args.get("start_date", "").strip() or None
    end_raw = request.args.get("end_date", "").strip() or None
    try:
        start_date, end_date = validate_date_range(start_raw, end_raw)
        filename, csv_bytes = export_report_csv(
            db,
            report_type=report_type,
            start_date=start_date,
            end_date=end_date,
            expiry_days=current_app.config["EXPIRY_ALERT_DAYS"],
            slow_days=current_app.config["SLOW_MOVING_DAYS"],
            slow_max_qty=current_app.config["SLOW_MOVING_MAX_QTY"],
        )
    except (ValidationError, ValueError) as exc:
        flash(str(exc), "danger")
        return redirect(url_for("reports.index"))

    return Response(
        csv_bytes,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@reports_bp.route("/reports/send-low-stock-alert", methods=["POST"])
@roles_required("admin")
def send_alert():
    db = get_db()
    low_stock = ProductModel.get_low_stock(db)
    try:
        sent, msg = send_low_stock_email(low_stock)
        flash(msg, "success" if sent else "info")
    except Exception as exc:
        flash(f"Failed to send email alert: {exc}", "danger")
    return redirect(url_for("reports.index") + "#alerts")
