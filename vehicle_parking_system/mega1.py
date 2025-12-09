from app import app
from extensions import db
from models import ParkingSlot

with app.app_context():
    db.create_all()
    if not ParkingSlot.query.first():
        for i in range(1, 6):
            db.session.add(ParkingSlot(slot_number=f"S{i}"))
        db.session.commit()
