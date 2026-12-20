"""PocketLedger AI — FYP1 local Flask application factory and server entry point."""
from __future__ import annotations

from flask import Flask, flash, redirect, request, url_for

from config import Config
from db.connection import close_db, init_db
from routes.dashboard import bp as dashboard_bp
from routes.expenses import bp as expenses_bp
from routes.funding import bp as funding_bp
from routes.helpers import get_csrf_token, json_error, verify_csrf, wants_json
from routes.receipts import bp as receipts_bp
from routes.semesters import bp as semesters_bp
from services.money_dates import (
    format_display_date,
    format_sen_to_rm,
    format_shortfall_label,
    sen_to_input_str,
)


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    Config.resolve_paths(app.config)

    init_db(app.config)
    app.teardown_appcontext(close_db)

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(semesters_bp)
    app.register_blueprint(receipts_bp)
    app.register_blueprint(expenses_bp)
    app.register_blueprint(funding_bp)

    app.jinja_env.filters["rm"] = format_sen_to_rm
    app.jinja_env.filters["rm_signed"] = lambda sen: format_sen_to_rm(sen, signed=True)
    app.jinja_env.filters["rm_input"] = sen_to_input_str
    app.jinja_env.filters["display_date"] = format_display_date
    app.jinja_env.filters["shortfall_label"] = format_shortfall_label

    @app.context_processor
    def inject_globals():
        return {"csrf_token": get_csrf_token}

    @app.before_request
    def check_csrf():
        if not verify_csrf():
            msg = "Your form session expired. Refresh the page and try again."
            if wants_json():
                return json_error({"code": "csrf_invalid", "message": msg}, 400)
            flash(msg, "error")
            return redirect(request.referrer or url_for("dashboard.home"))

    @app.errorhandler(413)
    def handle_file_too_large(_exc):
        limit_mb = int(app.config["MAX_CONTENT_LENGTH"]) // (1024 * 1024)
        msg = f"File exceeds the {limit_mb} MiB upload limit. Choose a smaller image or PDF."
        if wants_json():
            return json_error({"code": "file_too_large", "message": msg}, 413)
        flash(msg, "error")
        return redirect(url_for("receipts.new_scan")), 413

    return app


app = create_app()


if __name__ == "__main__":
    import os

    host = os.environ.get("POCKETLEDGER_HOST") or (
        "0.0.0.0" if os.environ.get("CODESPACES") else "127.0.0.1"
    )
    port = int(os.environ.get("PORT", "8000"))
    app.run(host=host, port=port, debug=False)
