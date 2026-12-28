import getpass
import sys

from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.database.database import DATABASE_URL, SessionLocal
from app.models.user import User
from app.utils.security import hash_password


def main():
    database = make_url(DATABASE_URL)

    if database.host not in {"localhost", "127.0.0.1", "::1"}:
        print("ERROR: Admin creation is restricted to a local database.")
        sys.exit(1)

    with SessionLocal() as db:
        existing_admin = db.scalar(
            select(User).where(User.role == "admin")
        )

        if existing_admin:
            print("An administrator already exists.")
            return

        print("CREATE FIRST RYDEAPPEAL ADMINISTRATOR")
        print("-------------------------------------")

        full_name = input("Full name: ").strip()
        phone_number = input("Phone number: ").strip()
        email = input("Email address: ").strip().lower()

        password = getpass.getpass("Password: ")
        confirm_password = getpass.getpass("Confirm password: ")

        if not all([full_name, phone_number, email, password]):
            print("ERROR: All fields are required.")
            return

        if password != confirm_password:
            print("ERROR: Passwords do not match.")
            return

        if len(password) < 8:
            print("ERROR: Password must contain at least 8 characters.")
            return

        existing_user = db.scalar(
            select(User).where(
                (User.email == email) |
                (User.phone_number == phone_number)
            )
        )

        if existing_user:
            print("ERROR: Email or phone number already exists.")
            return

        admin = User(
            full_name=full_name,
            phone_number=phone_number,
            email=email,
            password=hash_password(password),
            role="admin",
        )

        db.add(admin)
        db.commit()

        print("\nAdministrator created successfully.")
        print(f"Admin email: {email}")


if __name__ == "__main__":
    main()