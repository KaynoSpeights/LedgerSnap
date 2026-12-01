import os

from flask import Flask, flash, redirect, render_template, url_for
from flask_login import current_user
from flask_wtf.csrf import CSRFError
from sqlalchemy import inspect, text

from config import Config
from extensions import csrf, db, login_manager
from models import User
from routes import register_routes


def create_app(config_object=Config):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_object)
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], mode=0o700, exist_ok=True)
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    register_routes(app)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @app.context_processor
    def inject_business():
        return {"business": current_user.business if current_user.is_authenticated else None}

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        flash("Your form expired. Please try again.", "error")
        return redirect(url_for("main.home"))

    @app.errorhandler(413)
    def too_large(_error):
        flash("That file exceeds the 10 MB upload limit.", "error")
        return redirect(url_for("receipts.index"))

    @app.cli.command("init-db")
    def init_db():
        db.create_all()
        print("LedgerSnap database tables are ready.")

    with app.app_context():
        db.create_all()
        _migrate_demo_columns()
    return app


def _migrate_demo_columns():
    additions = {
        "user": {
            "display_name": "VARCHAR(120)",
        },
        "business": {
            "business_type": "VARCHAR(80) NOT NULL DEFAULT 'General business'",
            "description": "TEXT",
            "is_demo": "BOOLEAN NOT NULL DEFAULT FALSE",
        },
        "receipt": {
            "is_demo_sample": "BOOLEAN NOT NULL DEFAULT FALSE",
        },
        "ai_conversation": {
            "session_token": "VARCHAR(64)",
        },
    }
    inspector = inspect(db.engine)
    with db.engine.begin() as connection:
        for table, columns in additions.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in existing:
                    connection.execute(text(
                        'ALTER TABLE "{}" ADD COLUMN "{}" {}'.format(table, name, definition)
                    ))


app = create_app()

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "0") == "1")
