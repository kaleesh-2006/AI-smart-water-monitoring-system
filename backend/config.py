import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "development-only-change-me")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "development-jwt-change-me")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=12)
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL"
    ) or "sqlite:///agripulse_dev.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    CORS_ORIGINS = os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    MQTT_BROKER = os.getenv("MQTT_BROKER", "")
    MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
    MQTT_USERNAME = os.getenv("MQTT_USERNAME", "")
    MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")
    MQTT_CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "agripulse-backend")
    MQTT_SENSOR_TOPIC = os.getenv("MQTT_SENSOR_TOPIC", "agripulse/sensors")
    MQTT_COMMAND_TOPIC = os.getenv("MQTT_COMMAND_TOPIC", "agripulse/pump/command")
    SIMULATOR_ENABLED = os.getenv("SIMULATOR_ENABLED", "true").lower() == "true"
    SIMULATOR_INTERVAL_SECONDS = int(os.getenv("SIMULATOR_INTERVAL_SECONDS", "15"))
    WEATHER_LATITUDE = os.getenv("WEATHER_LATITUDE", "")
    WEATHER_LONGITUDE = os.getenv("WEATHER_LONGITUDE", "")
    PUMP_FLOW_LITERS_PER_MINUTE = float(
        os.getenv("PUMP_FLOW_LITERS_PER_MINUTE", "8")
    )
    SENSOR_STALE_SECONDS = int(os.getenv("SENSOR_STALE_SECONDS", "120"))
    DRY_THRESHOLD = float(os.getenv("DRY_THRESHOLD", "30"))
    TARGET_THRESHOLD = float(os.getenv("TARGET_THRESHOLD", "65"))
    DEVICE_TOKEN = os.getenv("DEVICE_TOKEN", "")
