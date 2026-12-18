from datetime import timedelta
from uuid import uuid4

from app.models import Course, Invitation
from app.models.common import utc_now
from app.services.enrollments import fingerprint


def test_access_required_for_every_course_route(browser):
    c, _ = browser
    c.headers.pop("origin")
    routes = c.get("openapi.json").json()["paths"]
    seen = set()
    for path, actions in routes.items():
        for method, spec in actions.items():
            if not set(spec.get("tags", [])).intersection(
                {"courses", "enrollments", "content"}
            ):
                continue
            seen.add((method, path))
            response = c.request(method, path.removeprefix("/api/v1/"))
            assert response.status_code == (401 if method == "get" else 403), path
            assert response.headers["cache-control"] == "no-store"
    assert len(seen) == 51


def test_invalid_or_expired_codes(browser, db, teacher, make_user, authorize):
    c, _ = browser
    course = Course(title="Доступ", teacher_id=teacher.id, status="active")
    db.add(course)
    db.flush()
    path = f"courses/{course.id}/invitation-codes"
    now = utc_now()
    for payload in [
        {"max_uses": 0, "expires_at": (now + timedelta(days=1)).isoformat()},
        {"max_uses": 1, "expires_at": (now - timedelta(seconds=10)).isoformat()},
        {"max_uses": 1, "expires_at": "2032-05-01T10:00:00"},
    ]:
        assert c.post(path, json=payload).status_code == 422
    raw = uuid4().hex
    expired = Invitation(
        course_id=course.id,
        code_hash=fingerprint(raw),
        max_uses=5,
        created_at=now - timedelta(days=1),
        expires_at=now - timedelta(seconds=5),
    )
    db.add(expired)
    db.flush()
    authorize(make_user("teacher"))
    assert c.get(path).status_code == 404
    authorize(make_user("student"))
    results = [
        c.post("enrollments/join", json={"code": token}) for token in (raw, uuid4().hex)
    ]
    assert results[0].json() == results[1].json()
    assert results[0].status_code == results[1].status_code == 400
    db.refresh(expired)
    assert expired.uses_count == 0


def test_foreign_prerequisite_and_enrollment(browser, teacher, make_user, authorize):
    c, _ = browser

    def add_topic():
        course = c.post("courses", json={"title": "Курс"}).json()
        return c.post(f"courses/{course['id']}/topics", json={"title": "Тема"}).json()

    first, second = add_topic(), add_topic()
    path = f"topics/{first['id']}/prerequisites"
    assert c.put(path, json={"topic_ids": [second["id"]]}).status_code == 404
    assert c.get(path).json() == {"topic_ids": []}
    authorize(make_user("teacher"))
    assert c.get(path).status_code == 404
    authorize(make_user("student"))
    assert c.put(path, json={"topic_ids": []}).status_code == 403
    assert c.get("enrollments/" + str(uuid4())).status_code == 404
