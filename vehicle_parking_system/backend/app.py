import os
from flask import Flask

from extensions import db, cache, mail   # db, cache, mail instances
from views import main                   # Blueprint with all routes


def create_app():
    app = Flask(__name__)

    # ==========================
    # Secret key for sessions
    # ==========================
    app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "your_secret_key")

    # ==========================
    # Database Configuration
    # ==========================
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL",
        "sqlite:///parking.db"  # Default DB (file in project folder)
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # ==========================
    # Redis / Celery Configuration
    # ==========================
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    app.config.setdefault("REDIS_URL", redis_url)

    # (kept for compatibility if anything still reads these)
    app.config.setdefault("CELERY_BROKER_URL", redis_url)
    app.config.setdefault("CELERY_RESULT_BACKEND", redis_url)

    # ==========================
    # Cache Configuration
    # ==========================
    # Using Flask-Caching with in-memory cache for local development
    app.config.setdefault("CACHE_TYPE", "SimpleCache")
    app.config.setdefault("CACHE_DEFAULT_TIMEOUT", 300)

    # ==========================
    # Mail Configuration
    # ==========================
    app.config["MAIL_SERVER"] = "smtp.gmail.com"
    app.config["MAIL_PORT"] = 587
    app.config["MAIL_USE_TLS"] = True

    # Gmail account + app password you created
    app.config["MAIL_USERNAME"] = "fvfju195@gmail.com"
    app.config["MAIL_PASSWORD"] = "pjclfqjxkqoxboiz"

    # ✅ Default sender so Flask-Mail knows the "From" address
    app.config["MAIL_DEFAULT_SENDER"] = app.config["MAIL_USERNAME"]

    # ==========================
    # Init Extensions
    # ==========================
    db.init_app(app)
    cache.init_app(app)
    mail.init_app(app)

    # Register Blueprints
    app.register_blueprint(main)

    # Auto-create tables (handy for dev)
    with app.app_context():
        db.create_all()

    return app


# Global app instance for WSGI / CLI / seed_data.py
app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
