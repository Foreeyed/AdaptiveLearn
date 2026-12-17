"""One-time trusted CLI bootstrap. No HTTP entry point."""

from email_validator import EmailNotValidError, validate_email
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from app.models import AuditLog, User
from app.models.common import utc_now
from app.repositories import users


class BootstrapError(ValueError):
    pass


def normalize_email(email: str) -> str:
    address = email.strip().lower()
    try:
        validate_email(address, check_deliverability=False)
    except EmailNotValidError:
        raise BootstrapError("Некорректный адрес электронной почты.") from None
    return address


def _name(value: str) -> str:
    value = value.strip()
    if not 1 <= len(value) <= 100 or "\x00" in value:
        raise BootstrapError("Имя и фамилия должны содержать от 1 до 100 символов.")
    return value


def create_first_admin(
    sessions: sessionmaker[Session],
    *,
    email: str,
    first_name: str,
    last_name: str,
    password: str,
    email_confirmed: bool,
) -> None:
    if not email_confirmed:
        raise BootstrapError("Адрес не подтверждён.")
    address = normalize_email(email)
    admin = User(
        email=address,
        first_name=_name(first_name),
        last_name=_name(last_name),
        password_hash=hash_password(password),
        email_verified_at=utc_now(),
        role="admin",
        status="active",
    )
    try:
        with sessions.begin() as session:
            users.lock_admin_bootstrap(session)
            if users.admin_exists(session):
                raise BootstrapError("Администратор уже существует.")
            if users.email_exists(session, address):
                raise BootstrapError("Адрес уже занят.")
            session.add(admin)
            session.flush()
            session.add(
                AuditLog(
                    action="admin.bootstrap",
                    entity_type="user",
                    entity_id=admin.id,
                    new_data={"role": admin.role, "status": admin.status},
                )
            )
    except IntegrityError as error:
        # A concurrent registration can claim the address after our check.
        if (
            getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            == "uq_users_email"
        ):
            raise BootstrapError("Адрес уже занят.") from None
        raise
