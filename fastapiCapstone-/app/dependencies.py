from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.database import get_session
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


def get_device_repository(
	session: Session = Depends(get_session, scope="function"),
) -> SQLAlchemyDeviceRepository:
	return SQLAlchemyDeviceRepository(session)


def get_device_service(
	repository: SQLAlchemyDeviceRepository = Depends(get_device_repository),
) -> DeviceService:
	return DeviceService(repository)