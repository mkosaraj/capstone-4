import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import Base
from app.db import models as db_models


@pytest.fixture
def sqlite_engine(tmp_path) -> Engine:
	engine = create_engine(
		f"sqlite:///{tmp_path / 'test.db'}",
		connect_args={"check_same_thread": False},
	)
	Base.metadata.create_all(bind=engine)
	try:
		yield engine
	finally:
		engine.dispose()


@pytest.fixture
def sqlite_session(sqlite_engine) -> Session:
	SessionLocal = sessionmaker(
		bind=sqlite_engine,
		autoflush=False,
		autocommit=False,
		expire_on_commit=False,
	)
	with SessionLocal() as session:
		yield session
