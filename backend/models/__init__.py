from backend.database import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now())


class SensorReading(db.Model):
    __tablename__ = "sensor_readings"

    id = db.Column(db.Integer, primary_key=True)
    soil_moisture = db.Column(db.Float, nullable=False)
    temperature = db.Column(db.Float, nullable=False)
    humidity = db.Column(db.Float, nullable=False)
    simulated = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now(), index=True)


class PumpStatus(db.Model):
    __tablename__ = "pump_status"

    id = db.Column(db.Integer, primary_key=True)
    is_on = db.Column(db.Boolean, nullable=False, default=False)
    mode = db.Column(db.String(16), nullable=False, default="auto")
    reason = db.Column(db.String(255), nullable=False, default="System startup")
    updated_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now(), onupdate=db.func.now())


class IrrigationHistory(db.Model):
    __tablename__ = "irrigation_history"

    id = db.Column(db.Integer, primary_key=True)
    started_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now(), index=True)
    ended_at = db.Column(db.DateTime)
    duration_seconds = db.Column(db.Integer)
    water_liters = db.Column(db.Float, nullable=False, default=0)
    mode = db.Column(db.String(16), nullable=False)
    reason = db.Column(db.String(255), nullable=False)


class WaterUsage(db.Model):
    __tablename__ = "water_usage"

    id = db.Column(db.Integer, primary_key=True)
    liters = db.Column(db.Float, nullable=False)
    irrigation_id = db.Column(
        db.Integer, db.ForeignKey("irrigation_history.id", ondelete="SET NULL")
    )
    recorded_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now(), index=True)


class CropRecommendation(db.Model):
    __tablename__ = "crop_recommendations"

    id = db.Column(db.Integer, primary_key=True)
    crop = db.Column(db.String(100), nullable=False)
    explanation = db.Column(db.String(500), nullable=False)
    model_type = db.Column(db.String(32), nullable=False, default="rule-based fallback")
    created_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now())


class Alert(db.Model):
    __tablename__ = "alerts"

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(32), nullable=False, index=True)
    message = db.Column(db.String(500), nullable=False)
    acknowledged = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now(), index=True)
