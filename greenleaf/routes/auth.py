"""Authentication, role-based redirects, and admin user management."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from greenleaf.database import get_db
from greenleaf.models import UserModel
from greenleaf.utils import VALID_ROLES, ValidationError, roles_required

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        if session.get("role") == "admin":
            return redirect(url_for("dashboard.index"))
        return redirect(url_for("billing.pos"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or not password:
            flash("Please enter both username and password.", "danger")
            return render_template("auth/login.html", username=username), 400

        db = get_db()
        user = UserModel.authenticate(db, username, password)
        if not user:
            flash("Invalid username or password.", "danger")
            return render_template("auth/login.html", username=username), 401

        session.clear()
        session["user_id"] = user["user_id"]
        session["username"] = user["username"]
        session["full_name"] = user["full_name"]
        session["role"] = user["role"]

        flash(f"Welcome back, {user['full_name']}!", "success")
        if user["role"] == "admin":
            return redirect(url_for("dashboard.index"))
        return redirect(url_for("billing.pos"))

    return render_template("auth/login.html", username="")


@auth_bp.route("/logout", methods=["POST", "GET"])
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/users", methods=["GET", "POST"])
@roles_required("admin")
def manage_users():
    db = get_db()
    if request.method == "POST":
        action = request.form.get("action", "create")
        if action == "create":
            username = request.form.get("username", "").strip()
            full_name = request.form.get("full_name", "").strip()
            password = request.form.get("password", "")
            role = request.form.get("role", "cashier").strip()
            try:
                UserModel.create(db, username=username, password=password, role=role, full_name=full_name)
                flash(f"User '{username}' created as {role}.", "success")
                return redirect(url_for("auth.manage_users"))
            except ValidationError as exc:
                flash(str(exc), "danger")
        elif action == "delete":
            try:
                target_id = int(request.form.get("user_id", "0"))
                if target_id == session.get("user_id"):
                    raise ValidationError("You cannot delete your own active account.")
                UserModel.delete(db, target_id)
                flash("User deleted.", "success")
                return redirect(url_for("auth.manage_users"))
            except (ValueError, ValidationError) as exc:
                flash(str(exc), "danger")

    users = UserModel.list_all(db)
    return render_template("auth/users.html", users=users, roles=VALID_ROLES)
