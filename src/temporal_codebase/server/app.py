"""
Flask application factory and server launcher.

Usage (from CLI):
    temporal serve
    temporal serve --port 8080
    temporal serve --data path/to/snapshots --no-browser
"""

from __future__ import annotations

import os
import threading
import webbrowser

from flask import Flask, send_from_directory


def create_app(data_dir: str) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__, static_folder=None)
    app.config["DATA_DIR"] = os.path.abspath(data_dir)

    # Register API blueprint.
    from temporal_codebase.server.api import api
    app.register_blueprint(api)

    # Resolve the web assets directory (alongside this file: ../web/).
    web_dir = os.path.join(os.path.dirname(__file__), "..", "web")
    web_dir = os.path.abspath(web_dir)

    @app.get("/")
    def index():
        return send_from_directory(web_dir, "index.html")

    @app.get("/<path:filename>")
    def static_files(filename: str):
        return send_from_directory(web_dir, filename)

    return app


def serve(data_dir: str, port: int = 5000, open_browser: bool = True) -> None:
    """Start the development server."""
    app = create_app(data_dir)

    url = f"http://localhost:{port}"
    print(f"\n  Temporal Codebase Evolution — Visual UI")
    print(f"  Data directory : {data_dir}")
    print(f"  Serving at     : {url}")
    print(f"  Press Ctrl+C to stop.\n")

    if open_browser:
        def _open() -> None:
            import time
            time.sleep(0.8)
            webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()

    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
