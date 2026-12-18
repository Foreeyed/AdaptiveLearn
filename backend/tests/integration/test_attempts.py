from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.models import Attempt, Course, Enrollment, Submission, Topic
from app.models.common import utc_now
from app.services import attempts


@pytest.fixture
def exam(browser, db, teacher, make_user, authorize):
    c = browser[0]
    course = Course(title="Алгебра", teacher_id=teacher.id)
    db.add(course)
    db.flush()
    cid = str(course.id)
    t = Topic(title="Матрицы", course_id=course.id, position=1, is_required=True)
    student = make_user("student")
    e = Enrollment(student_id=student.id, course_id=course.id)
    db.add_all([t, e])
    db.flush()
    path = f"topics/{t.id}/"
    q = c.post(
        path + "questions",
        json={
            "question_text": "2 + 2",
            "question_type": "single_choice",
            "explanation": "Сложение",
            "options": [
                {"option_text": "4", "is_correct": True},
                {"option_text": "5", "is_correct": False},
            ],
        },
    )
    assert q.status_code == 201, q.text
    counts = {"single_choice_count": 1, "multiple_choice_count": 0}
    task = c.post(
        path + "tasks",
        json={
            "task_type": "auto_test",
            "description": "Счёт",
            "title": "Практика",
            "config": counts | {"time_limit_minutes": 1},
        },
    )
    assert task.status_code == 201, task.text
    for kind in ("diagnostic", "intermediate", "final"):
        url = f"courses/{cid}/tests/configs/{kind}"
        payload = {"is_active": True, "topics": [counts | {"topic_id": str(t.id)}]}
        assert c.put(url, json=payload).status_code == 200
        assert c.put(url, json=payload).json() == c.get(url).json()
    assert (
        c.patch(f"courses/{cid}/status", json={"status": "active"}).status_code == 200
    )
    authorize(student)

    def start(kind="intermediate"):
        if kind == "auto_test":
            return c.post("tasks/" + task.json()["id"] + "/auto-attempts/start")
        data = {"test_type": kind, "course_id": cid}
        if kind == "intermediate":
            data["topic_id"] = str(t.id)
        return c.post("tests/start", json=data)

    return c, start, student, cid


def opened(response):
    assert response.status_code == 201, response.text
    assert "is_correct" not in response.text and "explanation" not in response.text
    data = response.json()
    return "tests/attempts/" + data["id"], data["questions"][0]


def test_diagnostic(exam, authorize, make_user, teacher):
    c, start, _student, cid = exam
    path, q = opened(start("diagnostic"))
    assert start().status_code == 409
    assert c.post(path + "/cancel").status_code == 409
    assert (
        c.delete("enrollments/" + c.get(path).json()["enrollment_id"]).status_code
        == 409
    )
    assert c.get(path + "/result").status_code == 409
    url = path + "/answers/" + q["id"]
    key = q["options"][0]["id"]
    for ids in [[key, key], [str(uuid4())], [key, q["options"][1]["id"]]]:
        assert c.put(url, json={"selected_option_ids": ids}).status_code == 422
    assert c.put(url, json={"selected_option_ids": [key]}).status_code == 200
    assert c.post(path + "/resume").json()["questions"][0]["selected_option_ids"] == [
        key
    ]
    result = c.post(path + "/submit").json()
    assert result["correct_count"] == result["topics"][0]["correct_count"] == 1
    assert result == c.post(path + "/submit").json() == c.get(path + "/result").json()
    assert "is_correct" not in c.get(path).text
    assert c.put(url, json={"selected_option_ids": []}).status_code == 409
    assert start("diagnostic").status_code == 409
    assert len(c.get("tests/attempts?course_id=" + cid).json()["data"]) == 1
    authorize(make_user("student"))
    assert c.get(path + "/result").status_code == 404
    assert not c.get("tests/attempts").json()["data"]
    authorize(teacher)
    assert c.get(path).status_code == 403


@pytest.mark.parametrize("expire", [False, True])
def test_practice(exam, db, monkeypatch, expire):
    c, start, _, _ = exam
    other, _ = opened(start())
    assert start().status_code == 409
    path, q = opened(start("auto_test"))
    assert start("diagnostic").status_code == 409
    url = path + "/answers/" + q["id"]
    assert (
        c.put(url, json={"selected_option_ids": [q["options"][1]["id"]]}).status_code
        == 200
    )
    if expire:
        monkeypatch.setattr(
            attempts, "utc_now", lambda: utc_now() + timedelta(minutes=2)
        )
        assert c.put(url, json={"selected_option_ids": []}).status_code == 409
    assert c.post(path + "/submit").status_code == (409 if expire else 200)
    result = c.get(path + "/result").json()
    assert result["task_completed"] and result["correct_count"] == 0
    assert result["status"] == ("expired" if expire else "submitted")
    assert c.post(other + "/cancel").json()["cancel_reason"] == "student_cancelled"
    assert c.get(other + "/result").status_code == 409
    path, q = opened(start("auto_test"))
    assert c.get(path + "/status").json()["attempt_number"] == 2
    for ids in [[q["options"][0]["id"]], []]:
        assert (
            c.put(
                path + "/answers/" + q["id"], json={"selected_option_ids": ids}
            ).status_code
            == 200
        )
    assert not c.post(path + "/submit").json()["task_completed"]
    assert (
        len(
            db.scalars(
                select(Submission).filter_by(
                    enrollment_id=UUID(result["enrollment_id"])
                )
            ).all()
        )
        == 1
    )


@pytest.mark.parametrize(
    "reason",
    [
        "course_archived",
        "course_suspended",
        "account_blocked",
        "student_left",
        "access_revoked",
    ],
)
def test_access(exam, teacher, db, make_user, authorize, reason):
    c, start, student, cid = exam
    path, _q = opened(
        start("intermediate" if reason == "student_left" else "diagnostic")
    )
    eid = c.get(path).json()["enrollment_id"]
    if reason == "student_left":
        assert c.delete("enrollments/" + eid).status_code == 204
    elif reason == "account_blocked":
        authorize(make_user("admin"))
        assert c.post(f"admin/users/{student.id}/block").status_code == 200
    else:
        authorize(teacher)
        if reason == "access_revoked":
            assert c.delete(f"courses/{cid}/students/{student.id}").status_code == 204
        elif reason == "course_archived":
            assert c.post(f"courses/{cid}/archive").status_code == 200
        else:
            assert (
                c.patch(
                    f"courses/{cid}/status", json={"status": "suspended"}
                ).status_code
                == 200
            )
    row = db.get(Attempt, UUID(path.split("/")[-1]))
    assert row.cancel_reason == reason and row.score_percent is None


def test_concurrent_lifecycle(db_engine, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from fastapi import HTTPException
    from sqlalchemy.orm import Session

    from app.models import Question, QuestionOption, TopicResult, User
    from app.models import TestConfig as Config
    from app.models import TestTopicConfig as Quota
    from app.services import assessment_results

    with Session(db_engine, expire_on_commit=False) as db, db.begin():
        teacher, student = [
            User(
                email=f"{uuid4()}@example.com",
                role=role,
                first_name="A",
                last_name="B",
                password_hash="test",
                email_verified_at=utc_now(),
            )
            for role in ["teacher", "student"]
        ]
        db.add_all([teacher, student])
        db.flush()
        course = Course(teacher_id=teacher.id, title="Гонки", status="active")
        db.add(course)
        db.flush()
        topic = Topic(course_id=course.id, title="Числа", position=1, is_required=True)
        db.add_all([topic, Enrollment(student_id=student.id, course_id=course.id)])
        db.flush()
        q = Question(
            topic_id=topic.id, question_text="2 + 2", question_type="single_choice"
        )
        db.add(q)
        db.flush()
        db.add_all(
            QuestionOption(
                question_id=q.id, position=i, option_text=str(i + 3), is_correct=i == 1
            )
            for i in [1, 2]
        )
        for kind in ("diagnostic", "intermediate"):
            cfg = Config(
                course_id=course.id,
                test_type=kind,
                is_active=True,
                time_limit_minutes=1,
            )
            db.add(cfg)
            db.flush()
            db.add(
                Quota(
                    course_id=course.id,
                    test_config_id=cfg.id,
                    topic_id=topic.id,
                    test_type=kind,
                    single_choice_count=1,
                    multiple_choice_count=0,
                )
            )

    def race(*actions):
        barrier = Barrier(len(actions), timeout=10)

        def run(action):
            with Session(db_engine, autoflush=False) as db, db.begin():
                barrier.wait()
                try:
                    if action == "sweep":
                        assessment_results.sweep()
                        return None
                    if action in ("diagnostic", "intermediate"):
                        return attempts.start(
                            db,
                            student,
                            action,
                            course.id,
                            topic.id if action == "intermediate" else None,
                        )["id"]
                    return attempts.operate(db, student, aid, action)["status"]
                except HTTPException as exc:
                    assert exc.status_code == 409
                    return None

        with ThreadPoolExecutor(len(actions)) as pool:
            return list(pool.map(run, actions))

    first = race("intermediate", "intermediate")
    assert first.count(None) == 1
    aid = next(filter(None, first))
    assert race("submit", "submit") == ["submitted", "submitted"]
    with Session(db_engine) as db:
        assert (
            db.scalars(select(TopicResult).filter_by(attempt_id=aid))
            .one()
            .correct_count
            == 0
        )
    second = race("intermediate", "diagnostic")
    assert second.count(None) == 1
    aid = next(filter(None, second))

    def later():
        return utc_now() + timedelta(minutes=2)

    monkeypatch.setattr(attempts, "utc_now", later)
    monkeypatch.setattr(assessment_results, "utc_now", later)
    race("submit", "cancel", "sweep")
    with Session(db_engine) as db:
        assert db.get(Attempt, aid).status == "expired"
        assert (
            db.scalars(select(TopicResult).filter_by(attempt_id=aid))
            .one()
            .correct_count
            == 0
        )


def test_sealed_history(exam, db, teacher, authorize, make_user):
    from sqlalchemy import update
    from sqlalchemy.exc import DBAPIError

    from app.models import Answer, Snapshot, TopicResult

    c, start, student, cid = exam
    config = f"courses/{cid}/tests/configs"
    assert c.get(config).status_code == 403
    path, q = opened(start())
    aid = UUID(path.split("/")[-1])
    sid = UUID(q["id"])
    assert (
        c.put(
            path + "/answers/" + q["id"],
            json={"selected_option_ids": [q["options"][0]["id"]]},
        ).status_code
        == 200
    )
    before = c.post(path + "/submit").json()
    assert before["correct_count"] == 1
    bank_id = db.get(Snapshot, sid).question_id
    for statement in [
        update(Attempt).where(Attempt.id == aid).values(config_snapshot={}),
        update(Snapshot).where(Snapshot.id == sid).values(question_snapshot={}),
        update(Answer)
        .where(Answer.attempt_question_id == sid)
        .values(selected_option_ids=[]),
        update(TopicResult)
        .where(TopicResult.attempt_id == aid)
        .values(correct_count=0, score_percent=0),
    ]:
        with (
            pytest.raises(DBAPIError, match="Immutable attempt history"),
            db.begin_nested(),
        ):
            db.execute(statement)
    authorize(make_user("teacher"))
    assert c.get(config).status_code == 404
    authorize(teacher)
    assert len(c.get(config).json()) == 3
    status = f"courses/{cid}/status"
    assert c.patch(status, json={"status": "suspended"}).status_code == 200
    assert (
        c.patch(
            f"questions/{bank_id}", json={"question_text": "Новая версия"}
        ).status_code
        == 200
    )
    assert c.patch(status, json={"status": "active"}).status_code == 200
    authorize(student)
    assert c.get(path + "/result").json() == before
    assert opened(start())[1]["question_text"] == "Новая версия"


def test_expiration_precedes_suspension(exam, db, teacher, authorize, monkeypatch):
    from app.services import assessment_results

    c, start, student, cid = exam
    path, q = opened(start("auto_test"))
    assert (
        c.put(
            path + "/answers/" + q["id"],
            json={"selected_option_ids": [q["options"][1]["id"]]},
        ).status_code
        == 200
    )
    other, _ = opened(start())
    authorize(teacher)
    monkeypatch.setattr(
        assessment_results, "utc_now", lambda: utc_now() + timedelta(minutes=2)
    )
    assert (
        c.patch(f"courses/{cid}/status", json={"status": "suspended"}).status_code
        == 200
    )
    aid = UUID(path.split("/")[-1])
    assert db.get(Attempt, aid).status == "expired"
    assert (
        db.get(Attempt, UUID(other.split("/")[-1])).cancel_reason == "course_suspended"
    )
    assert (
        db.scalars(select(Submission).filter_by(test_attempt_id=aid)).one().status
        == "completed"
    )
    authorize(student)
    assert c.get(path + "/result").status_code == 404


def test_final_slots_and_review(exam, db, teacher, authorize):
    c, start, student, cid = exam
    url = f"courses/{cid}/learning-plan"
    assert not c.get(url).json()["exam_available"]
    assert start("final").status_code == 409

    def answer(kind):
        path, q = opened(start(kind))
        assert (
            c.put(
                path + "/answers/" + q["id"],
                json={"selected_option_ids": [q["options"][0]["id"]]},
            ).status_code
            == 200
        )
        return path

    c.post(answer("diagnostic") + "/submit")
    for kind in ["auto_test", "intermediate"]:
        other = answer(kind)
        assert not c.get(url).json()["exam_available"]
        assert start("final").status_code == 409
        assert c.post(other + "/cancel").status_code == 200
    assert c.get(url).json()["exam_available"]
    path = answer("final")
    for kind in ["auto_test", "intermediate", "final"]:
        assert start(kind).status_code == 409
    assert c.post(path + "/cancel").status_code == 200
    path, _ = opened(start("final"))
    assert not c.post(path + "/submit").json()["passed"]
    assert c.get(url).json()["exam_available"]
    path = answer("final")
    result = c.post(path + "/submit").json()
    assert result["passed"] and result == c.post(path + "/submit").json()
    assert result["topics"][0]["title"] == "Матрицы"
    assert start("final").status_code == 409
    done = c.get(url).json()["completion"]
    assert done["final_exam_attempt_id"] == result["id"]
    date = datetime.fromisoformat(done["completed_at"])
    assert (
        datetime.fromisoformat(c.get("enrollments").json()["data"][0]["completed_at"])
        == date
    )
    events = c.get("notifications").json()["data"]
    assert sum(n["notification_type"] == "course_completed" for n in events) == 1
    other, _ = opened(start())
    assert c.post(other + "/submit").status_code == 200
    review = c.get(url).json()
    assert review["items"][0]["mastery_status"] == "requires_review"
    assert review["completion"] == done and not review["exam_available"]
    c.post(answer("intermediate") + "/submit")
    assert start("final").status_code == 409
    authorize(teacher)
    assert c.get(url + f"?student_id={student.id}").json()["completion"] == done
    assert (
        datetime.fromisoformat(
            c.get(f"courses/{cid}/students/{student.id}").json()["completed_at"]
        )
        == date
    )
    assert start("final").status_code == 403
