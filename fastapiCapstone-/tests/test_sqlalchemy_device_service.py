import pytest
from sqlalchemy.orm import sessionmaker

from app.models import DeviceCreate
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import (
	DeviceAlreadyExistsError,
	DeviceNotFoundError,
	DeviceService,
)


def make_device(device_id="router-01", status="online") -> DeviceCreate:
	return DeviceCreate(
		device_id=device_id,
		name="Main router",
		device_type="router",
		ip_address="192.168.1.10",
		status=status,
	)


def test_create_read_update_and_summary(sqlite_session):
	repository = SQLAlchemyDeviceRepository(sqlite_session)
	service = DeviceService(repository)

	created = service.register(make_device())
	sqlite_session.commit()

	assert service.get("router-01") == created
	updated = service.update_status("router-01", "offline")
	sqlite_session.commit()
	assert updated.status == "offline"
	assert service.get_device_summary().total_devices == 1
	assert service.get_device_summary().offline_count == 1


def test_duplicate_and_missing_errors(sqlite_session):
	repository = SQLAlchemyDeviceRepository(sqlite_session)
	service = DeviceService(repository)
	service.register(make_device())

	with pytest.raises(DeviceAlreadyExistsError):
		service.register(make_device())

	with pytest.raises(DeviceNotFoundError):
		service.get("missing-device")


def test_online_to_offline_alert_once(sqlite_session):
	repository = SQLAlchemyDeviceRepository(sqlite_session)
	service = DeviceService(repository)
	service.register(make_device())

	service.update_status("router-01", "offline")
	service.update_status("router-01", "offline")

	alerts = repository.list_alerts()
	assert len(alerts) == 1
	assert alerts[0].device_id == "router-01"


def test_initial_offline_registration_has_no_alert(sqlite_session):
	repository = SQLAlchemyDeviceRepository(sqlite_session)
	service = DeviceService(repository)

	service.register(make_device(status="offline"))

	assert repository.list_alerts() == []


def test_persistence_across_separate_sessions(sqlite_engine):
	SessionLocal = sessionmaker(bind=sqlite_engine, expire_on_commit=False)

	with SessionLocal() as first_session:
		first_repository = SQLAlchemyDeviceRepository(first_session)
		first_service = DeviceService(first_repository)
		first_service.register(make_device())
		first_service.update_status("router-01", "offline")
		first_session.commit()

	with SessionLocal() as second_session:
		second_repository = SQLAlchemyDeviceRepository(second_session)
		second_service = DeviceService(second_repository)
		assert second_service.get("router-01").status == "offline"
		assert len(second_repository.list_alerts()) == 1
