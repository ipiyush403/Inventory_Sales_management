"""Validation helpers, authentication decorators, CSV/PDF exporters, and optional SMTP alerts."""

from __future__ import annotations

import csv
import io
import re
import smtplib
from datetime import date, datetime
from email.message import EmailMessage
from functools import wraps
from typing import Any, Callable

from flask import abort, current_app, flash, redirect, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

VALID_ROLES = ("admin", "cashier")
VALID_PAYMENT_METHODS = ("Cash", "UPI", "Card")
DEFAULT_CATEGORIES = (
    "Fruits & Vegetables",
    "Dairy & Eggs",
    "Bakery",
    "Grains & Pulses",
    "Beverages",
    "Snacks",
    "Spices & Oils",
    "Household",
)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,20}$")


class ValidationError(ValueError):
    """Raised when user input or CSV data fails validation."""


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """Hash a plaintext password using Werkzeug's salted PBKDF2/scrypt scheme."""
    if not password or len(password) < 4:
        raise ValidationError("Password must be at least 4 characters long.")
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against a stored hash."""
    if not password_hash or not password:
        return False
    return check_password_hash(password_hash, password)


# ---------------------------------------------------------------------------
# Auth decorators
# ---------------------------------------------------------------------------

def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Require an authenticated user session."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if "user_id" not in session:
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def roles_required(*roles: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Restrict a route to specific roles (e.g. 'admin')."""

    def decorator(view: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            if "user_id" not in session:
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("auth.login"))
            if session.get("role") not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


# ---------------------------------------------------------------------------
# Parsers & validators
# ---------------------------------------------------------------------------

def parse_positive_int(raw: Any, field: str, allow_zero: bool = False) -> int:
    """Parse an integer and enforce non-negative or strictly positive bounds."""
    if raw is None or str(raw).strip() == "":
        raise ValidationError(f"{field} is required.")
    try:
        value = int(float(str(raw).strip()))
    except (ValueError, TypeError) as exc:
        raise ValidationError(f"{field} must be a whole number.") from exc
    if str(raw).strip().count(".") == 1:
        try:
            if float(str(raw).strip()) != value:
                raise ValidationError(f"{field} must be a whole number.")
        except ValueError as exc:
            raise ValidationError(f"{field} must be a whole number.") from exc
    if allow_zero:
        if value < 0:
            raise ValidationError(f"{field} cannot be negative.")
    elif value <= 0:
        raise ValidationError(f"{field} must be greater than zero.")
    return value


def parse_non_negative_float(raw: Any, field: str, allow_zero: bool = True) -> float:
    """Parse a float value and enforce non-negative/positive constraints."""
    if raw is None or str(raw).strip() == "":
        raise ValidationError(f"{field} is required.")
    try:
        value = float(str(raw).strip())
    except (ValueError, TypeError) as exc:
        raise ValidationError(f"{field} must be a valid number.") from exc
    if value < 0 or (not allow_zero and value == 0):
        comparator = "cannot be negative" if allow_zero else "must be greater than zero"
        raise ValidationError(f"{field} {comparator}.")
    return round(value, 2)


def parse_optional_date(raw: Any, field: str = "Expiry date") -> str | None:
    """Parse an optional ISO date string (YYYY-MM-DD)."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError(f"{field} must be in YYYY-MM-DD format.") from exc
    return parsed.isoformat()


def validate_date_range(start_str: str | None, end_str: str | None) -> tuple[str | None, str | None]:
    """Validate optional start/end report dates and ensure start <= end."""
    start = parse_optional_date(start_str, "Start date")
    end = parse_optional_date(end_str, "End date")
    if start and end and start > end:
        raise ValidationError("Start date cannot be after end date.")
    return start, end


def validate_email(raw: str | None, required: bool = False) -> str:
    text = (raw or "").strip()
    if not text:
        if required:
            raise ValidationError("Email address is required.")
        return ""
    if not EMAIL_RE.match(text):
        raise ValidationError("Please enter a valid email address.")
    return text


def validate_phone(raw: str | None, required: bool = True) -> str:
    text = (raw or "").strip()
    if not text:
        if required:
            raise ValidationError("Phone number is required.")
        return ""
    if not PHONE_RE.match(text):
        raise ValidationError("Please enter a valid phone number.")
    return text


def validate_product_payload(form: dict[str, Any]) -> dict[str, Any]:
    """Validate product form or CSV row fields."""
    name = str(form.get("name", "")).strip()
    if not name:
        raise ValidationError("Product name is required.")
    if len(name) > 120:
        raise ValidationError("Product name must be 120 characters or fewer.")

    category = str(form.get("category", "")).strip()
    if not category:
        raise ValidationError("Category is required.")

    unit_price = parse_non_negative_float(form.get("unit_price"), "Unit price", allow_zero=False)
    cost_raw = form.get("cost_price", "")
    cost_price = (
        parse_non_negative_float(cost_raw, "Cost price", allow_zero=True)
        if str(cost_raw).strip() != ""
        else round(unit_price * 0.75, 2)
    )
    stock_qty = parse_positive_int(form.get("stock_qty"), "Stock quantity", allow_zero=True)
    reorder_level = parse_positive_int(
        form.get("reorder_level", 10) if str(form.get("reorder_level", "")).strip() != "" else 10,
        "Reorder level",
        allow_zero=True,
    )
    unit = str(form.get("unit", "pcs") or "pcs").strip()[:20]
    sku = str(form.get("sku", "") or "").strip() or None
    expiry_date = parse_optional_date(form.get("expiry_date"), "Expiry date")

    supplier_id_raw = str(form.get("supplier_id", "") or "").strip()
    supplier_id: int | None = None
    if supplier_id_raw:
        supplier_id = parse_positive_int(supplier_id_raw, "Supplier", allow_zero=False)

    return {
        "sku": sku,
        "name": name,
        "category": category,
        "unit_price": unit_price,
        "cost_price": cost_price,
        "stock_qty": stock_qty,
        "reorder_level": reorder_level,
        "unit": unit,
        "expiry_date": expiry_date,
        "supplier_id": supplier_id,
    }


def validate_discount(raw: Any) -> float:
    """Validate a percentage discount in [0, 100]."""
    if raw is None or str(raw).strip() == "":
        return 0.0
    value = parse_non_negative_float(raw, "Discount (%)", allow_zero=True)
    if value > 100:
        raise ValidationError("Discount percentage cannot exceed 100%.")
    return value


def parse_products_csv(raw_bytes: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse and validate product rows from an uploaded CSV file.

    Returns (valid_rows, errors).
    """
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("CSV file must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise ValidationError("CSV file is empty or missing a header row.")

    normalized_headers = {h.strip().lower() for h in reader.fieldnames if h}
    required = {"name", "category", "unit_price", "stock_qty"}
    missing = required - normalized_headers
    if missing:
        raise ValidationError(
            f"CSV is missing required column(s): {', '.join(sorted(missing))}."
        )

    valid_rows: list[dict[str, Any]] = []
    errors: list[str] = []

    for idx, row in enumerate(reader, start=2):
        cleaned = {
            (k.strip().lower() if k else ""): (v.strip() if isinstance(v, str) else v)
            for k, v in row.items()
        }
        if not any(cleaned.values()):
            continue
        try:
            payload = validate_product_payload(cleaned)
            payload["supplier_name"] = cleaned.get("supplier", "") or cleaned.get("supplier_name", "")
            valid_rows.append(payload)
        except ValidationError as exc:
            errors.append(f"Row {idx}: {exc}")

    return valid_rows, errors


def build_invoice_number(sale_id: int, sale_date: str) -> str:
    """Build a deterministic human-readable invoice code."""
    compact_date = sale_date.replace("-", "")
    return f"GL-{compact_date}-{sale_id:04d}"


def days_until(date_str: str | None, reference: date | None = None) -> int | None:
    """Compute signed days from reference date until an ISO date string."""
    if not date_str:
        return None
    ref = reference or date.today()
    try:
        target = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return None
    return (target - ref).days


# ---------------------------------------------------------------------------
# CSV / PDF invoice exporters
# ---------------------------------------------------------------------------

def rows_to_csv_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    """Serialize tabular data to UTF-8 CSV bytes."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def generate_invoice_csv(sale: dict[str, Any], items: list[dict[str, Any]]) -> bytes:
    """Export a single customer bill as CSV."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Invoice No", sale["invoice_no"]])
    writer.writerow(["Date", sale["sale_date"], "Time", sale["sale_time"]])
    writer.writerow(["Cashier", sale.get("cashier_name") or sale.get("username", "")])
    writer.writerow(["Payment Method", sale["payment_method"]])
    writer.writerow([])
    writer.writerow(["Product", "Category", "Unit Price", "Quantity", "Line Total"])
    for item in items:
        writer.writerow([
            item["product_name"],
            item["category"],
            f"{item['price']:.2f}",
            item["quantity"],
            f"{item['line_total']:.2f}",
        ])
    writer.writerow([])
    writer.writerow(["Subtotal", "", "", "", f"{sale['subtotal']:.2f}"])
    writer.writerow([f"Discount ({sale['discount_percent']:.1f}%)", "", "", "", f"-{sale['discount_amount']:.2f}"])
    writer.writerow(["Grand Total", "", "", "", f"{sale['total_amount']:.2f}"])
    return buffer.getvalue().encode("utf-8-sig")


def generate_invoice_pdf(
    sale: dict[str, Any],
    items: list[dict[str, Any]],
    store_info: dict[str, str],
) -> bytes:
    """Generate a clean printable invoice PDF using ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

    currency = store_info.get("currency", "Rs. ")
    # Use ASCII-safe prefix for standard Helvetica font when rupee glyph isn't embedded
    if currency == "₹":
        currency = "INR "

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Invoice {sale['invoice_no']}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "StoreTitle",
        parent=styles["Heading1"],
        fontSize=20,
        textColor=colors.HexColor("#14532d"),
        spaceAfter=2,
    )
    sub_style = ParagraphStyle(
        "StoreSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        leading=13,
    )
    heading_style = ParagraphStyle(
        "Section",
        parent=styles["Heading3"],
        fontSize=11,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=10,
        spaceAfter=6,
    )

    elements: list[Any] = [
        Paragraph(store_info.get("name", "GreenLeaf Grocers"), title_style),
        Paragraph(
            f"{store_info.get('address', '')}<br/>"
            f"Phone: {store_info.get('phone', '')} | Email: {store_info.get('email', '')}<br/>"
            f"GSTIN: {store_info.get('gstin', '')}",
            sub_style,
        ),
        Spacer(1, 10),
    ]

    meta_table = Table(
        [
            ["Invoice No:", sale["invoice_no"], "Date:", sale["sale_date"]],
            ["Cashier:", sale.get("cashier_name") or sale.get("username", ""), "Time:", sale["sale_time"]],
            ["Payment:", sale["payment_method"], "Items:", str(sum(i["quantity"] for i in items))],
        ],
        colWidths=[28 * mm, 60 * mm, 24 * mm, 62 * mm],
    )
    meta_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f0fdf4")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#bbf7d0")),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
            ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#166534")),
            ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#166534")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    elements.append(meta_table)
    elements.append(Paragraph("Itemized Bill", heading_style))

    table_data: list[list[str]] = [["#", "Product", "Category", "Rate", "Qty", "Amount"]]
    for idx, item in enumerate(items, start=1):
        table_data.append([
            str(idx),
            item["product_name"],
            item["category"],
            f"{currency}{item['price']:.2f}",
            str(item["quantity"]),
            f"{currency}{item['line_total']:.2f}",
        ])

    item_table = Table(
        table_data,
        colWidths=[10 * mm, 62 * mm, 36 * mm, 24 * mm, 14 * mm, 28 * mm],
        repeatRows=1,
    )
    item_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#166534")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (0, 0), (0, -1), "CENTER"),
            ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    elements.append(item_table)
    elements.append(Spacer(1, 10))

    summary_table = Table(
        [
            ["Subtotal", f"{currency}{sale['subtotal']:.2f}"],
            [f"Discount ({sale['discount_percent']:.1f}%)", f"-{currency}{sale['discount_amount']:.2f}"],
            ["Grand Total", f"{currency}{sale['total_amount']:.2f}"],
        ],
        colWidths=[136 * mm, 38 * mm],
    )
    summary_table.setStyle(
        TableStyle([
            ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
            ("FONTSIZE", (0, 0), (-1, 1), 9.5),
            ("FONTSIZE", (0, 2), (-1, 2), 11.5),
            ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"),
            ("TEXTCOLOR", (0, 2), (-1, 2), colors.HexColor("#14532d")),
            ("LINEABOVE", (0, 2), (-1, 2), 1, colors.HexColor("#166534")),
            ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#f0fdf4")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 18))
    elements.append(
        Paragraph(
            "Thank you for shopping at GreenLeaf Grocers! Freshness guaranteed every day.",
            ParagraphStyle("Footer", parent=styles["Normal"], fontSize=9, alignment=1, textColor=colors.HexColor("#64748b")),
        )
    )

    doc.build(elements)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Bonus: optional email alert helper for low-stock items
# ---------------------------------------------------------------------------

def send_low_stock_email(low_stock_items: list[dict[str, Any]]) -> tuple[bool, str]:
    """Send a low-stock summary email if SMTP is configured; otherwise dry-run."""
    host = current_app.config.get("SMTP_HOST", "")
    recipient = current_app.config.get("ALERT_RECIPIENT_EMAIL", "")
    if not low_stock_items:
        return True, "No low-stock items to alert about."

    lines = [
        f"- {p['name']} ({p['category']}): {p['stock_qty']} {p.get('unit', 'pcs')} left "
        f"(reorder at {p['reorder_level']})"
        for p in low_stock_items
    ]
    body = "GreenLeaf Grocers Low-Stock Alert:\n\n" + "\n".join(lines)

    if not host or not recipient:
        return False, "SMTP is not configured (set SMTP_HOST & ALERT_RECIPIENT_EMAIL). Preview generated."

    msg = EmailMessage()
    msg["Subject"] = f"[GreenLeaf Alert] {len(low_stock_items)} Low-Stock Product(s)"
    msg["From"] = current_app.config.get("SMTP_USER") or "alerts@greenleafgrocers.local"
    msg["To"] = recipient
    msg.set_content(body)

    with smtplib.SMTP(host, current_app.config.get("SMTP_PORT", 587), timeout=10) as server:
        server.starttls()
        user = current_app.config.get("SMTP_USER", "")
        pwd = current_app.config.get("SMTP_PASSWORD", "")
        if user and pwd:
            server.login(user, pwd)
        server.send_message(msg)
    return True, f"Sent low-stock alert for {len(low_stock_items)} item(s) to {recipient}."
