import json
import logging
from datetime import datetime
from io import StringIO
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app.db.database import Base, get_session
from app.dependencies import get_session as route_get_session
from app.logging_config import JSONMessageFormatter


@pytest.fixture
def client(tmp_path, monkeypatch):
	assert get_session is route_get_session
	test_engine = create_engine(
		f"sqlite:///{tmp_path / 'test-client.db'}",
		connect_args={"check_same_thread": False},
	)
	Base.metadata.create_all(bind=test_engine)
	TestSessionLocal = sessionmaker(
		bind=test_engine,
		autoflush=False,
		expire_on_commit=False,
	)

	def override_get_session():
		session = TestSessionLocal()
		try:
			yield session
			session.commit()
		except Exception:
			session.rollback()
			raise
		finally:
			session.close()

	previous_overrides = main_module.app.dependency_overrides.copy()
	main_module.app.dependency_overrides[get_session] = override_get_session
	monkeypatch.setattr(main_module, "engine", test_engine)
	try:
		with TestClient(main_module.app) as test_client:
			yield test_client
	finally:
		main_module.app.dependency_overrides.clear()
		main_module.app.dependency_overrides.update(previous_overrides)
		test_engine.dispose()


def test_request_id_headers_and_rendered_completion_events(client) -> None:
	app_logger = logging.getLogger("netpulse")
	stream = StringIO()
	handler = logging.StreamHandler(stream)
	handler.setFormatter(JSONMessageFormatter("%(message)s"))
	app_logger.addHandler(handler)
	try:
		generated_response = client.get("/health")
		supplied_response = client.get(
			"/health", headers={"X-Request-ID": "client-trace_201"}
		)
		invalid_response = client.get(
			"/health", headers={"X-Request-ID": "unsafe/value"}
		)
	finally:
		app_logger.removeHandler(handler)

	generated_id = generated_response.headers["X-Request-ID"]
	supplied_id = supplied_response.headers["X-Request-ID"]
	invalid_id = invalid_response.headers["X-Request-ID"]
	assert UUID(generated_id).version == 4
	assert supplied_id == "client-trace_201"
	assert invalid_id != "unsafe/value"
	assert UUID(invalid_id).version == 4
	assert all(
		response.status_code == 200
		for response in (generated_response, supplied_response, invalid_response)
	)

	output = stream.getvalue()
	events = [json.loads(line) for line in output.splitlines()]
	assert len(events) == 3
	for event, request_id in zip(events, (generated_id, supplied_id, invalid_id)):
		assert event["event"] == "request_completed"
		assert event["level"] == "info"
		datetime.fromisoformat(event["timestamp"])
		assert event["request_id"] == request_id
		assert event["method"] == "GET"
		assert event["path"] == "/health"
		assert event["status_code"] == 200
		assert event["duration_ms"] >= 0
	assert "unsafe/value" not in output


def test_registration_and_offline_transition_persist_one_alert(client) -> None:
	device = {
		"device_id": "test-router-401",
		"name": "Test router",
		"device_type": "router",
		"ip_address": "198.51.100.41",
		"status": "online",
	}

	registered = client.post("/devices", json=device)
	assert registered.status_code == 201
	assert set(registered.json()) == {
		"device_id",
		"name",
		"device_type",
		"ip_address",
		"status",
	}
	assert registered.json()["status"] == "online"

	updated = client.patch(
		"/devices/test-router-401/status", json={"status": "offline"}
	)
	assert updated.status_code == 200
	assert updated.json()["status"] == "offline"

	first_alert_read = client.get("/alerts")
	assert first_alert_read.status_code == 200
	assert len(first_alert_read.json()) == 1
	assert first_alert_read.json()[0]["device_id"] == "test-router-401"

	repeated_update = client.patch(
		"/devices/test-router-401/status", json={"status": "offline"}
	)
	assert repeated_update.status_code == 200
	assert len(client.get("/alerts").json()) == 1


def test_not_found_and_duplicate_responses_remain_unchanged(client) -> None:
	missing = client.get("/devices/missing-router")
	assert missing.status_code == 404
	assert missing.json() == {"detail": "Device 'missing-router' was not found"}

	device = {
		"device_id": "duplicate-router",
		"name": "Duplicate router",
		"device_type": "router",
		"ip_address": "198.51.100.42",
		"status": "online",
	}
	assert client.post("/devices", json=device).status_code == 201
	duplicate = client.post("/devices", json=device)
	assert duplicate.status_code == 409
	assert duplicate.json() == {
		"detail": "Device 'duplicate-router' already exists"
	}