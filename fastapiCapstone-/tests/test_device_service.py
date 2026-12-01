import json
import logging
from datetime import datetime
from io import StringIO

import pytest

from app.logging_config import JSONMessageFormatter, configure_logging
from app.models import DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes.devices import register_device
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def service_and_repository() -> tuple[DeviceService, InMemoryDeviceRepository]:
    repository = InMemoryDeviceRepository()
    return DeviceService(repository), repository


def make_device(device_id: str = "router-01", status: str = "online") -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name="Main router",
        device_type="router",
        ip_address="192.168.1.10",
        status=status,
    )


def test_registration(service_and_repository) -> None:
    service, _ = service_and_repository

    device = service.register(make_device())

    assert device.device_id == "router-01"
    assert device.status == "online"
    assert service.get("router-01") == device
    assert service.list() == [device]


def test_business_events_are_json_and_redact_unsafe_device_ids(
    service_and_repository
) -> None:
    service, _ = service_and_repository
    configure_logging()
    logger = logging.getLogger("netpulse")
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JSONMessageFormatter("%(message)s"))
    logger.addHandler(handler)
    handlers = tuple(logger.handlers)
    configure_logging()
    assert tuple(logger.handlers) == handlers
    try:
        register_device(make_device(), service)
        service.update_status("router-01", "offline")
        with pytest.raises(DeviceNotFoundError):
            service.get_device("token secret\nforged")
    finally:
        logger.removeHandler(handler)

    output = stream.getvalue()
    events = [json.loads(line) for line in output.splitlines()]
    expected_events = {
        "device_registration_requested",
        "device_registered",
        "device_status_changed",
        "offline_alert_created",
    }
    assert {event["event"] for event in events} == expected_events
    assert all(
        sum(event["event"] == event_name for event in events) == 1
        for event_name in expected_events
    )
    assert sum(event["event"] == "device_registered" for event in events) == 1
    registration = next(event for event in events if event["event"] == "device_registered")

    assert {"event", "level", "timestamp", "device_id"} <= registration.keys()
    datetime.fromisoformat(registration["timestamp"])
    assert registration["level"] == "info"
    assert registration["device_id"] == "router-01"
    assert "device_not_found" not in {event["event"] for event in events}
    assert "token secret" not in output


def test_empty_device_summary(service_and_repository) -> None:
    service, _ = service_and_repository

    summary = service.get_device_summary()

    assert summary.total_devices == 0
    assert summary.online_count == 0
    assert summary.offline_count == 0
    assert summary.device_types == []


def test_device_summary_counts_statuses_and_sorts_unique_device_types(service_and_repository) -> None:
    service, _ = service_and_repository
    service.register(make_device("router-01", "online"))
    service.register(
        DeviceCreate(
            device_id="switch-01",
            name="Core switch",
            device_type="switch",
            ip_address="192.168.1.11",
            status="offline",
        )
    )
    service.register(
        DeviceCreate(
            device_id="router-02",
            name="Backup router",
            device_type="router",
            ip_address="192.168.1.12",
            status="offline",
        )
    )

    summary = service.get_device_summary()

    assert summary.total_devices == 3
    assert summary.online_count == 1
    assert summary.offline_count == 2
    assert summary.device_types == ["router", "switch"]


def test_duplicate_registration_raises_device_already_exists(service_and_repository) -> None:
    service, _ = service_and_repository
    service.register(make_device())

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(make_device())


def test_get_missing_device_raises_device_not_found(service_and_repository) -> None:
    service, _ = service_and_repository

    with pytest.raises(DeviceNotFoundError):
        service.get("missing-device")


def test_updating_missing_device_raises_device_not_found(service_and_repository) -> None:
    service, _ = service_and_repository

    with pytest.raises(DeviceNotFoundError):
        service.update_status("missing-device", "offline")


def test_initial_offline_registration_does_not_create_alert(service_and_repository) -> None:
    service, repository = service_and_repository

    service.register(make_device(status="offline"))

    assert repository.list_alerts() == []


def test_online_to_offline_creates_one_alert(service_and_repository) -> None:
    service, repository = service_and_repository
    service.register(make_device())

    updated_device = service.update_status("router-01", "offline")

    alerts = repository.list_alerts()
    assert updated_device.status == "offline"
    assert len(alerts) == 1
    assert alerts[0].device_id == "router-01"
    assert "went offline" in alerts[0].message
    assert alerts[0].timestamp.utcoffset().total_seconds() == 0


def test_repeated_offline_update_does_not_create_another_alert(service_and_repository) -> None:
    service, repository = service_and_repository
    service.register(make_device())
    service.update_status("router-01", "offline")

    service.update_status("router-01", "offline")

    assert len(repository.list_alerts()) == 1
