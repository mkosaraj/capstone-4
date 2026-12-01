from contextlib import asynccontextmanager
import re
import time
import uuid

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.db.database import Base, engine
from app.db import models as db_models
from app.routes.alerts import router as alerts_router
from app.routes.devices import router as devices_router
from app.routes.health import router as health_router
from app.logging_config import configure_logging, safe_device_id
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError


_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}\Z", re.ASCII)


@asynccontextmanager
async def lifespan(app: FastAPI):
	configure_logging()
	Base.metadata.create_all(bind=engine)
	yield


app = FastAPI(title="Device API", lifespan=lifespan)
logger = structlog.get_logger("netpulse")


@app.middleware("http")
async def add_request_id(request: Request, call_next):
	structlog.contextvars.clear_contextvars()
	started_at = time.perf_counter()
	client_request_id = request.headers.get("X-Request-ID")
	request_id = (
		client_request_id
		if client_request_id is not None
		and _REQUEST_ID_PATTERN.fullmatch(client_request_id)
		else uuid.uuid4().hex
	)
	status_code = 500
	try:
		structlog.contextvars.bind_contextvars(request_id=request_id)
		response = await call_next(request)
		status_code = response.status_code
		response.headers["X-Request-ID"] = request_id
		return response
	except Exception as error:
		logger.exception("unhandled_exception", error_type=type(error).__name__)
		raise
	finally:
		try:
			route = request.scope.get("route")
			path = getattr(route, "path", None) or request.url.path
			logger.info(
				"request_completed",
				method=request.method,
				path=path,
				status_code=status_code,
				duration_ms=round((time.perf_counter() - started_at) * 1000, 3),
			)
		finally:
			structlog.contextvars.clear_contextvars()


@app.exception_handler(DeviceAlreadyExistsError)
async def device_already_exists_handler(
	request: Request, error: DeviceAlreadyExistsError
) -> JSONResponse:
	logger.warning(
		"domain_error",
		error_type=type(error).__name__,
		device_id=safe_device_id(error.device_id),
	)
	return JSONResponse(status_code=409, content={"detail": str(error)})


@app.exception_handler(DeviceNotFoundError)
async def device_not_found_handler(
	request: Request, error: DeviceNotFoundError
) -> JSONResponse:
	logger.warning(
		"domain_error",
		error_type=type(error).__name__,
		device_id=safe_device_id(error.device_id),
	)
	return JSONResponse(status_code=404, content={"detail": str(error)})


app.include_router(devices_router)
app.include_router(alerts_router)
app.include_router(health_router)
