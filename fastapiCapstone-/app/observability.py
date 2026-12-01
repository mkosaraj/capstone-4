import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone


request_id_context: ContextVar[str] = ContextVar("request_id", default="-")


class JSONEventFormatter(logging.Formatter):
	_fields = ("device_id", "old_status", "new_status", "status_code")

	def format(self, record: logging.LogRecord) -> str:
		payload = {
			"timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
			"level": record.levelname,
			"event": getattr(record, "event_name", record.getMessage()),
			"request_id": getattr(record, "request_id", "-"),
		}
		for field in self._fields:
			value = getattr(record, field, None)
			if value is not None:
				payload[field] = value
		return json.dumps(payload, separators=(",", ":"), ensure_ascii=True)


logger = logging.getLogger("netpulse")
logger.setLevel(logging.INFO)
logger.propagate = False
if not any(getattr(handler, "_netpulse_json", False) for handler in logger.handlers):
	handler = logging.StreamHandler()
	handler.setFormatter(JSONEventFormatter())
	handler._netpulse_json = True
	logger.addHandler(handler)


def emit_event(event: str, level: int = logging.INFO, **fields: str | int) -> None:
	logger.log(
		level,
		event,
		extra={
			"event_name": event,
			"request_id": request_id_context.get(),
			**fields,
		},
	)