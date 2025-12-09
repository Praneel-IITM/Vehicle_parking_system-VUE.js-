from app import app
from models import db, ParkingLot

with app.app_context():
    lot1 = ParkingLot(name='Lot A', location='Main Street')
    lot2 = ParkingLot(name='Lot B', location='Second Street')

    db.session.add_all([lot1, lot2])
    db.session.commit()
    print("Sample parking lots added.")
