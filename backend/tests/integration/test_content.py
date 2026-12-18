import pytest

from app.models import Course, Enrollment, Prerequisite, Topic
from app.services.publication import problems


@pytest.fixture
def lesson(db, teacher, browser, make_user, authorize):
    course = Course(title="Алгебра", teacher_id=teacher.id)
    db.add(course)
    db.flush()
    topic = Topic(course_id=course.id, title="Матрицы", position=1, is_required=True)
    student = make_user("student")
    db.add_all([topic, Enrollment(student_id=student.id, course_id=course.id)])
    db.flush()

    def switch(status="active"):
        db.refresh(course)
        course.status = status
        db.flush()
        authorize(student if status == "active" else teacher)

    return browser[0], f"topics/{topic.id}/", course, student, switch


def create(c, endpoint, **data):
    res = c.post(endpoint, json={"title": "Шаг", **data})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_materials(lesson, authorize, make_user):
    c, path, _, _, switch = lesson
    url = path + "materials"
    for bad in [
        "<script>alert(1)</script>",
        "![x](https://a.org)",
        "[x](javascript:alert(1))",
        "[x](/relative)",
        " ",
    ]:
        assert c.post(url, json={"title": "x", "content": bad}).status_code == 422
    a = create(c, url, content="**Пример** [1](https://example.org)")
    b = create(c, url, content="2")
    m = "materials/" + a
    assert c.patch(m, json={"tier": "extended"}).json()["tier"] == "extended"
    assert c.patch(url + "/reorder", json={"material_ids": [a, a]}).status_code == 422
    assert c.patch(url + "/reorder", json={"material_ids": [b, a]}).status_code == 204
    assert c.get(url).json()["data"][0]["id"] == b
    links = m + "/links"
    assert (
        c.post(links, json={"title": "x", "url": "data:text/plain,x"}).status_code
        == 422
    )
    lid = create(c, links, url="https://example.org")
    assert c.get(m).json()["links"][0]["id"] == lid
    assert c.delete(links + "/" + lid).status_code == 204
    assert not c.get(m).json()["links"]
    authorize(make_user("teacher"))
    assert c.get(m).status_code == 404
    switch()
    assert c.post(m + "/archive").status_code == 403
    p = m + "/progress"
    assert not c.get(p).json()["is_completed"]
    stamp = c.put(p, json={"is_completed": True}).json()["completed_at"]
    assert (
        stamp and c.put(p, json={"is_completed": True}).json()["completed_at"] == stamp
    )
    assert c.put(p, json={"is_completed": False}).json()["completed_at"] is None
    authorize(make_user("student"))
    assert c.get(p).status_code == 404
    switch("suspended")
    assert c.post(m + "/archive").json()["archived_at"]
    switch()
    assert c.get(m).status_code == 404


def test_versions(lesson, teacher, authorize, make_user, db):
    c, path, course, student, switch = lesson
    task = "tasks/" + create(
        c, path + "tasks", task_type="text_answer", description="Задача"
    )
    url = task + "/submissions"
    queue = f"courses/{course.id}/submissions"
    switch()
    answer = {"text_answer": "Первая"}
    sid = c.post(url, json=answer).json()["id"]
    assert c.post(url, json=answer).status_code == 409
    assert c.get(queue).status_code == 403
    first = f"submissions/{sid}"
    assert c.get(first).json()["text_answer"] == "Первая"
    review = {"review_status": "revision_requested", "comment": "Уточните"}
    assert c.post(first + "/review", json=review).status_code == 403
    authorize(teacher)
    assert c.get(queue + "?status=submitted").json()["data"][0]["id"] == sid
    assert c.post(first + "/review", json=review | {"score": 90}).status_code == 422
    assert c.post(first + "/review", json=review).status_code == 200
    assert c.post(first + "/review", json=review).status_code == 409
    other = make_user("student")
    db.add(Enrollment(course_id=course.id, student_id=other.id))
    db.flush()
    authorize(other)
    assert c.get(first).status_code == 404
    assert not c.get(url + "/me").json()["data"]
    assert c.post(first + "/resubmit", json=answer).status_code == 404
    authorize(student)
    second = c.post(first + "/resubmit", json={"text_answer": "Вторая"}).json()
    assert second["submission_number"] == 2
    assert c.post(first + "/resubmit", json=answer).status_code == 404
    authorize(teacher)
    accept = {"review_status": "accepted", "comment": "Да", "score": "91.25"}
    assert (
        c.post("submissions/" + second["id"] + "/review", json=accept).json()["status"]
        == "completed"
    )
    switch("suspended")
    assert c.patch(task, json={"task_type": "self_assessment"}).status_code == 409
    assert c.post(task + "/archive").status_code == 200
    switch()
    events = c.get("notifications").json()["data"]
    assert sum(n["notification_type"] == "submission_review" for n in events) == 2
    history = c.get(url + "/me").json()["data"]
    assert [v["text_answer"] for v in history] == ["Вторая", "Первая"]
    assert history[0]["reviews"][0]["score"] == "91.25"
    assert history[1]["reviews"][0]["comment"] == "Уточните"
    assert c.post(url, json=answer).status_code == 404


def test_auto_and_self(lesson, db):
    c, path, course, _, switch = lesson
    url = path + "tasks"
    auto = {"title": "Тест", "description": "Вопросы", "task_type": "auto_test"}
    assert c.post(url, json=auto).status_code == 422
    config = {"single_choice_count": 1, "multiple_choice_count": 0}
    tid = create(c, url, **auto, config=config)
    assert any("Автотест" in issue for issue in problems(db, course.id))
    assert c.patch("tasks/" + tid, json={"task_type": "text_answer"}).status_code == 409
    task = "tasks/" + create(
        c, url, task_type="self_assessment", description="Практика"
    )
    switch()
    data = {"submission_data": {"v": 1, "completed": True}}
    assert c.post("tasks/" + tid + "/submissions", json=data).status_code == 422
    assert c.post(task + "/submissions", json={"text_answer": "x"}).status_code == 422
    result = c.post(task + "/submissions", json=data).json()
    assert result["status"] == "completed" and result["completed_at"]
    assert c.post(task + "/submissions", json=data).json()["id"] == result["id"]


def test_prerequisite(lesson, db):
    c, path, course, _, switch = lesson
    from uuid import UUID

    parent = Topic(course_id=course.id, title="Введение", position=2, is_required=True)
    db.add(parent)
    db.flush()
    db.add(
        Prerequisite(
            course_id=course.id,
            topic_id=UUID(path.split("/")[1]),
            prerequisite_topic_id=parent.id,
        )
    )
    db.flush()
    mid = create(c, path + "materials", content="Содержание")
    switch()
    assert c.get(path + "tasks").status_code == 403
    assert c.get("materials/" + mid).status_code == 403


def test_parallel_submission_and_review(db_engine):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import uuid4

    from fastapi import HTTPException
    from sqlalchemy.orm import Session

    from app.api.v1.content_types import Decision, TextSubmission
    from app.models import Task, User
    from app.services import practice

    with Session(db_engine, expire_on_commit=False) as db, db.begin():
        teacher, student = [
            User(
                email=f"{uuid4()}@example.com",
                role=role,
                first_name="A",
                last_name="B",
                password_hash="test",
            )
            for role in ["teacher", "student"]
        ]
        db.add_all([teacher, student])
        db.flush()
        course = Course(title="Проверка", teacher_id=teacher.id, status="active")
        db.add(course)
        db.flush()
        topic = Topic(course_id=course.id, title="Тема", position=1, is_required=True)
        db.add_all([topic, Enrollment(student_id=student.id, course_id=course.id)])
        db.flush()
        task = Task(
            course_id=course.id,
            topic_id=topic.id,
            title="Текст",
            description="Задание",
            position=1,
            task_type="text_answer",
        )
        db.add(task)

    def race(action):
        start = Barrier(2, timeout=10)

        def run():
            try:
                with Session(db_engine, autoflush=False) as db, db.begin():
                    start.wait()
                    return action(db)["id"]
            except HTTPException as error:
                assert error.status_code == 409
                return None

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: run(), range(2)))
        assert results.count(None) == 1
        return next(r for r in results if r)

    sid = race(
        lambda db: practice.submit(
            db, student, TextSubmission(text_answer="ответ"), tid=task.id
        )
    )
    assert (
        race(
            lambda db: practice.review(
                db,
                teacher,
                sid,
                Decision(review_status="accepted", score=100, comment="OK"),
            )
        )
        == sid
    )
