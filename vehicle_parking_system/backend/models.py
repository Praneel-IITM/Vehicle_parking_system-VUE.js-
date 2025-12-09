from datetime import datetime
from extensions import db


class User(db.Model):
    """
    Application user.

    role:
        - "admin" : super user (created when DB is created / seeded)
        - "user"  : normal parking user who can book spots
    """
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="user")

    reservations = db.relationship("Reservation", backref="user", lazy=True)


class ParkingLot(db.Model):
    """
    Physical parking lot.

    The project statement mentions fields like:
    - prime_location_name
    - price
    - address
    - pin code
    - number_of_spots

    We map them to:
    - name           -> prime_location_name / friendly name
    - location       -> address / area
    - pin_code       -> pin code
    - price          -> price per hour
    - total_spots    -> number_of_spots
    """
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)          # prime_location_name
    location = db.Column(db.String(255), nullable=False)      # address / area
    pin_code = db.Column(db.String(10), nullable=False)
    price = db.Column(db.Float, nullable=False, default=0.0)  # price per hour

    total_spots = db.Column(db.Integer, nullable=False, default=0)

    # Relationship to spots
    spots = db.relationship(
        "ParkingSpot",
        backref="lot",
        lazy=True,
        cascade="all, delete-orphan"
    )


class ParkingSpot(db.Model):
    """
    Individual parking spot inside a lot.
    """
    id = db.Column(db.Integer, primary_key=True)
    lot_id = db.Column(db.Integer, db.ForeignKey("parking_lot.id"), nullable=False)

    # Human readable number like 1,2,3... inside the lot
    spot_number = db.Column(db.Integer, nullable=False)

    # True  -> available (A)
    # False -> occupied (O)
    is_available = db.Column(db.Boolean, nullable=False, default=True)

    # Convenience property to expose project-statement style status
    @property
    def status(self) -> str:
        return "A" if self.is_available else "O"


class Reservation(db.Model):
    """
    Reservation of a parking spot by a user.
    """
    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    spot_id = db.Column(db.Integer, db.ForeignKey("parking_spot.id"), nullable=False)

    parking_timestamp = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow
    )
    leaving_timestamp = db.Column(db.DateTime, nullable=True)

    # Calculated when the user releases the spot
    parking_cost = db.Column(db.Float, nullable=True)

    # Backref to spot
    spot = db.relationship("ParkingSpot", backref="reservations", lazy=True)
