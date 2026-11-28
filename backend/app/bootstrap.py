import argparse
from getpass import getpass

from sqlalchemy import select

from .database import SessionLocal
from .models import Organization, User
from .security import PASSWORDS
from .seed import seed_rules


def provision(organization: str, email: str, name: str, password: str) -> None:
    if not 2 <= len(organization) <= 120 or not 2 <= len(name) <= 120 or len(email) > 254 or "@" not in email:
        raise ValueError("Enter a valid organization, administrator name and email")
    if not 12 <= len(password) <= 128:
        raise ValueError("Use a password of 12–128 characters")
    with SessionLocal() as db:
        if db.scalar(select(Organization.id).where(Organization.name == organization)) or db.scalar(
            select(User.id).where(User.email == email)
        ):
            raise ValueError("An organization or administrator with this identity already exists")
        org = Organization(name=organization, settings={"currency": "INR", "notifications": True})
        db.add(org)
        db.flush()
        user = User(
            org_id=org.id, name=name, email=email, role="administrator", password_hash=PASSWORDS.hash(password)
        )
        db.add(user)
        db.flush()
        seed_rules(db, user)
        db.commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Provision an administrator and an organization in the migrated database."
    )
    parser.add_argument("organization")
    parser.add_argument("email")
    parser.add_argument("name")
    args = parser.parse_args()
    first = getpass("Administrator password: ")
    second = getpass("Confirm password: ")
    if first != second:
        parser.error("Passwords differ")
    try:
        provision(args.organization.strip(), args.email.strip().lower(), args.name.strip(), first)
    except ValueError as exc:
        parser.error(str(exc))
    print("Organization and initial administrator created.")
