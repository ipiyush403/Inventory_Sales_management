"""Billing (POS), barcode lookup, sales history, printable invoice, PDF & CSV exports."""

from __future__ import annotations

import json

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from greenleaf.database import get_db
from greenleaf.models import ProductModel, SaleModel
from greenleaf.utils import (
    VALID_PAYMENT_METHODS,
    ValidationError,
    generate_invoice_csv,
    generate_invoice_pdf,
    login_required,
    validate_date_range,
)

billing_bp = Blueprint("billing", __name__)


@billing_bp.route("/billing", methods=["GET", "POST"])
@login_required
def pos():
    db = get_db()
    if request.method == "POST":
        raw_cart = request.form.get("cart_json", "").strip()
        discount_raw = request.form.get("discount_percent", "0").strip()
        payment_method = request.form.get("payment_method", "Cash").strip()

        try:
            cart_items = json.loads(raw_cart) if raw_cart else []
            if not isinstance(cart_items, list):
                raise ValidationError("Cart data is invalid.")
            sale = SaleModel.create_bill(
                db=db,
                user_id=session["user_id"],
                items=cart_items,
                discount_percent=discount_raw,
                payment_method=payment_method,
            )
            flash(f"Bill {sale['invoice_no']} created successfully!", "success")
            return redirect(url_for("billing.view_invoice", sale_id=sale["sale_id"]))
        except (json.JSONDecodeError, ValidationError) as exc:
            flash(str(exc), "danger")

    products = ProductModel.search(db, expiry_days=current_app.config["EXPIRY_ALERT_DAYS"])
    categories = ProductModel.list_categories(db)
    return render_template(
        "billing/pos.html",
        products=products,
        products_json=json.dumps(
            [
                {
                    "product_id": p["product_id"],
                    "sku": p.get("sku") or "",
                    "name": p["name"],
                    "category": p["category"],
                    "unit_price": p["unit_price"],
                    "stock_qty": p["stock_qty"],
                    "reorder_level": p["reorder_level"],
                    "unit": p.get("unit") or "pcs",
                    "is_expired": p["is_expired"],
                }
                for p in products
            ]
        ),
        categories=categories,
        payment_methods=VALID_PAYMENT_METHODS,
    )


@billing_bp.route("/billing/api/barcode/<path:code>")
@login_required
def barcode_lookup(code: str):
    """Quick barcode / SKU lookup endpoint for scanner-style billing."""
    db = get_db()
    product = ProductModel.get_by_sku(db, code)
    if not product:
        return jsonify({"found": False, "message": f"No product found for code '{code}'."}), 404
    return jsonify(
        {
            "found": True,
            "product": {
                "product_id": product["product_id"],
                "sku": product.get("sku") or "",
                "name": product["name"],
                "category": product["category"],
                "unit_price": product["unit_price"],
                "stock_qty": product["stock_qty"],
                "unit": product.get("unit") or "pcs",
            },
        }
    )


@billing_bp.route("/billing/history")
@login_required
def history():
    db = get_db()
    search = request.args.get("q", "").strip()
    start_raw = request.args.get("start_date", "").strip()
    end_raw = request.args.get("end_date", "").strip()
    start_date = end_date = None
    try:
        start_date, end_date = validate_date_range(start_raw or None, end_raw or None)
    except ValidationError as exc:
        flash(str(exc), "danger")

    user_filter = None if session.get("role") == "admin" else session["user_id"]
    sales = SaleModel.list_recent(
        db,
        limit=200,
        user_id=user_filter,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )
    total_sum = round(sum(s["total_amount"] for s in sales), 2)
    return render_template(
        "billing/history.html",
        sales=sales,
        total_sum=total_sum,
        search=search,
        start_date=start_date or "",
        end_date=end_date or "",
    )


def _get_authorized_sale(sale_id: int) -> dict:
    db = get_db()
    sale = SaleModel.get_with_items(db, sale_id)
    if not sale:
        abort(404)
    if session.get("role") != "admin" and sale["user_id"] != session.get("user_id"):
        abort(403)
    return sale


@billing_bp.route("/billing/invoice/<int:sale_id>")
@login_required
def view_invoice(sale_id: int):
    sale = _get_authorized_sale(sale_id)
    return render_template("billing/invoice.html", sale=sale)


@billing_bp.route("/billing/invoice/<int:sale_id>/csv")
@login_required
def download_invoice_csv(sale_id: int):
    sale = _get_authorized_sale(sale_id)
    data = generate_invoice_csv(sale, sale["items"])
    return Response(
        data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={sale['invoice_no']}.csv"},
    )


@billing_bp.route("/billing/invoice/<int:sale_id>/pdf")
@login_required
def download_invoice_pdf(sale_id: int):
    sale = _get_authorized_sale(sale_id)
    store_info = {
        "name": current_app.config["STORE_NAME"],
        "address": current_app.config["STORE_ADDRESS"],
        "phone": current_app.config["STORE_PHONE"],
        "email": current_app.config["STORE_EMAIL"],
        "gstin": current_app.config["STORE_GSTIN"],
        "currency": current_app.config["CURRENCY_SYMBOL"],
    }
    pdf_bytes = generate_invoice_pdf(sale, sale["items"], store_info)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={sale['invoice_no']}.pdf"},
    )
