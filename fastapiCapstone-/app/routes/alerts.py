from fastapi import APIRouter, Depends

from app.dependencies import get_device_repository
from app.models import AlertResponse
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository


router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=list[AlertResponse])
def list_alerts(
	repository: SQLAlchemyDeviceRepository = Depends(get_device_repository),
) -> list[AlertResponse]:
	return repository.list_alerts()