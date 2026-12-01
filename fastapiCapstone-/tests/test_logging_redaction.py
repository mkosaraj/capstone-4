import json
import logging
from io import StringIO

import structlog

from app.logging_config import JSONMessageFormatter, configure_logging


def test_structlog_redacts_sensitive_fields_and_keeps_safe_fields() -> None:
	configure_logging()
	logger = logging.getLogger("netpulse")
	stream = StringIO()
	handler = logging.StreamHandler(stream)
	handler.setFormatter(JSONMessageFormatter("%(message)s"))
	logger.addHandler(handler)
	try:
		structlog.get_logger("netpulse").info(
			"redaction_demo",
			token="DEMO-DO-NOT-USE",
			ToKeN="DEMO-CASE-INSENSITIVE",
			password="DEMO-PASSWORD",
			API_KEY="DEMO-API-KEY",
			Authorization="DEMO-AUTHORIZATION",
			SECRET="DEMO-SECRET",
			device_id="RTR TEST",
			safe_label="visible",
		)
	finally:
		logger.removeHandler(handler)

	output = stream.getvalue()
	event = json.loads(output)
	for field in ("token", "ToKeN", "password", "API_KEY", "Authorization", "SECRET"):
		assert event[field] == "***"
	assert event["device_id"] == "RTR TEST"
	assert event["safe_label"] == "visible"
	assert "DEMO-DO-NOT-USE" not in output