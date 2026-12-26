import logging

from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from sqlalchemy import text

from backend.config import Config
from backend.database import db
from backend.routes.api import api


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    app.config.setdefault("DRY_THRESHOLD", 30)
    app.config.setdefault("TARGET_THRESHOLD", 65)
    app.config.setdefault("DEVICE_TOKEN", "")
    CORS(app, origins=app.config["CORS_ORIGINS"])
    db.init_app(app)
    JWTManager(app)
    app.register_blueprint(api)

    @app.get("/api/health")
    def health():
        try:
            db.session.execute(text("SELECT 1"))
        except Exception:
            app.logger.exception("Database health check failed")
            return jsonify({"status": "error", "database": "unavailable"}), 503
        return jsonify({"status": "ok", "database": "connected"})

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"error": "Not found."}), 404

    with app.app_context():
        from backend import models  # noqa: F401

        db.create_all()

    from backend.services.mqtt_service import start_mqtt

    start_mqtt(app)
    return app


logging.basicConfig(level=logging.INFO)
app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
