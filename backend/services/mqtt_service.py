import json
import logging
import threading

import paho.mqtt.client as mqtt
from flask import current_app

logger = logging.getLogger(__name__)
_client = None
_lock = threading.Lock()


def publish_pump_command(is_on):
    client = _client
    if client and client.is_connected():
        result = client.publish(
            current_app.config["MQTT_COMMAND_TOPIC"],
            json.dumps({"pump": "ON" if is_on else "OFF"}),
            qos=1,
        )
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            logger.error("Failed to publish pump command: MQTT result %s", result.rc)


def start_mqtt(app):
    global _client
    broker = app.config["MQTT_BROKER"]
    if not broker:
        logger.info("MQTT broker not configured; running without MQTT connection")
        return

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=app.config["MQTT_CLIENT_ID"],
    )
    username = app.config["MQTT_USERNAME"]
    if username:
        client.username_pw_set(username, app.config["MQTT_PASSWORD"])

    def on_connect(mqtt_client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            logger.error("MQTT connection failed: %s", reason_code)
            return
        mqtt_client.subscribe(app.config["MQTT_SENSOR_TOPIC"], qos=1)
        logger.info("Connected to MQTT broker; subscribed to sensor topic")

    def on_message(mqtt_client, userdata, message):
        try:
            payload = json.loads(message.payload.decode("utf-8"))
            from backend.services.sensor_service import save_reading

            with app.app_context():
                save_reading(payload, simulated=False)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
            logger.warning("Ignoring invalid MQTT sensor message: %s", exc)
        except Exception:
            logger.exception("Unable to process MQTT sensor message")

    client.on_connect = on_connect
    client.on_message = on_message
    try:
        client.connect(broker, app.config["MQTT_PORT"], keepalive=60)
        client.loop_start()
        with _lock:
            _client = client
    except OSError:
        logger.exception("Unable to connect to configured MQTT broker")

