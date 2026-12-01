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

Each request gets an `X-Request-ID`. NetPulse accepts a supplied value only when it is 1-64 ASCII letters, digits, underscores, or hyphens; otherwise it generates a UUIDv4 hex value. The response echoes the accepted or generated ID. Structlog merges the middleware-bound `request_id` into each event. Common fields are `event`, lowercase `level`, UTC ISO-8601 `timestamp`, and `request_id`. Device events include `device_id`; status changes also include `old_status` and `new_status`. `request_completed` includes the HTTP `method`, route `path` (without a query string), `status_code`, and `duration_ms`.

For example, one online-to-offline request produces correlated events like:

```json
{"device_id":"lab-router-401","old_status":"online","new_status":"offline","event":"device_status_changed","request_id":"lab-trace-401","level":"info","timestamp":"2026-12-01T10:00:00Z"}
{"device_id":"lab-router-401","event":"offline_alert_created","request_id":"lab-trace-401","level":"info","timestamp":"2026-12-01T10:00:00Z"}
{"method":"PATCH","path":"/devices/{device_id}/status","status_code":200,"duration_ms":4.21,"event":"request_completed","request_id":"lab-trace-401","level":"info","timestamp":"2026-12-01T10:00:00Z"}
```

`request_id` identifies one HTTP request and is shared by its log events. `device_id` identifies the device being acted on and can appear across many requests. Use `INFO` for normal registration, transitions, alerts, and completed requests; `WARNING` for handled domain errors such as 404/409; and `ERROR` for unexpected failures that need investigation. Do not log passwords, tokens, secrets, full request/response bodies, or unnecessary personal/network data. Log only the fields needed for operations, treat IDs and headers as untrusted input, and keep values JSON-encoded rather than building log lines by concatenation.

Field-name redaction is a last-resort safety net, not permission to log sensitive data. It only matches exact top-level field names; developers must still avoid logging whole bodies, personal data, and nested structures that may contain sensitive values.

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
