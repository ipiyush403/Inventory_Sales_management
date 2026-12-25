"""Product CRUD, search/filter, CSV import, and supplier management (admin only)."""

from __future__ import annotations

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from greenleaf.database import get_db
from greenleaf.models import ProductModel, SupplierModel
from greenleaf.utils import (
    DEFAULT_CATEGORIES,
    ValidationError,
    parse_products_csv,
    roles_required,
    rows_to_csv_bytes,
    validate_email,
    validate_phone,
    validate_product_payload,
)

products_bp = Blueprint("products", __name__)


@products_bp.route("/products")
@roles_required("admin")
def list_products():
    db = get_db()
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()

    products = ProductModel.search(
        db,
        query=query,
        category=category,
        status=status,
        expiry_days=current_app.config["EXPIRY_ALERT_DAYS"],
    )
    categories = ProductModel.list_categories(db)
    return render_template(
        "products/list.html",
        products=products,
        categories=categories,
        query=query,
        selected_category=category,
        selected_status=status,
    )


@products_bp.route("/products/new", methods=["GET", "POST"])
@roles_required("admin")
def create_product():
    db = get_db()
    suppliers = SupplierModel.list_all(db)
    categories = sorted(set(DEFAULT_CATEGORIES) | set(ProductModel.list_categories(db)))

    if request.method == "POST":
        try:
            data = validate_product_payload(request.form)
            ProductModel.create(db, data)
            flash(f"Product '{data['name']}' added successfully.", "success")
            return redirect(url_for("products.list_products"))
        except ValidationError as exc:
            flash(str(exc), "danger")
            return (
                render_template(
                    "products/form.html",
                    product=dict(request.form),
                    suppliers=suppliers,
                    categories=categories,
                    is_edit=False,
                ),
                400,
            )

    return render_template(
        "products/form.html",
        product={},
        suppliers=suppliers,
        categories=categories,
        is_edit=False,
    )


@products_bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def edit_product(product_id: int):
    db = get_db()
    product = ProductModel.get_by_id(db, product_id)
    if not product:
        flash("Product not found.", "warning")
        return redirect(url_for("products.list_products"))

    suppliers = SupplierModel.list_all(db)
    categories = sorted(set(DEFAULT_CATEGORIES) | set(ProductModel.list_categories(db)))

    if request.method == "POST":
        try:
            data = validate_product_payload(request.form)
            ProductModel.update(db, product_id, data)
            flash(f"Product '{data['name']}' updated.", "success")
            return redirect(url_for("products.list_products"))
        except ValidationError as exc:
            flash(str(exc), "danger")
            merged = {**product, **dict(request.form)}
            return (
                render_template(
                    "products/form.html",
                    product=merged,
                    suppliers=suppliers,
                    categories=categories,
                    is_edit=True,
                ),
                400,
            )

    return render_template(
        "products/form.html",
        product=product,
        suppliers=suppliers,
        categories=categories,
        is_edit=True,
    )


@products_bp.route("/products/<int:product_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_product(product_id: int):
    db = get_db()
    try:
        ProductModel.delete(db, product_id)
        flash("Product deleted.", "success")
    except ValidationError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("products.list_products"))


@products_bp.route("/products/import", methods=["GET", "POST"])
@roles_required("admin")
def import_products():
    db = get_db()
    import_summary = None

    if request.method == "POST":
        file = request.files.get("csv_file")
        if not file or not file.filename:
            flash("Please choose a CSV file to upload.", "danger")
            return render_template("products/import.html", summary=None), 400
        if not file.filename.lower().endswith(".csv"):
            flash("Only .csv files are supported.", "danger")
            return render_template("products/import.html", summary=None), 400

        try:
            valid_rows, parse_errors = parse_products_csv(file.read())
            inserted, updated, db_errors = ProductModel.bulk_import(db, valid_rows)
            all_errors = parse_errors + db_errors
            import_summary = {
                "inserted": inserted,
                "updated": updated,
                "errors": all_errors,
            }
            if inserted or updated:
                flash(
                    f"Import complete: {inserted} added, {updated} updated"
                    + (f", {len(all_errors)} row(s) skipped." if all_errors else "."),
                    "success" if not all_errors else "warning",
                )
            else:
                flash("No valid products were imported. Check the errors below.", "danger")
        except ValidationError as exc:
            flash(str(exc), "danger")
            return render_template("products/import.html", summary=None), 400

    return render_template("products/import.html", summary=import_summary)


@products_bp.route("/products/import/template")
@roles_required("admin")
def download_import_template():
    csv_bytes = rows_to_csv_bytes(
        ["sku", "name", "category", "unit_price", "cost_price", "stock_qty", "reorder_level", "unit", "expiry_date", "supplier"],
        [
            ["GL-901", "Organic Alphonso Mangoes", "Fruits & Vegetables", "240.00", "175.00", "35", "10", "kg", "2027-01-12", "FreshFarm Produce"],
            ["GL-902", "Almond Milk Unsweetened 1L", "Beverages", "210.00", "150.00", "20", "8", "pack", "2027-06-30", "GreenSip Beverages"],
        ],
    )
    return Response(
        csv_bytes,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=greenleaf_products_template.csv"},
    )


# ---------------------------------------------------------------------------
# Suppliers CRUD
# ---------------------------------------------------------------------------

@products_bp.route("/suppliers", methods=["GET", "POST"])
@roles_required("admin")
def suppliers():
    db = get_db()
    if request.method == "POST":
        action = request.form.get("action", "create")
        try:
            if action == "create":
                name = request.form.get("name", "").strip()
                phone = validate_phone(request.form.get("phone"), required=True)
                email = validate_email(request.form.get("email"), required=False)
                address = request.form.get("address", "").strip()
                SupplierModel.create(db, name=name, phone=phone, email=email, address=address)
                flash(f"Supplier '{name}' added.", "success")
            elif action == "update":
                sid = int(request.form.get("supplier_id", "0"))
                name = request.form.get("name", "").strip()
                phone = validate_phone(request.form.get("phone"), required=True)
                email = validate_email(request.form.get("email"), required=False)
                address = request.form.get("address", "").strip()
                SupplierModel.update(db, sid, name=name, phone=phone, email=email, address=address)
                flash(f"Supplier '{name}' updated.", "success")
            elif action == "delete":
                sid = int(request.form.get("supplier_id", "0"))
                SupplierModel.delete(db, sid)
                flash("Supplier removed.", "success")
            return redirect(url_for("products.suppliers"))
        except (ValueError, ValidationError) as exc:
            flash(str(exc), "danger")

    supplier_list = SupplierModel.list_all(db)
    return render_template("products/suppliers.html", suppliers=supplier_list)
