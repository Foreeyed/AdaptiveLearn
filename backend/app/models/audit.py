from ipaddress import IPv4Address, IPv6Address
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, Index, Text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.common import Entity, Timestamp, user_fk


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


class BackupLog(Base):
    __tablename__ = "backup_logs"
    __table_args__ = (
        Index(None, "started_at"),
        Index(None, "status", "started_at"),
        CheckConstraint(
            "backup_type IN ('automatic','manual') AND (backup_type='automatic' OR created_by IS NOT NULL)",
            name="author",
        ),
        CheckConstraint(
            "status IN ('running','succeeded','verified','failed') AND (status='running')=(finished_at IS NULL) AND (finished_at IS NULL OR finished_at>=started_at)",
            name="state",
        ),
        CheckConstraint(
            "status NOT IN ('succeeded','verified') OR (file_size IS NOT NULL AND file_size>0 AND checksum IS NOT NULL AND octet_length(checksum)=32)",
            name="file",
        ),
        CheckConstraint(
            "(status!='verified' OR verified_at IS NOT NULL) AND (status!='failed' OR (error_message IS NOT NULL AND btrim(error_message)<>''))",
            name="result",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    backup_path: Mapped[str] = mapped_column(Text)
    status: Mapped[str]
    file_size: Mapped[int | None] = mapped_column(BigInteger)
    backup_type: Mapped[str]
    created_by: Mapped[UUID | None] = mapped_column(user_fk())
    checksum: Mapped[bytes | None]
    alembic_revision: Mapped[str] = mapped_column(Text)
    started_at: Mapped[Timestamp]
    finished_at: Mapped[Timestamp | None]
    verified_at: Mapped[Timestamp | None]
    error_message: Mapped[str | None] = mapped_column(Text)
