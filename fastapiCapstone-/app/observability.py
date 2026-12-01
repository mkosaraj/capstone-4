import logging

import structlog


def emit_event(
	event: str,
	level: int = logging.INFO,
	logger_name: str = "netpulse",
	**fields: str | int,
) -> None:
	structlog.get_logger(logger_name).log(level, event, **fields)