from ipaddress import IPv4Address, IPv6Address
from uuid import UUID

from sqlalchemy import CheckConstraint, Index, Text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.common import Entity, user_fk


class AuditLog(Entity, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint("btrim(action) <> ''", name="action"),
        CheckConstraint("btrim(entity_type) <> ''", name="entity_type"),
        CheckConstraint("jsonb_typeof(old_data) = 'object'", name="old_data"),
        CheckConstraint("jsonb_typeof(new_data) = 'object'", name="new_data"),
        Index(None, "created_at"),
        Index(None, "user_id", "created_at"),
        Index(None, "entity_type", "entity_id", "created_at"),
    )

    user_id: Mapped[UUID | None] = mapped_column(user_fk())
    action: Mapped[str] = mapped_column(Text)
    entity_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[UUID | None]
    old_data: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    new_data: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    ip_address: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
