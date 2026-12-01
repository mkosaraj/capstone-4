from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.db.database import Base, engine
from app.db import models as db_models
from app.routes.alerts import router as alerts_router
from app.routes.devices import router as devices_router
from app.routes.health import router as health_router
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError
from app.observability import emit_event, request_id_context


@asynccontextmanager
async def lifespan(app: FastAPI):
	Base.metadata.create_all(bind=engine)
	yield


app = FastAPI(title="Device API", lifespan=lifespan)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
	request_id = request.headers.get("X-Request-ID") or str(uuid4())
	token = request_id_context.set(request_id)
	try:
		response = await call_next(request)
		response.headers["X-Request-ID"] = request_id
		emit_event("request_completed", status_code=response.status_code)
		return response
	finally:
		request_id_context.reset(token)


@app.exception_handler(DeviceAlreadyExistsError)
async def device_already_exists_handler(
	request: Request, error: DeviceAlreadyExistsError
) -> JSONResponse:
	return JSONResponse(status_code=409, content={"detail": str(error)})


@app.exception_handler(DeviceNotFoundError)
async def device_not_found_handler(
	request: Request, error: DeviceNotFoundError
) -> JSONResponse:
	return JSONResponse(status_code=404, content={"detail": str(error)})


app.include_router(devices_router)
app.include_router(alerts_router)
app.include_router(health_router)
