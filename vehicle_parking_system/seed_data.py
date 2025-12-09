"""
Seed script to create:
- admin user
- sample parking lots
- parking spots for each lot

Run:

    python seed_data.py
"""
from werkzeug.security import generate_password_hash

from app import create_app
from extensions import db
from models import User, ParkingLot, ParkingSpot

app = create_app()

with app.app_context():
    # Reset DB
    db.drop_all()
    db.create_all()

    # --- Admin user ---
    admin = User.query.filter_by(username="admin").first()
    if not admin:
        admin = User(
            username="admin",
            password=generate_password_hash("admin123"),
            role="admin",
        )
        db.session.add(admin)

    # --- Sample Parking Lots ---
    lot1 = ParkingLot(
        name="Lot A - Main Street",
        location="Main Street",
        pin_code="600001",
        price=50.0,
        total_spots=5,
    )
    lot2 = ParkingLot(
        name="Lot B - Park Avenue",
        location="Park Avenue",
        pin_code="600002",
        price=40.0,
        total_spots=3,
    )

    db.session.add_all([lot1, lot2])
    db.session.flush()  # Ensures IDs are assigned before adding spots

    # --- Add Spots to Lot A ---
    for i in range(1, lot1.total_spots + 1):
        db.session.add(
            ParkingSpot(
                lot_id=lot1.id,
                spot_number=i,
                is_available=True
            )
        )

    # --- Add Spots to Lot B ---
    for i in range(1, lot2.total_spots + 1):
        db.session.add(
            ParkingSpot(
                lot_id=lot2.id,
                spot_number=i,
                is_available=True
            )
        )

    db.session.commit()
    print("🚀 Seed data inserted successfully (Admin + Lots + Spots)")
