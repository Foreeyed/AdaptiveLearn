from sqlalchemy import exists, select, text
from sqlalchemy.orm import Session

from app.models import User


def lock_admin_bootstrap(session: Session) -> None:
    # Only bootstrap takes this lock. Serialize even when the users table is empty.
    session.execute(text("SELECT pg_advisory_xact_lock(1095517518, 1)"))


def admin_exists(session: Session) -> bool:
    return bool(session.scalar(select(exists().where(User.role == "admin"))))


def email_exists(session: Session, email: str) -> bool:
    return bool(session.scalar(select(exists().where(User.email == email))))
