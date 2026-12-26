from datetime import datetime, timezone

from flask import current_app

from backend.database import db
from backend.models import Alert, SensorReading
from backend.services.irrigation import current_pump, set_pump


def save_reading(payload, simulated=False):
    required = ("soil_moisture", "temperature", "humidity")
    if not isinstance(payload, dict) or any(key not in payload for key in required):
        raise ValueError("soil_moisture, temperature, and humidity are required")
    try:
        values = {key: float(payload[key]) for key in required}
    except (TypeError, ValueError) as exc:
        raise ValueError("Sensor values must be numbers") from exc
    if not 0 <= values["soil_moisture"] <= 100:
        raise ValueError("soil_moisture must be between 0 and 100")
    if not -20 <= values["temperature"] <= 80:
        raise ValueError("temperature must be between -20 and 80 Celsius")
    if not 0 <= values["humidity"] <= 100:
        raise ValueError("humidity must be between 0 and 100")

    reading = SensorReading(**values, simulated=simulated)
    db.session.add(reading)

    pump = current_pump()
    if pump.mode == "auto":
        dry_threshold = float(current_app.config.get("DRY_THRESHOLD", 30))
        target_threshold = float(current_app.config.get("TARGET_THRESHOLD", 65))
        if values["soil_moisture"] < dry_threshold and not pump.is_on:
            set_pump(True, "auto", "Soil moisture below dry threshold")
        elif values["soil_moisture"] >= target_threshold and pump.is_on:
            set_pump(False, "auto", "Target soil moisture reached")

    if values["soil_moisture"] < 20:
        _alert_once("low_moisture", "Soil moisture is critically low.")
    if values["temperature"] > 38:
        _alert_once("high_temperature", "High temperature detected (>38 C).")
    db.session.commit()
    return reading


def _alert_once(kind, message):
    alert = Alert.query.filter_by(kind=kind, acknowledged=False).first()
    if alert is None:
        db.session.add(Alert(kind=kind, message=message))


def ensure_simulated_reading():
    if not current_app.config["SIMULATOR_ENABLED"]:
        return
    latest_real = (
        SensorReading.query.filter_by(simulated=False)
        .order_by(SensorReading.created_at.desc())
        .first()
    )
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if latest_real and (
        now - latest_real.created_at
    ).total_seconds() <= current_app.config["SENSOR_STALE_SECONDS"]:
        return
    latest = SensorReading.query.order_by(SensorReading.created_at.desc()).first()
    stale = latest is None or (now - latest.created_at).total_seconds() > current_app.config[
        "SIMULATOR_INTERVAL_SECONDS"
    ]
    if not stale:
        return
    previous = latest.soil_moisture if latest else 52
    # Deterministic gradual drying keeps the demo reproducible without pretending
    # a simulated value came from attached hardware.
    moisture = max(12, previous - 0.8)
    save_reading(
        {
            "soil_moisture": moisture,
            "temperature": 24.5,
            "humidity": 58,
        },
        simulated=True,
    )
