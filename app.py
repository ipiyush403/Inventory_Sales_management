"""Entry point for the GreenLeaf Grocers web application."""

from __future__ import annotations

import os

from greenleaf import create_app

app = create_app()


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "1") == "1"
    host = os.environ.get("HOST", "127.0.0.1" if debug else "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    app.run(host=host, port=port, debug=debug)
