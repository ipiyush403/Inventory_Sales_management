"""GreenLeaf Grocers Flask application factory."""

from __future__ import annotations

from typing import Type

from flask import Flask, render_template, session

from config import Config
from greenleaf import database
from greenleaf.models import ProductModel
from greenleaf.routes import register_blueprints


def create_app(config_object: Type[Config] | Config = Config) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )
    app.config.from_object(config_object)

    # Ensure database schema exists
    database.init_app(app)

    # Register blueprints
    register_blueprints(app)

    # Lightweight healthcheck endpoint for container/cloud orchestration
    @app.get("/health")
    def health():
        database.get_db().execute("SELECT 1").fetchone()
        return {"status": "ok"}, 200

    # Jinja template filters
    @app.template_filter("currency")
    def format_currency(value: float | int | None) -> str:
        symbol = app.config.get("CURRENCY_SYMBOL", "₹")
        try:
            amount = float(value or 0.0)
        except (TypeError, ValueError):
            amount = 0.0
        return f"{symbol}{amount:,.2f}"

    @app.template_filter("num")
    def format_num(value: float | int | None) -> str:
        try:
            return f"{int(value or 0):,}"
        except (TypeError, ValueError):
            return "0"

    # Global template context (user session, alert badge counts, store metadata)
    @app.context_processor
    def inject_globals() -> dict:
        alert_low_count = 0
        alert_exp_count = 0
        if session.get("user_id") and session.get("role") == "admin":
            db = database.get_db()
            alert_low_count = len(ProductModel.get_low_stock(db))
            alert_exp_count = len(
                ProductModel.get_expiring(db, within_days=app.config["EXPIRY_ALERT_DAYS"])
            )
        return {
            "store_name": app.config["STORE_NAME"],
            "currency_symbol": app.config["CURRENCY_SYMBOL"],
            "expiry_alert_days": app.config["EXPIRY_ALERT_DAYS"],
            "slow_moving_days": app.config["SLOW_MOVING_DAYS"],
            "alert_low_count": alert_low_count,
            "alert_exp_count": alert_exp_count,
            "alert_total_count": alert_low_count + alert_exp_count,
            "current_role": session.get("role"),
            "current_username": session.get("username"),
            "current_full_name": session.get("full_name"),
        }

    # Friendly error handlers
    @app.errorhandler(403)
    def forbidden(_err: Exception):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_err: Exception):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def too_large(_err: Exception):
        return render_template("errors/500.html", message="Uploaded file is too large (max 5 MB)."), 413

    @app.errorhandler(500)
    def server_error(_err: Exception):
        return render_template("errors/500.html"), 500

    return app
