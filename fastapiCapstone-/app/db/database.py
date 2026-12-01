from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


SQLITE_DATABASE_URL = "sqlite:///./netpulse.db"


class Base(DeclarativeBase):
	pass


engine = create_engine(
	SQLITE_DATABASE_URL,
	connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(
	bind=engine,
	autoflush=False,
	expire_on_commit=False,
)


def get_session() -> Generator[Session, None, None]:
	session = SessionLocal()
	try:
		yield session
		session.commit()
	except Exception:
		session.rollback()
		raise
	finally:
		session.close()
