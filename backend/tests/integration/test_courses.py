from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Course, Topic, User
from app.services import curriculum


def test_courses(browser, teacher, authorize, make_user):
    c, _ = browser
    result = c.post("courses", json={"title": "  Алгебра  "})
    assert result.status_code == 201
    data = result.json()
    assert data["title"] == "Алгебра" and data["status"] == "draft"
    assert (
        Decimal(data["exam_threshold"]) == 70
        and Decimal(data["mastery_threshold"]) == 80
    )
    url = "courses/" + data["id"]
    for change in [
        {"title": " "},
        {"mastery_threshold": 49.99},
        {"exam_threshold": 100.01},
        {"mastery_threshold": "80.001"},
        {"status": "active"},
        {"teacher_id": str(uuid4())},
        {"title": None},
        {},
    ]:
        assert c.patch(url, json=change).status_code == 422
    assert (
        c.patch(
            url, json={"mastery_threshold": "79.99", "exam_threshold": 0}
        ).status_code
        == 200
    )
    assert c.get("courses").json()["data"][0]["mastery_threshold"] == "79.99"
    assert c.get("courses?page=2").json()["data"] == []
    assert c.get("courses?page_size=101").status_code == 422
    authorize(make_user("teacher"))
    assert c.get(url).status_code == 404
    assert c.patch(url, json={"title": "B"}).status_code == 404
    authorize(make_user("student"))
    assert c.get(url).status_code == 404
    assert c.post("courses", json={"title": "C"}).status_code == 403


def test_topics(browser, teacher):
    c, _ = browser
    url = "courses/" + c.post("courses", json={"title": "Математика"}).json()["id"]
    path = url + "/topics"
    ids = [c.post(path, json={"title": name}).json()["id"] for name in "ABC"]
    a, b, d = ["topics/" + tid for tid in ids]
    assert c.patch(a, json={"is_required": False}).status_code == 200
    assert c.get(url + "/statistics").json()["required_topics"] == 2
    assert c.patch(path + "/reorder", json={"topic_ids": ids[:2]}).status_code == 409
    assert c.patch(path + "/reorder", json={"topic_ids": ids[::-1]}).status_code == 204
    assert [row["id"] for row in c.get(path).json()["data"]] == ids[::-1]

    def link(topic, targets):
        return c.put(topic + "/prerequisites", json={"topic_ids": targets})

    assert link(b, ids[:1]).status_code == 200
    assert link(d, ids[1:2]).status_code == 200
    version = c.get(url).json()["curriculum_version"]
    assert link(d, ids[1:2]).status_code == 200
    assert link(a, ids[2:]).status_code == 409
    assert link(a, ids[:1]).status_code == 409
    assert link(a, [str(uuid4())]).status_code == 404
    assert c.get(url).json()["curriculum_version"] == version
    assert c.post(a + "/archive").status_code == 409
    assert link(b, []).status_code == 200
    assert c.post(a + "/archive").json()["archived_at"]
    assert c.get(path).json()["pagination"]["total"] == 2
    assert link(b, ids[:1]).status_code == 404


def test_parallel_cycle(db_engine):
    with Session(db_engine, expire_on_commit=False) as db, db.begin():
        owner = User(
            email=f"{uuid4()}@example.com",
            role="teacher",
            first_name="A",
            last_name="B",
            password_hash="test",
        )
        db.add(owner)
        db.flush()
        course = Course(title="Graph", teacher_id=owner.id)
        db.add(course)
        db.flush()
        pair = [
            Topic(course_id=course.id, title=str(i), position=i, is_required=True)
            for i in [1, 2]
        ]
        db.add_all(pair)
    start = Barrier(2, timeout=10)

    def change(i):
        try:
            with Session(db_engine) as db, db.begin():
                start.wait()
                curriculum.replace(db, owner, pair[i].id, [pair[1 - i].id])
            return 200
        except HTTPException as error:
            return error.status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(change, [0, 1])) == [200, 409]
