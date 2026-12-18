from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, Course, Enrollment, Invitation, User
from app.models.common import utc_now
from app.services import enrollments as service
from app.services.sessions import RecordedRefusal


def test_rejoin(browser, db, authorize, teacher, make_user):
    c, _ = browser
    student = make_user("student")
    course = Course(teacher_id=teacher.id, title="API", status="active")
    db.add(course)
    db.flush()
    path = f"courses/{course.id}"
    url = path + "/invitation-codes"
    payload = {"max_uses": 3, "expires_at": (utc_now() + timedelta(days=1)).isoformat()}
    result = c.post(url, json=payload)
    assert result.status_code == 201
    old = result.json()
    assert "code_hash" not in old
    new = c.post(url + "/" + old["id"] + "/regenerate", json=payload).json()
    assert "code" not in c.get(url).json()["data"][0]
    assert new["code"] not in str(db.scalars(select(AuditLog.new_data)).all())
    authorize(student)

    def join():
        return c.post("enrollments/join", json={"code": new["code"].lower()})

    assert c.post("enrollments/join", json={"code": old["code"]}).status_code == 400
    first = join().json()
    assert join().json() == first
    link = "enrollments/" + first["id"]
    assert c.get(link).json() == first
    assert c.get(path).status_code == 200
    assert c.delete(link).status_code == 204
    assert c.get(path).status_code == 404
    assert join().json() == first
    authorize(teacher)
    roster = path + "/students"
    target = roster + "/" + str(student.id)
    assert c.get(roster).json()["pagination"]["total"] == 1
    assert c.get(target).json()["email"] == student.email
    assert c.delete(target).status_code == 204
    authorize(student)
    assert c.delete(link).status_code == 409
    assert join().status_code == 400
    authorize(teacher)
    result = c.patch(target + "/status", json={"status": "rejoin_allowed"}).json()
    assert result["status"] == "revoked" and result["rejoin_allowed_at"]
    assert (
        c.patch(target + "/status", json={"status": "rejoin_allowed"}).status_code
        == 200
    )
    authorize(student)
    events = c.get("notifications").json()["data"]
    assert [n["notification_type"] for n in events] == ["access_changed"] * 2
    assert new["code"] not in str(events)
    assert join().json() == first
    assert join().json() == first
    assert c.get("enrollments").json()["pagination"]["total"] == 1
    authorize(teacher)
    assert c.get(url).json()["data"][0]["uses_count"] == 3
    assert c.patch(url + "/" + new["id"], json={"is_active": False}).status_code == 200
    authorize(student)
    assert c.get(path).status_code == 200
    assert c.get(roster).status_code == 403


def test_join_limit(browser, make_user, authorize):
    authorize(make_user("student"))
    c, _ = browser
    for _ in range(10):
        assert c.post("enrollments/join", json={"code": "wrong"}).status_code == 400
    result = c.post("enrollments/join", json={"code": "wrong"})
    assert result.status_code == 429 and int(result.headers["retry-after"]) > 0


@pytest.mark.parametrize("same_student", [False, True])
def test_last_slot(db_engine, same_student):
    with Session(db_engine, expire_on_commit=False) as db, db.begin():
        users = [
            User(
                email=f"{uuid4()}@example.com",
                role=role,
                first_name="A",
                last_name="B",
                password_hash="test",
            )
            for role in ["teacher", "student", "student"]
        ]
        db.add_all(users)
        db.flush()
        course = Course(teacher_id=users[0].id, title="Slots", status="active")
        db.add(course)
        db.flush()
        tokens = [uuid4().hex for _ in range(2 if same_student else 1)]
        for t in tokens:
            db.add(
                Invitation(
                    course_id=course.id,
                    code_hash=service.fingerprint(t),
                    expires_at=utc_now() + timedelta(days=1),
                    max_uses=1,
                )
            )
    start = Barrier(2, timeout=10)

    def attempt(i):
        with Session(db_engine) as db, db.begin():
            start.wait()
            user = db.get(
                User, users[1 if same_student else i + 1].id, with_for_update=True
            )
            try:
                return service.join(db, user, tokens[i if same_student else 0])["id"]
            except RecordedRefusal:
                return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(attempt, [0, 1]))
    assert results.count(None) == (0 if same_student else 1)
    with Session(db_engine) as db:
        assert (
            db.scalar(
                select(func.sum(Invitation.uses_count)).where(
                    Invitation.course_id == course.id
                )
            )
            == 1
        )
        assert (
            db.scalars(
                select(Enrollment.id).where(Enrollment.course_id == course.id)
            ).one()
            in results
        )
