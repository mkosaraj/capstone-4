import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

import app.db.database as database
from app.db.models import AlertRow, DeviceRow
from app.models import DeviceCreate
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


@pytest.fixture
def temporary_database(sqlite_engine, monkeypatch):
	temporary_session = sessionmaker(
		bind=sqlite_engine,
		autoflush=False,
		autocommit=False,
		expire_on_commit=False,
	)
	monkeypatch.setattr(database, "SessionLocal", temporary_session)
	return sqlite_engine


def test_status_and_alert_roll_back_together(temporary_database):
	with temporary_database.begin() as connection:
		with Session(bind=connection) as session:
			repository = SQLAlchemyDeviceRepository(session)
			service = DeviceService(repository)
			service.register(
				DeviceCreate(
					device_id="rollback-01",
					name="Rollback router",
					device_type="router",
					ip_address="192.168.1.200",
					status="online",
				)
			)
			session.commit()

	dependency = database.get_session()
	unit_of_work = next(dependency)
	repository = SQLAlchemyDeviceRepository(unit_of_work)
	service = DeviceService(repository)

	service.update_status("rollback-01", "offline")

	with pytest.raises(RuntimeError, match="injected failure"):
		try:
			dependency.throw(RuntimeError("injected failure"))
		except RuntimeError:
			raise

	with Session(bind=temporary_database) as verification_session:
		device = verification_session.scalar(
			select(DeviceRow).where(DeviceRow.device_id == "rollback-01")
		)
		alert = verification_session.scalar(
			select(AlertRow).where(AlertRow.device_id == "rollback-01")
		)

		assert device is not None
		assert device.status == "online"
		assert alert is None
