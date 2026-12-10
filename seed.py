"""
Fill SmartOps with demo data so you can see it working straight away.

    python seed.py

Creates a demo account (username: demo, password: demo12345) with customers
at different levels of silence. Safe to run twice: it skips if demo exists.
For local use only. Do not run this against a real, live database.
"""
from datetime import timedelta

import risk
from app import create_app
from models import Customer, User, db

DEMO_CUSTOMERS = [
    ("Emeka Okafor", "0803 111 2222", "Wedding cake order", 28),
    ("Ibrahim Musa", "0806 333 4444", "Bulk fabric purchase", 20),
    ("Amaka Nwosu", "0809 555 6666", "Hair braiding", 16),
    ("Tunde Bello", "0802 777 8888", "Phone repair", 10),
    ("Ngozi Eze", "0805 999 0000", "2 bags of rice", 8),
    ("Chidi Obi", "0701 234 5678", "Catering for office party", 3),
    ("Fatima Yusuf", "0812 345 6789", "Ankara dress", 1),
]


def seed():
    app = create_app()
    with app.app_context():
        if User.query.filter_by(username="demo").first():
            print("Demo account already exists. Nothing to do.")
            return
        user = User(username="demo", email="demo@smartops.local")
        user.set_password("demo12345")
        db.session.add(user)
        db.session.flush()
        now = risk.utcnow()
        for name, phone, request_text, days in DEMO_CUSTOMERS:
            db.session.add(Customer(
                name=name, phone=phone, request=request_text,
                last_contacted=now - timedelta(days=days), user_id=user.id,
            ))
        db.session.commit()
        print("Demo data added. Log in with: demo / demo12345")


if __name__ == "__main__":
    seed()
