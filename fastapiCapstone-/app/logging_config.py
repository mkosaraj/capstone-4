import logging
import re
from threading import Lock

import structlog


_CONFIGURED = False
_CONFIG_LOCK = Lock()
_DEVICE_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}\Z", re.ASCII)
_SENSITIVE_FIELD_NAMES = frozenset(
	{"password", "token", "api_key", "authorization", "secret"}
)


def redact_sensitive_fields(logger, method_name, event_dict):
	return {
		key: "***" if isinstance(key, str) and key.casefold() in _SENSITIVE_FIELD_NAMES else value
		for key, value in event_dict.items()
	}


class JSONMessageFormatter(logging.Formatter):
	def format(self, record: logging.LogRecord) -> str:
		exc_info = record.exc_info
		exc_text = record.exc_text
		record.exc_info = None
		record.exc_text = None
		try:
			return super().format(record)
		finally:
			record.exc_info = exc_info
			record.exc_text = exc_text


def configure_logging() -> None:
	global _CONFIGURED
	with _CONFIG_LOCK:
		if _CONFIGURED:
			return

		logging.getLogger().setLevel(logging.INFO)
		logger = logging.getLogger("netpulse")
		logger.setLevel(logging.INFO)
		logger.propagate = False
		has_json_handler = any(
			getattr(handler, "_netpulse_json", False) for handler in logger.handlers
		)
		if not has_json_handler:
			handler = logging.StreamHandler()
			handler.setFormatter(JSONMessageFormatter("%(message)s"))
			handler._netpulse_json = True
			logger.addHandler(handler)

		structlog.configure(
			processors=[
				structlog.contextvars.merge_contextvars,
				structlog.processors.add_log_level,
				structlog.processors.TimeStamper(
					fmt="iso", utc=True, key="timestamp"
				),
				structlog.processors.format_exc_info,
				redact_sensitive_fields,
				structlog.processors.JSONRenderer(),
			],
			logger_factory=structlog.stdlib.LoggerFactory(),
			wrapper_class=structlog.stdlib.BoundLogger,
			cache_logger_on_first_use=True,
		)

		logging.getLogger("netpulse.devices").setLevel(logging.INFO)
		_CONFIGURED = True


def safe_device_id(device_id: str) -> str:
	if _DEVICE_ID_PATTERN.fullmatch(device_id):
		return device_id
	return "redacted"