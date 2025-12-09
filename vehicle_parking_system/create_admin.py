from app import create_app
from extensions import db
from models import User
from werkzeug.security import generate_password_hash

app = create_app()
with app.app_context():
    # Delete any extra admins
    User.query.filter(User.role == "admin").delete()

    # Create single superuser admin
    admin = User(
        username="admin",
        password=generate_password_hash("admin123"),
        role="admin"
    )
    db.session.add(admin)
    db.session.commit()
    print("Admin setup complete!")
