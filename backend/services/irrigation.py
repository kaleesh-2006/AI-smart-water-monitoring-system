from datetime import datetime, timezone

from flask import current_app

from backend.database import db
from backend.models import Alert, IrrigationHistory, PumpStatus, WaterUsage
from backend.services.mqtt_service import publish_pump_command


def current_pump():
    pump = PumpStatus.query.order_by(PumpStatus.id.desc()).first()
    if pump is None:
        pump = PumpStatus(is_on=False, mode="auto", reason="System startup")
        db.session.add(pump)
        db.session.flush()
    return pump


def set_pump(is_on, mode, reason):
    pump = current_pump()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if pump.is_on == is_on and pump.mode == mode:
        pump.reason = reason
        db.session.commit()
        return pump

    if is_on:
        session = IrrigationHistory(
            started_at=now, mode=mode, reason=reason, water_liters=0
        )
        db.session.add(session)
    elif pump.is_on:
        session = (
            IrrigationHistory.query.filter_by(ended_at=None)
            .order_by(IrrigationHistory.id.desc())
            .first()
        )
        if session:
            duration = max(0, int((now - session.started_at).total_seconds()))
            flow = current_app.config["PUMP_FLOW_LITERS_PER_MINUTE"]
            session.ended_at = now
            session.duration_seconds = duration
            session.water_liters = duration * flow / 60
            db.session.add(
                WaterUsage(liters=session.water_liters, irrigation_id=session.id)
            )
            db.session.add(
                Alert(
                    kind="irrigation_complete",
                    message=(
                        f"Irrigation finished: {duration} seconds, "
                        f"about {session.water_liters:.1f} L used."
                    ),
                )
            )

    pump.is_on = is_on
    pump.mode = mode
    pump.reason = reason
    db.session.commit()
    publish_pump_command(is_on)
    return pump
