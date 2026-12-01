# NetPulse

NetPulse is a small FastAPI service for registering and managing network devices. Routes handle HTTP requests, the service layer applies device rules, the SQLAlchemy repository persists devices and alerts in SQLite, and going offline creates an alert.

Device and alert data is stored in `netpulse.db`. Restarting Uvicorn preserves registered devices and alerts.

## Setup

From the project root, create and activate a virtual environment, then install the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run

Start the development server from this project directory:

```bash
python -m uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for the interactive Swagger UI. The generated OpenAPI document is at [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json).

## Request logging

Each request gets an `X-Request-ID`: NetPulse uses the supplied header when present and returns the same value in the response, or generates one when it is absent. JSON log events include a UTC `timestamp`, `level`, `event`, and `request_id`. Device transition and alert events also include `device_id`; transitions include `old_status` and `new_status`, while completed requests include `status_code`.

For example, one online-to-offline request produces correlated events like:

```json
{"timestamp":"2026-12-01T10:00:00+00:00","level":"INFO","event":"device_status_changed","request_id":"lab-trace-401","device_id":"lab-router-401","old_status":"online","new_status":"offline"}
{"timestamp":"2026-12-01T10:00:00+00:00","level":"INFO","event":"offline_alert_created","request_id":"lab-trace-401","device_id":"lab-router-401"}
{"timestamp":"2026-12-01T10:00:00+00:00","level":"INFO","event":"request_completed","request_id":"lab-trace-401","status_code":200}
```

`request_id` identifies one HTTP request and is shared by its log events. `device_id` identifies the device being acted on and can appear across many requests. Use `INFO` for normal transitions, alert creation, and completed requests; `WARNING` for recoverable or unexpected conditions; and `ERROR` for failures that need investigation. Do not log passwords, tokens, secrets, full request/response bodies, or unnecessary personal/network data. Log only the fields needed for operations, treat IDs and headers as untrusted input, and keep values JSON-encoded rather than building log lines by concatenation.

## ASGI and database routes

Uvicorn is the ASGI server and FastAPI is the ASGI application. ASGI supports async endpoints such as the simulated device probe. Database-backed handlers are ordinary `def` routes, so FastAPI runs them in its worker threadpool; the synchronous SQLAlchemy calls therefore do not run on the event loop, but still use blocking database I/O and consume worker capacity. This is a deliberate small-lab trade-off. A production service with higher concurrency may prefer an async database driver and async routes. WSGI, by contrast, uses a synchronous request/response interface.

Run the standalone asynchronous probe timing demo from the project root (no database or API server required):

```bash
python -m examples.async_probe_demo
```

## Endpoints

- `POST /devices` registers a device and returns `201`.
- `GET /devices` lists registered devices.
- `GET /devices/summary` returns device totals, status counts, and sorted unique device types.
- `GET /devices/{device_id}` retrieves a device.
- `PATCH /devices/{device_id}/status` updates a device to `online` or `offline`.
- `GET /alerts` lists offline alerts. An alert is created when an existing device changes from `online` to `offline`.
- `GET /health` returns `{"status":"ok"}`.

Device types are `router`, `switch`, or `server`; IP addresses must be IPv4. Status defaults to `online` when omitted during registration.

## Tests

Run the service tests from the project root:

```bash
python -m pytest -q
```
