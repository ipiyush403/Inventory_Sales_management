"""Blueprint registration for GreenLeaf Grocers."""

from flask import Flask


def register_blueprints(app: Flask) -> None:
    from greenleaf.routes.auth import auth_bp
    from greenleaf.routes.billing import billing_bp
    from greenleaf.routes.dashboard import dashboard_bp
    from greenleaf.routes.products import products_bp
    from greenleaf.routes.reports import reports_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(billing_bp)
    app.register_blueprint(reports_bp)
