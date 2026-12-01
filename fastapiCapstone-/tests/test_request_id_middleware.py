import asyncio
import json
import logging
import re
from io import StringIO
from types import SimpleNamespace

import pytest
import structlog
from fastapi import Request
from starlette.responses import Response

from app.logging_config import JSONMessageFormatter, configure_logging
from app.main import (
	add_request_id,
	device_already_exists_handler,
	device_not_found_handler,
)
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError


def make_request(client_request_id: str | None) -> Request:
	headers = []
	if client_request_id is not None:
		headers.append((b"x-request-id", client_request_id.encode("latin-1")))
	return Request(
		{
			"type": "http",
			"method": "PATCH",
			"scheme": "http",
			"path": "/devices/RTR-201/status",
			"raw_path": b"/devices/RTR-201/status",
			"query_string": b"api_token=not-logged",
			"headers": headers,
			"server": ("testserver", 80),
			"client": ("127.0.0.1", 12345),
		}
	)


def capture_app_logs() -> tuple[logging.Logger, logging.Handler, StringIO]:
	configure_logging()
	logger = logging.getLogger("netpulse")
	stream = StringIO()
	handler = logging.StreamHandler(stream)
	handler.setFormatter(JSONMessageFormatter("%(message)s"))
	logger.addHandler(handler)
	return logger, handler, stream


@pytest.mark.parametrize(
	("client_request_id", "expected_request_id"),
	[
		("Trace_201-abc", "Trace_201-abc"),
		(None, None),
		("", None),
		("invalid value", None),
		("bad\nheader", None),
		("x" * 65, None),
	],
)
@pytest.mark.parametrize("route_template", [True, False])
def test_request_id_validation_and_context_cleanup(
	client_request_id: str | None,
	expected_request_id: str | None,
	route_template: bool,
) -> None:
	observed_context: list[dict[str, str]] = []
	configure_logging()
	app_logger = logging.getLogger("netpulse")
	stream = StringIO()
	handler = logging.StreamHandler(stream)
	handler.setFormatter(JSONMessageFormatter("%(message)s"))
	app_logger.addHandler(handler)

	async def exercise_request():
		structlog.contextvars.bind_contextvars(request_id="stale", previous="value")

		async def call_next(request: Request) -> Response:
			if route_template:
				request.scope["route"] = SimpleNamespace(
					path="/devices/{device_id}/status"
				)
			observed_context.append(structlog.contextvars.get_contextvars())
			return Response(status_code=202)

		response = await add_request_id(make_request(client_request_id), call_next)
		return response, structlog.contextvars.get_contextvars()

	try:
		response, remaining_context = asyncio.run(exercise_request())
	finally:
		app_logger.removeHandler(handler)
	request_id = response.headers["X-Request-ID"]
	assert observed_context[0]["request_id"] == request_id
	assert "previous" not in observed_context[0]
	assert response.status_code == 202
	assert remaining_context == {}

	if expected_request_id is not None:
		assert request_id == expected_request_id
	else:
		assert re.fullmatch(r"[0-9a-f]{32}", request_id)

	events = [json.loads(line) for line in stream.getvalue().splitlines()]
	completed_events = [event for event in events if event["event"] == "request_completed"]
	assert len(completed_events) == 1
	completed = completed_events[0]
	assert completed["request_id"] == request_id
	assert completed["method"] == "PATCH"
	assert completed["path"] == (
		"/devices/{device_id}/status" if route_template else "/devices/RTR-201/status"
	)
	assert completed["status_code"] == 202
	assert completed["duration_ms"] >= 0
	assert "api_token" not in stream.getvalue()


@pytest.mark.parametrize(
	("handler_function", "error", "status_code", "detail"),
	[
		(
			device_not_found_handler,
			DeviceNotFoundError("token secret\nforged"),
			404,
			"Device 'token secret\nforged' was not found",
		),
		(
			device_already_exists_handler,
			DeviceAlreadyExistsError("token secret\nforged"),
			409,
			"Device 'token secret\nforged' already exists",
		),
	],
)
def test_domain_error_logs_one_safe_warning_and_completes_once(
	handler_function, error, status_code: int, detail: str
) -> None:
	logger, handler, stream = capture_app_logs()

	async def call_next(request: Request) -> Response:
		request.scope["route"] = SimpleNamespace(path="/devices/{device_id}")
		return await handler_function(request, error)

	try:
		response = asyncio.run(
			add_request_id(make_request("domain-trace-401"), call_next)
		)
	finally:
		logger.removeHandler(handler)

	assert response.status_code == status_code
	assert json.loads(response.body) == {"detail": detail}
	events = [json.loads(line) for line in stream.getvalue().splitlines()]
	warnings = [event for event in events if event["level"] == "warning"]
	completed = [event for event in events if event["event"] == "request_completed"]
	assert len(warnings) == 1
	assert len(completed) == 1
	assert warnings[0]["event"] == "domain_error"
	assert warnings[0]["error_type"] == type(error).__name__
	assert warnings[0]["device_id"] == "redacted"
	assert warnings[0]["request_id"] == "domain-trace-401"
	assert completed[0]["status_code"] == status_code
	assert "token secret" not in stream.getvalue()
	assert "device_not_found" not in {event["event"] for event in events}


def test_unexpected_exception_logs_traceback_and_one_500_completion() -> None:
	logger, handler, stream = capture_app_logs()

	async def call_next(request: Request) -> Response:
		structlog.contextvars.get_contextvars()
		raise RuntimeError("unexpected failure")

	try:
		with pytest.raises(RuntimeError):
			asyncio.run(add_request_id(make_request("error-trace-401"), call_next))
	finally:
		logger.removeHandler(handler)

	events = [json.loads(line) for line in stream.getvalue().splitlines()]
	error_events = [event for event in events if event["event"] == "unhandled_exception"]
	completed = [event for event in events if event["event"] == "request_completed"]
	assert len(error_events) == 1
	assert len(completed) == 1
	assert error_events[0]["level"] == "error"
	assert error_events[0]["error_type"] == "RuntimeError"
	assert "Traceback" in error_events[0]["exception"]
	assert "error_message" not in error_events[0]
	assert completed[0]["status_code"] == 500
	assert completed[0]["request_id"] == "error-trace-401"