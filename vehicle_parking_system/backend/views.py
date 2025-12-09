import os
from datetime import datetime

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    jsonify,
    send_file,
    current_app,
)

from models import db, User, ParkingLot, ParkingSpot, Reservation
from decorators import login_required, role_required
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import cache  # use the same cache instance initialized in app.py


main = Blueprint("main", __name__)

# ------------------ Auth Routes ------------------


@main.route("/")
def index():
    return render_template("index.html")


@main.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip().lower()
        password = request.form["password"]
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session["user_id"] = user.id
            session["role"] = user.role
            flash("Login successful!", "success")
            # Admin -> Vue admin dashboard, User -> Vue user dashboard
            return redirect(
                url_for(
                    "main.admin_vue_dashboard"
                    if user.role == "admin"
                    else "main.user_vue_dashboard"
                )
            )

        flash("Invalid username or password", "danger")
    return render_template("login.html")


@main.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form["username"].strip().lower()
        password = request.form["password"]
        role = request.form["role"]

        # ✅ Prevent multiple admins via signup
        if role == "admin":
            existing_admin = User.query.filter_by(role="admin").first()
            if existing_admin:
                flash(
                    "Admin account already exists. Please sign up as a normal user.",
                    "danger",
                )
                return redirect(url_for("main.signup"))

        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            flash("Username already exists. Please choose a different one.", "danger")
            return redirect(url_for("main.signup"))

        hashed_password = generate_password_hash(password)
        new_user = User(username=username, password=hashed_password, role=role)
        db.session.add(new_user)
        db.session.commit()
        flash("Account created successfully. Please log in.", "success")
        return redirect(url_for("main.login"))
    return render_template("signup.html")


@main.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("main.login"))


# ------------------ Admin Routes (Vue + Legacy) ------------------


@main.route("/admin/vue_dashboard")
@login_required
@role_required("admin")
def admin_vue_dashboard():
    """Entry point for Vue-based admin dashboard UI."""
    return render_template("admin_dashboard_vue.html")


@main.route("/api/admin/users")
@login_required
@role_required("admin")
def api_admin_users():
    """Return all users for the Vue admin dashboard."""
    users = User.query.order_by(User.id.asc()).all()
    data = [
        {
            "id": u.id,
            "username": u.username,
            "role": u.role,
        }
        for u in users
    ]
    return jsonify(data)


@main.route("/admin/dashboard")
@login_required
@role_required("admin")
def admin_dashboard():
    """Legacy Jinja admin view (kept as backup)."""
    lots = ParkingLot.query.all()
    return render_template("admin_dashboard.html", lots=lots)


@main.route("/api/admin/lots", methods=["POST"])
@login_required
@role_required("admin")
def api_create_lot():
    data = request.get_json() or {}

    name = (data.get("name") or "").strip()
    location = (data.get("location") or "").strip()
    pin_code = (data.get("pin_code") or "").strip()
    price = data.get("price")
    spot_count = data.get("spot_count")

    if not all([name, location, pin_code, price, spot_count]):
        return jsonify({"success": False, "message": "All fields are required."}), 400

    try:
        price = float(price)
        spot_count = int(spot_count)
    except (TypeError, ValueError):
        return jsonify(
            {"success": False, "message": "Invalid price or spot count."}
        ), 400

    new_lot = ParkingLot(
        name=name,
        location=location,
        price=price,
        pin_code=pin_code,
        total_spots=spot_count,
    )
    db.session.add(new_lot)
    db.session.commit()

    # create spots
    for i in range(spot_count):
        spot = ParkingSpot(lot_id=new_lot.id, spot_number=i + 1, is_available=True)
        db.session.add(spot)

    db.session.commit()

    # (Optional) you could clear cache for admin/lots/status here if needed

    return (
        jsonify(
            {"success": True, "message": "Parking lot created.", "lot_id": new_lot.id}
        ),
        201,
    )


@main.route("/api/admin/lots/<int:lot_id>", methods=["PUT"])
@login_required
@role_required("admin")
def api_update_lot(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)
    data = request.get_json() or {}

    name = (data.get("name") or "").strip()
    location = (data.get("location") or "").strip()
    pin_code = (data.get("pin_code") or "").strip()
    price = data.get("price")
    spot_count = data.get("spot_count")

    if not all([name, location, pin_code, price, spot_count]):
        return jsonify({"success": False, "message": "All fields are required."}), 400

    try:
        price = float(price)
        spot_count = int(spot_count)
    except (TypeError, ValueError):
        return jsonify(
            {"success": False, "message": "Invalid price or spot count."}
        ), 400

    lot.name = name
    lot.location = location
    lot.price = price
    lot.pin_code = pin_code

    current_count = len(lot.spots)

    if spot_count > current_count:
        for i in range(current_count + 1, spot_count + 1):
            new_spot = ParkingSpot(lot_id=lot.id, spot_number=i, is_available=True)
            db.session.add(new_spot)
    elif spot_count < current_count:
        to_delete = ParkingSpot.query.filter(
            ParkingSpot.lot_id == lot.id, ParkingSpot.spot_number > spot_count
        ).all()
        for spot in to_delete:
            db.session.delete(spot)

    lot.total_spots = spot_count
    db.session.commit()

    # (Optional) clear cache for admin/lots/status, admin/chart_data if needed

    return jsonify({"success": True, "message": "Parking lot updated."})


@main.route("/api/admin/lots/<int:lot_id>", methods=["DELETE"])
@login_required
@role_required("admin")
def api_delete_lot(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)

    # ❗ Do NOT delete if any spot is still occupied
    occupied_count = ParkingSpot.query.filter_by(
        lot_id=lot.id, is_available=False
    ).count()

    if occupied_count > 0:
        return (
            jsonify(
                {
                    "success": False,
                    "message": "Cannot delete this lot: some parking spots are still occupied.",
                }
            ),
            400,
        )

    db.session.delete(lot)
    db.session.commit()

    # (Optional) clear cache if needed

    return jsonify({"success": True, "message": "Parking lot deleted."})


@main.route("/admin/create_lot", methods=["GET", "POST"])
@login_required
@role_required("admin")
def create_lot():
    if request.method == "POST":
        name = request.form.get("name")
        location = request.form.get("location")
        price = request.form.get("price")
        pin_code = request.form.get("pin_code")
        spot_count = request.form.get("spot_count")

        if not all([name, location, price, pin_code, spot_count]):
            flash("All fields are required.", "danger")
            return redirect(request.url)

        try:
            price = float(price)
            spot_count = int(spot_count)
        except ValueError:
            flash(
                "Price must be a number and spot count must be an integer.",
                "danger",
            )
            return redirect(request.url)

        new_lot = ParkingLot(
            name=name,
            location=location,
            price=price,
            pin_code=pin_code,
            total_spots=spot_count,
        )
        db.session.add(new_lot)
        db.session.commit()

        for i in range(spot_count):
            spot = ParkingSpot(lot_id=new_lot.id, spot_number=i + 1, is_available=True)
            db.session.add(spot)

        db.session.commit()
        flash("New parking lot created successfully!", "success")
        return redirect(url_for("main.admin_dashboard"))

    return render_template("create_lot.html")


@main.route("/admin/lot/<int:lot_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("admin")
def edit_lot(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)

    if request.method == "POST":
        lot.name = request.form["name"]
        lot.location = request.form["location"]
        lot.price = float(request.form["price"])
        lot.pin_code = request.form["pin_code"]
        new_count = int(request.form["spot_count"])

        current_count = len(lot.spots)

        if new_count > current_count:
            for i in range(current_count + 1, new_count + 1):
                new_spot = ParkingSpot(lot_id=lot.id, spot_number=i, is_available=True)
                db.session.add(new_spot)
        elif new_count < current_count:
            to_delete = ParkingSpot.query.filter(
                ParkingSpot.lot_id == lot.id, ParkingSpot.spot_number > new_count
            ).all()
            for spot in to_delete:
                db.session.delete(spot)

        lot.total_spots = new_count
        db.session.commit()
        flash("Parking lot updated.", "success")
        return redirect(url_for("main.admin_dashboard"))

    return render_template("edit_lot.html", lot=lot)


# ------------------ User Routes (Legacy Jinja) ------------------


@main.route("/user/dashboard")
@login_required
@role_required("user")
def user_dashboard():
    """Legacy Jinja user view (kept as backup)."""
    lots = ParkingLot.query.all()
    lot_availability = []
    for lot in lots:
        available_spots_count = ParkingSpot.query.filter_by(
            lot_id=lot.id, is_available=True
        ).count()
        lot_availability.append(
            {
                "id": lot.id,
                "name": lot.name,
                "location": lot.location,
                "price": lot.price,
                "available_spots": available_spots_count,
            }
        )

    my_reservations = Reservation.query.filter_by(
        user_id=session["user_id"], leaving_timestamp=None
    ).all()
    user = User.query.get(session["user_id"])

    lot_hours = {}
    for res in my_reservations:
        lot_id = res.spot.lot_id
        parked_time = (
            res.leaving_timestamp or datetime.utcnow()
        ) - res.parking_timestamp
        hours = parked_time.total_seconds() / 3600
        lot_hours[lot_id] = lot_hours.get(lot_id, 0) + hours

    chart_labels = []
    chart_data = []
    for lot_id, hours in lot_hours.items():
        lot = ParkingLot.query.get(lot_id)
        chart_labels.append(lot.name)
        chart_data.append(round(hours, 2))

    return render_template(
        "user_dashboard.html",
        lots=lot_availability,
        reservations=my_reservations,
        current_user=user,
        chart_labels=chart_labels,
        chart_data=chart_data,
    )
@main.route("/user/test_notifications")
@login_required
@role_required("user")
def test_notifications():
    """
    Demo endpoint: trigger BOTH daily reminder + monthly activity
    report Celery tasks immediately, for viva/testing.
    """
    # Lazy import to avoid circular imports
    from celery_app import send_daily_parking_reminders, send_monthly_activity_reports

    # These tasks are defined to run for ALL users,
    # which is fine for demo / viva.
    send_daily_parking_reminders.delay()
    send_monthly_activity_reports.delay()

    flash(
        "Test notification tasks triggered: daily reminder + monthly report.",
        "info",
    )
    return redirect(url_for("main.user_vue_dashboard"))


# ------------------ CSV Export (Celery + Download) ------------------


@main.route("/user/export_csv", endpoint="export_csv")
@login_required
@role_required("user")
def export_parking_history():
    """
    Trigger an async CSV export for the current user using Celery.
    """
    user_id = session.get("user_id")
    if not user_id:
        flash("Please login again.", "warning")
        return redirect(url_for("main.login"))

    # Import here to avoid circular imports
    from celery_app import export_parking_csv

    # Fire async task and get task ID
    task = export_parking_csv.delay(user_id)

    # Store task ID in session for checking file status later (optional)
    session["export_task_id"] = task.id

    flash("CSV export started. Click again later to download.", "info")
    # Stay on Vue dashboard
    return redirect(url_for("main.user_vue_dashboard"))


@main.route("/user/download_csv", endpoint="download_parking_csv")
@login_required
@role_required("user")
def download_parking_csv():
    """
    Download the last generated CSV for the current user.
    """
    user_id = session.get("user_id")
    if not user_id:
        flash("Please login again.", "warning")
        return redirect(url_for("main.login"))

    file_name = f"parking_history_user_{user_id}.csv"
    file_path = os.path.join(current_app.instance_path, "exports", file_name)

    if not os.path.exists(file_path):
        flash(
            "No exported CSV found. Please click 'Export Parking History (CSV)' first, then try again.",
            "warning",
        )
        return redirect(url_for("main.user_vue_dashboard"))

    return send_file(
        file_path,
        as_attachment=True,
        download_name=file_name,
        mimetype="text/csv",
    )


# ------------------ User Reservation Actions (used by both UIs) ------------------


@main.route("/reserve_lot/<int:lot_id>")
@login_required
@role_required("user")
def reserve_spot_in_lot(lot_id):
    spot = (
        ParkingSpot.query.filter_by(lot_id=lot_id, is_available=True)
        .order_by(ParkingSpot.spot_number)
        .first()
    )
    if not spot:
        flash("No available spots in this lot.", "danger")
        return redirect(url_for("main.user_vue_dashboard"))

    spot.is_available = False
    reservation = Reservation(
        user_id=session["user_id"],
        spot_id=spot.id,
        parking_timestamp=datetime.utcnow(),
    )
    db.session.add(reservation)
    db.session.commit()
    flash(f"Spot {spot.spot_number} reserved in Lot {lot_id}!", "success")
    return redirect(url_for("main.user_vue_dashboard"))


@main.route("/release/<int:reservation_id>")
@login_required
@role_required("user")
def release_spot(reservation_id):
    reservation = Reservation.query.get_or_404(reservation_id)

    if reservation.user_id != session["user_id"]:
        flash("Unauthorized action.", "danger")
        return redirect(url_for("main.user_vue_dashboard"))

    spot = ParkingSpot.query.get_or_404(reservation.spot_id)
    spot.is_available = True
    reservation.leaving_timestamp = datetime.utcnow()

    hours = (
        reservation.leaving_timestamp - reservation.parking_timestamp
    ).total_seconds() / 3600
    hours = max(1, int(hours))
    lot = ParkingLot.query.get(spot.lot_id)
    reservation.parking_cost = hours * lot.price

    db.session.commit()
    flash(f"Spot released. Cost: ₹{reservation.parking_cost:.2f}", "success")
    return redirect(url_for("main.user_vue_dashboard"))


@main.route("/update_leaving_time/<int:reservation_id>", methods=["POST"])
@login_required
@role_required("user")
def update_leaving_time(reservation_id):
    leaving_time_str = request.form.get("leaving_timestamp")
    if not leaving_time_str:
        flash("Leaving time is required.", "danger")
        return redirect(url_for("main.user_vue_dashboard"))

    try:
        leaving_time = datetime.strptime(leaving_time_str, "%Y-%m-%d %H:%M")
    except ValueError:
        flash("Invalid date/time format. Please use YYYY-MM-DD HH:MM.", "danger")
        return redirect(url_for("main.user_vue_dashboard"))

    reservation = Reservation.query.filter_by(
        id=reservation_id, user_id=session["user_id"]
    ).first()
    if not reservation:
        flash("Reservation not found or unauthorized.", "danger")
        return redirect(url_for("main.user_vue_dashboard"))

    reservation.leaving_timestamp = leaving_time

    hours = (
        reservation.leaving_timestamp - reservation.parking_timestamp
    ).total_seconds() / 3600
    hours = max(1, int(hours))
    lot = ParkingLot.query.get(reservation.spot.lot_id)
    reservation.parking_cost = hours * lot.price

    db.session.commit()
    flash("Leaving time updated successfully.", "success")
    return redirect(url_for("main.user_vue_dashboard"))


# ------------------ AJAX API for Admin Dashboard (Charts & Status) ------------------


@main.route("/admin/lots/status")
@login_required
@role_required("admin")
@cache.cached(timeout=60)  # ✅ cache for 60 seconds
def get_lot_status():
    lots = ParkingLot.query.all()
    lot_data = []

    for lot in lots:
        spots = ParkingSpot.query.filter_by(lot_id=lot.id).all()
        total_spots = len(spots)
        available_spots = len([s for s in spots if s.is_available])
        lot_data.append(
            {
                "id": lot.id,
                "name": lot.name,
                "location": lot.location,
                "pin_code": lot.pin_code,
                "price": lot.price,
                "total_spots": total_spots,
                "available_spots": available_spots,
                "spots": [
                    {"number": s.spot_number, "available": s.is_available}
                    for s in spots
                ],
            }
        )
    return jsonify(lot_data)


@main.route("/admin/chart_data")
@login_required
@role_required("admin")
@cache.cached(timeout=120)  # ✅ cache for 2 minutes
def chart_data():
    lots = ParkingLot.query.all()
    labels = []
    occupied = []
    total = []

    for lot in lots:
        labels.append(f"{lot.name} (ID: {lot.id})")
        total_spots = len(lot.spots)
        occupied_spots = sum(not spot.is_available for spot in lot.spots)
        total.append(total_spots)
        occupied.append(occupied_spots)

    return jsonify({"labels": labels, "occupied": occupied, "total": total})


# ------------------ Vue User Dashboard Entry + API ------------------


@main.route("/user/vue_dashboard")
@login_required
@role_required("user")
def user_vue_dashboard():
    """Entry point for Vue-based user dashboard UI."""
    return render_template("user_dashboard_vue.html")


@main.route("/api/user/dashboard_data")
@login_required
@role_required("user")
def user_dashboard_data_api():
    """Return JSON data for Vue-based user dashboard."""
    user_id = session["user_id"]

    # All lots with availability
    lots = ParkingLot.query.all()
    lots_data = []
    for lot in lots:
        available_spots_count = ParkingSpot.query.filter_by(
            lot_id=lot.id, is_available=True
        ).count()
        lots_data.append(
            {
                "id": lot.id,
                "name": lot.name,
                "location": lot.location,
                "price": lot.price,
                "available_spots": available_spots_count,
            }
        )

    # Active reservations for this user
    reservations = Reservation.query.filter_by(
        user_id=user_id, leaving_timestamp=None
    ).all()

    reservations_data = []
    lot_hours = {}

    for res in reservations:
        lot_id = res.spot.lot_id
        parked_time = (
            res.leaving_timestamp or datetime.utcnow()
        ) - res.parking_timestamp
        hours = parked_time.total_seconds() / 3600
        lot_hours[lot_id] = lot_hours.get(lot_id, 0) + hours

        reservations_data.append(
            {
                "id": res.id,
                "lot_id": res.spot.lot_id,
                "spot_number": res.spot.spot_number,
                "parking_timestamp": res.parking_timestamp.isoformat()
                if res.parking_timestamp
                else "",
            }
        )

    chart_labels = []
    chart_data = []
    for lot_id, hours in lot_hours.items():
        lot = ParkingLot.query.get(lot_id)
        if lot:
            chart_labels.append(lot.name)
            chart_data.append(round(hours, 2))

    return jsonify(
        {
            "lots": lots_data,
            "reservations": reservations_data,
            "chart_labels": chart_labels,
            "chart_data": chart_data,
        }
    )


__all__ = ["main"]
