from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import BackupLog
from app.models.common import utc_now
from app.services import demo


def test_demo_refuses_non_demo_database():
    with pytest.raises(ValueError, match="adaptive_demo"):
        demo.seed()


def test_backup_journal_constraints(db):
    now = utc_now()
    fields = {
        "backup_path": "archive",
        "backup_type": "automatic",
        "started_at": now,
        "status": "verified",
        "alembic_revision": "0011_backups",
        "file_size": 128,
        "checksum": bytes(32),
        "verified_at": now,
        "finished_at": now,
    }
    for change in (
        {"backup_type": "manual"},
        {"status": "running"},
        {"status": "failed"},
        {"checksum": bytes(31)},
        {"verified_at": None},
        {"file_size": 0},
        {"finished_at": None},
    ):
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(BackupLog(id=uuid4(), **(fields | change)))
            db.flush()
    db.add(BackupLog(id=uuid4(), **fields))
    db.flush()
