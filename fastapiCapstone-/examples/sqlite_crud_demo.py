from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import DeviceRow


def main() -> None:
	with TemporaryDirectory() as directory:
		engine = create_engine(
			f"sqlite:///{Path(directory) / 'crud_demo.db'}",
			connect_args={"check_same_thread": False},
		)
		Base.metadata.create_all(bind=engine)

		with Session(engine) as session:
			device = DeviceRow(
				device_id="demo-router",
				name="Demo router",
				device_type="router",
				ip_address="192.168.50.10",
				status="online",
			)
			session.add(device)
			session.commit()
			print("Create: added demo-router to the temporary database")

			device = session.scalar(
				select(DeviceRow).where(DeviceRow.device_id == "demo-router")
			)
			print(f"Read: found {device.name} with status {device.status}")

			device.status = "offline"
			session.commit()
			print("Update: changed demo-router status to offline")

			device = session.scalar(
				select(DeviceRow).where(DeviceRow.device_id == "demo-router")
			)
			session.delete(device)
			session.commit()
			print("Delete: removed demo-router using session.delete()")

			remaining = session.scalar(
				select(DeviceRow).where(DeviceRow.device_id == "demo-router")
			)
			print(f"Verify: demo-router remains = {remaining is not None}")

		print("The temporary database is deleted when this demo exits.")


if __name__ == "__main__":
	main()
