# AgriPulse

AgriPulse is a runnable precision-agriculture prototype: React dashboard, Flask REST API, SQLAlchemy persistence, MQTT integration, automatic irrigation logic, rule-based crop guidance, weather forecast integration, and ESP32 firmware.

## Prerequisites

- Python 3.10+
- Node.js 18+
- MySQL 8+ for deployment (SQLite is used by default for local development)
- Optional: an MQTT broker such as Mosquitto, and an ESP32 with sensors/relay

## Run in Visual Studio Code (Windows PowerShell)

Open this `AgriPulse` folder in VS Code. In a terminal from the project root:

```powershell
py -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
$env:PYTHONPATH = (Get-Location).Path
python -m backend.app
```

If PowerShell blocks script activation, run the environment's Python directly:

```powershell
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m backend.app
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. Register a farmer account on the welcome screen. The API runs at <http://localhost:5000>; `GET /api/health` checks database connectivity. The demo simulator is enabled by default and generated readings are marked **SIMULATED**. No device or MQTT broker is needed to explore the app.

## MySQL setup

Create the MySQL database and tables using `database/schema.sql`, then set `DATABASE_URL` in `backend/.env`:

```dotenv
DATABASE_URL=mysql+pymysql://agripulse:YOUR_PASSWORD@localhost:3306/agripulse
```

Create the database user with only the permissions the application needs. Keep `.env` out of source control and replace the example signing secrets before deployment. The backend creates missing tables on startup; schema changes to a live database should be managed deliberately.

## MQTT and ESP32

1. Install an MQTT broker; configure `MQTT_BROKER`, `MQTT_PORT`, credentials and matching topics in `backend/.env`.
2. Install the Arduino libraries **PubSubClient** and **DHT sensor library**.
3. Open `esp32/agripulse_esp32.ino` in Arduino IDE, set Wi-Fi/broker values, sensor pins, relay polarity, and dry/wet raw calibration.
4. Ensure the ESP32 and backend can reach the broker. Sensor payload shape:

   ```json
   {"soil_moisture":42.5,"temperature":24.1,"humidity":58.0}
   ```

5. The backend publishes `{"pump":"ON"}` or `{"pump":"OFF"}` on the command topic. The relay is initialized OFF. Check the relay's active level and pump power circuit before connecting hardware.

For direct device HTTP ingestion instead, set `DEVICE_TOKEN` and POST the same JSON to `/api/sensors` with `X-Device-Token`.

## Weather

Set `WEATHER_LATITUDE` and `WEATHER_LONGITUDE` in `backend/.env` to use the Open-Meteo five-day forecast endpoint. No API key is embedded. Missing/invalid weather is shown as unavailable; the app does not assume rain.

## API overview

Authenticated endpoints use `Authorization: Bearer <access_token>`:

- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/dashboard`, `GET /api/sensors?limit=40`, `POST /api/sensors`
- `GET /api/irrigation`, `POST /api/irrigation/control` (`pump`: `on`, `off`, `auto`)
- `GET /api/weather`, `GET /api/recommendations`
- `GET /api/alerts`, `POST /api/alerts/<id>/acknowledge`
- `GET /api/analytics?period=day|week|month`, `GET /api/analytics/report.csv`

`/api/sensors` is an ESP32 ingestion endpoint; when `DEVICE_TOKEN` is configured, supply it as `X-Device-Token`. Other routes require JWT authentication.

## Implementation notes

- Thresholds default to 30% dry and 65% target; water use is estimated from pump run-time and a configurable flow rate.
- Crop suggestions are labeled **rule-based fallback**; no trained crop classifier is represented as available.
- Pump failure alerts require physical feedback hardware and are not claimed by this setup.
- Use HTTPS, strong random secrets, a protected MQTT broker, calibrated sensors, and a suitably rated isolated relay/power stage for deployment.
