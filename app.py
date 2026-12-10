"""
SmartOps: AI-powered customer follow-up intelligence for African SMEs.

Run it:   python app.py
Test it:  pytest
"""
import os
import secrets

from flask import Flask, jsonify, redirect, render_template, request, url_for
from flask_login import LoginManager

import risk
from models import User, db

try:  # optional: loads settings from a .env file if python-dotenv is installed
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

login_manager = LoginManager()
login_manager.login_message = "Please log in to continue."
login_manager.login_message_category = "info"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


@login_manager.unauthorized_handler
def unauthorized():
    if request.path.startswith("/api/"):
        return jsonify(error="Please log in first."), 401
    return redirect(url_for("web.login", next=request.full_path.rstrip("?")))


def _database_url():
    url = os.environ.get("DATABASE_URL", "sqlite:///smartops.db")
    # Some hosts (Render, Railway) give "postgres://", SQLAlchemy wants "postgresql://"
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


def create_app(test_config=None):
    app = Flask(__name__)
    production = os.environ.get("SMARTOPS_ENV") == "production"

    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI=_database_url(),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        RISK_HIGH_DAYS=int(os.environ.get("RISK_HIGH_DAYS", risk.DEFAULT_HIGH_DAYS)),
        RISK_MEDIUM_DAYS=int(os.environ.get("RISK_MEDIUM_DAYS", risk.DEFAULT_MEDIUM_DAYS)),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=production,
        MAX_CONTENT_LENGTH=1024 * 1024,  # refuse request bodies over 1 MB
    )
    if production and not os.environ.get("SECRET_KEY"):
        raise RuntimeError("Set SECRET_KEY before running in production.")
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)

    from api import api
    from web import web
    app.register_blueprint(web)
    app.register_blueprint(api)

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    def error_page(status, title, message):
        if request.path.startswith("/api/"):
            return jsonify(error=message), status
        return render_template("error.html", status=status, title=title, message=message), status

    @app.errorhandler(400)
    def bad_request(_):
        return error_page(400, "That did not work",
                          "The form expired or was not valid. Go back, refresh the page and try again.")

    @app.errorhandler(404)
    def not_found(_):
        return error_page(404, "Page not found", "We could not find what you were looking for.")

    @app.errorhandler(405)
    def method_not_allowed(_):
        return error_page(405, "Not allowed", "That action is not allowed here.")

    @app.errorhandler(413)
    def too_large(_):
        return error_page(413, "Too large", "That request is too large.")

    @app.errorhandler(500)
    def server_error(_):
        return error_page(500, "Something went wrong", "Something went wrong on our side. Please try again.")

    with app.app_context():
        db.create_all()

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=int(os.environ.get("PORT", 5000)))
