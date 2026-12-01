from datetime import datetime, timezone

from app.models import AlertResponse
from app.observability import emit_event
from app.repositories.contracts import DeviceRepository


def create_offline_alert(repository: DeviceRepository, device_id: str) -> None:
	alert = AlertResponse(
		device_id=device_id,
		message=f"Device {device_id} went offline.",
		timestamp=datetime.now(timezone.utc),
	)
	repository.save_alert(alert)
	emit_event("offline_alert_created", device_id=device_id)
