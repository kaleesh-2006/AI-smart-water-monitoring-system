import csv
import io
import re
from datetime import datetime, timedelta, timezone

import requests
from flask import Blueprint, Response, current_app, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    get_jwt_identity,
    jwt_required,
)
from werkzeug.security import check_password_hash, generate_password_hash

from backend.database import db
from backend.models import (
    Alert,
    CropRecommendation,
    IrrigationHistory,
    SensorReading,
    User,
    WaterUsage,
)
from backend.ml.recommendations import recommend_crop
from backend.services.irrigation import current_pump, set_pump
from backend.services.sensor_service import ensure_simulated_reading, save_reading

api = Blueprint("api", __name__, url_prefix="/api")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def error(message, status=400):
    return jsonify({"error": message}), status


@api.post("/auth/register")
def register():
    body = request.get_json(silent=True) or {}
    name = str(body.get("name", "")).strip()
    email = str(body.get("email", "")).strip().lower()
    password = body.get("password", "")
    if not name or len(name) > 120 or not EMAIL_RE.match(email):
        return error("Provide a name and valid email address.")
    if not isinstance(password, str) or len(password) < 8:
        return error("Password must be at least 8 characters.")
    if User.query.filter_by(email=email).first():
        return error("An account with this email already exists.", 409)
    user = User(name=name, email=email, password_hash=generate_password_hash(password))
    db.session.add(user)
    db.session.commit()
    return jsonify({"access_token": create_access_token(identity=str(user.id)), "user": _user(user)}), 201


@api.post("/auth/login")
def login():
    body = request.get_json(silent=True) or {}
    email = str(body.get("email", "")).strip().lower()
    password = body.get("password", "")
    user = User.query.filter_by(email=email).first()
    if not user or not isinstance(password, str) or not check_password_hash(
        user.password_hash, password
    ):
        return error("Invalid email or password.", 401)
    return jsonify({"access_token": create_access_token(identity=str(user.id)), "user": _user(user)})


@api.get("/auth/me")
@jwt_required()
def me():
    user = db.session.get(User, int(get_jwt_identity()))
    if user is None:
        return error("User not found.", 404)
    return jsonify({"user": _user(user)})


@api.get("/dashboard")
@jwt_required()
def dashboard():
    ensure_simulated_reading()
    reading = SensorReading.query.order_by(SensorReading.created_at.desc()).first()
    latest_real = (
        SensorReading.query.filter_by(simulated=False)
        .order_by(SensorReading.created_at.desc())
        .first()
    )
    pump = current_pump()
    today = datetime.now(timezone.utc).replace(tzinfo=None).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    liters = (
        db.session.query(db.func.coalesce(db.func.sum(WaterUsage.liters), 0))
        .filter(WaterUsage.recorded_at >= today)
        .scalar()
    )
    stale = not latest_real or (
        datetime.now(timezone.utc).replace(tzinfo=None) - latest_real.created_at
    ).total_seconds() > current_app.config["SENSOR_STALE_SECONDS"]
    if latest_real and stale and not Alert.query.filter_by(
        kind="sensor_disconnected", acknowledged=False
    ).first():
        db.session.add(
            Alert(
                kind="sensor_disconnected",
                message="No ESP32 sensor reading has arrived within the connection timeout.",
            )
        )
        db.session.commit()
    return jsonify(
        {
            "reading": _reading(reading) if reading else None,
            "pump": {"is_on": pump.is_on, "mode": pump.mode, "reason": pump.reason},
            "water_today_liters": round(float(liters), 2),
            "sensor_connected": bool(reading and not stale and not reading.simulated),
            "simulated": bool(reading and reading.simulated),
            "irrigation_status": "Irrigating" if pump.is_on else "Monitoring",
            "thresholds": {
                "dry": current_app.config.get("DRY_THRESHOLD", 30),
                "target": current_app.config.get("TARGET_THRESHOLD", 65),
            },
        }
    )


@api.get("/sensors")
@jwt_required()
def sensors():
    ensure_simulated_reading()
    limit = min(max(request.args.get("limit", 50, type=int), 1), 500)
    readings = SensorReading.query.order_by(SensorReading.created_at.desc()).limit(limit).all()
    return jsonify({"readings": [_reading(item) for item in reversed(readings)]})


@api.post("/sensors")
@jwt_required(optional=True)
def ingest_sensor():
    token = current_app.config.get("DEVICE_TOKEN", "")
    device_authenticated = token and request.headers.get("X-Device-Token") == token
    if not get_jwt_identity() and not device_authenticated:
        return error("Invalid device credentials.", 401)
    try:
        reading = save_reading(request.get_json(silent=True), simulated=False)
    except ValueError as exc:
        return error(str(exc))
    return jsonify({"reading": _reading(reading)}), 201


@api.get("/irrigation")
@jwt_required()
def irrigation_history():
    items = IrrigationHistory.query.order_by(IrrigationHistory.started_at.desc()).limit(100).all()
    return jsonify(
        {
            "pump": _pump(current_pump()),
            "sessions": [
                {
                    "id": item.id,
                    "started_at": _iso(item.started_at),
                    "ended_at": _iso(item.ended_at),
                    "duration_seconds": item.duration_seconds,
                    "water_liters": round(item.water_liters, 2),
                    "mode": item.mode,
                    "reason": item.reason,
                }
                for item in items
            ],
        }
    )


@api.post("/irrigation/control")
@jwt_required()
def control_pump():
    body = request.get_json(silent=True) or {}
    command = body.get("pump")
    if command not in ("on", "off", "auto"):
        return error("pump must be 'on', 'off', or 'auto'.")
    if command == "auto":
        pump = set_pump(False, "auto", "Automatic mode enabled")
        # Restore automatic operation from the most recent reading.
        latest = SensorReading.query.order_by(SensorReading.created_at.desc()).first()
        if latest and latest.soil_moisture < current_app.config.get("DRY_THRESHOLD", 30):
            pump = set_pump(True, "auto", "Soil moisture below dry threshold")
        return jsonify({"pump": _pump(pump)})
    pump = set_pump(command == "on", "manual", "Manual control")
    return jsonify({"pump": _pump(pump)})


@api.get("/recommendations")
@jwt_required()
def recommendations():
    latest = SensorReading.query.order_by(SensorReading.created_at.desc()).first()
    if latest is None:
        ensure_simulated_reading()
        latest = SensorReading.query.order_by(SensorReading.created_at.desc()).first()
    crop, explanation = recommend_crop(latest)
    row = CropRecommendation(crop=crop, explanation=explanation)
    db.session.add(row)
    db.session.commit()
    return jsonify(
        {
            "crop": crop,
            "explanation": explanation,
            "model_type": "rule-based fallback",
            "irrigation_suggestion": (
                "Irrigate soon; soil moisture is below the configured dry threshold."
                if latest and latest.soil_moisture < 30
                else "Continue monitoring soil moisture; avoid watering without need."
            ),
            "based_on": _reading(latest) if latest else None,
        }
    )


@api.get("/weather")
@jwt_required()
def weather():
    lat = current_app.config["WEATHER_LATITUDE"]
    lon = current_app.config["WEATHER_LONGITUDE"]
    if not lat or not lon:
        return jsonify(
            {
                "available": False,
                "message": "Set WEATHER_LATITUDE and WEATHER_LONGITUDE to load a forecast.",
                "forecast": [],
            }
        )
    try:
        response = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "daily": "temperature_2m_max,relative_humidity_2m_mean,precipitation_probability_max",
                "timezone": "auto",
                "forecast_days": 5,
            },
            timeout=8,
        )
        response.raise_for_status()
        data = response.json()
        daily = data.get("daily", {})
        keys = (
            "time",
            "temperature_2m_max",
            "relative_humidity_2m_mean",
            "precipitation_probability_max",
        )
        if any(key not in daily for key in keys):
            raise ValueError("Weather provider returned incomplete forecast data")
        forecast = [
            {
                "date": daily["time"][index],
                "temperature_c": daily["temperature_2m_max"][index],
                "humidity_percent": daily["relative_humidity_2m_mean"][index],
                "rain_probability_percent": daily["precipitation_probability_max"][index],
            }
            for index in range(len(daily["time"]))
        ]
        return jsonify({"available": True, "forecast": forecast, "source": "Open-Meteo"})
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        current_app.logger.warning("Weather forecast unavailable: %s", exc)
        return jsonify(
            {
                "available": False,
                "message": "Weather data is currently unavailable; no rain is assumed.",
                "forecast": [],
            }
        ), 502


@api.get("/alerts")
@jwt_required()
def alerts():
    items = Alert.query.order_by(Alert.created_at.desc()).limit(100).all()
    return jsonify({"alerts": [_alert(item) for item in items]})


@api.post("/alerts/<int:alert_id>/acknowledge")
@jwt_required()
def acknowledge_alert(alert_id):
    alert = db.session.get(Alert, alert_id)
    if alert is None:
        return error("Alert not found.", 404)
    alert.acknowledged = True
    db.session.commit()
    return jsonify({"alert": _alert(alert)})


@api.get("/analytics")
@jwt_required()
def analytics():
    period = request.args.get("period", "week")
    days = {"day": 1, "week": 7, "month": 30}.get(period)
    if days is None:
        return error("period must be day, week, or month.")
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    readings = SensorReading.query.filter(SensorReading.created_at >= since).order_by(
        SensorReading.created_at.asc()
    ).all()
    usages = WaterUsage.query.filter(WaterUsage.recorded_at >= since).all()
    grouped = {}
    for usage in usages:
        key = usage.recorded_at.strftime("%Y-%m-%d")
        grouped[key] = grouped.get(key, 0) + usage.liters
    return jsonify(
        {
            "period": period,
            "water_by_day": [
                {"date": key, "liters": round(value, 2)}
                for key, value in sorted(grouped.items())
            ],
            "readings": [_reading(item) for item in readings],
            "totals": {
                "liters": round(sum(item.liters for item in usages), 2),
                "irrigation_sessions": IrrigationHistory.query.filter(
                    IrrigationHistory.started_at >= since
                ).count(),
            },
        }
    )


@api.get("/analytics/report.csv")
@jwt_required()
def download_report():
    items = IrrigationHistory.query.order_by(IrrigationHistory.started_at.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["started_at", "ended_at", "duration_seconds", "water_liters", "mode", "reason"]
    )
    for item in items:
        writer.writerow(
            [
                _iso(item.started_at),
                _iso(item.ended_at),
                item.duration_seconds,
                round(item.water_liters, 2),
                item.mode,
                item.reason,
            ]
        )
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=agripulse-irrigation.csv"},
    )


def _user(user):
    return {"id": user.id, "name": user.name, "email": user.email}


def _iso(value):
    return value.isoformat() + "Z" if value else None


def _reading(item):
    if not item:
        return None
    return {
        "id": item.id,
        "soil_moisture": round(item.soil_moisture, 1),
        "temperature": round(item.temperature, 1),
        "humidity": round(item.humidity, 1),
        "simulated": item.simulated,
        "created_at": _iso(item.created_at),
    }


def _pump(item):
    return {"is_on": item.is_on, "mode": item.mode, "reason": item.reason}


def _alert(item):
    return {
        "id": item.id,
        "kind": item.kind,
        "message": item.message,
        "acknowledged": item.acknowledged,
        "created_at": _iso(item.created_at),
    }


