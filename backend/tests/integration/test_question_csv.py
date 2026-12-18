import csv
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.csrf import signed_token
from app.main import app
from app.models import Course, CsvPreview, Question, Topic, User
from app.models.common import utc_now
from app.services import question_csv, sessions

ROW = ["Числа", "single_choice", "2 + 2", "Ответ,\nчетыре", "easy", '["4","5"]', "[1]"]


def encode(*rows):
    buf = io.StringIO(newline="")
    csv.writer(buf).writerows([question_csv.HEADER, *rows])
    return buf.getvalue().encode("utf-8-sig")


def upload(c, path, raw):
    return c.post(
        path + "/import/preview", files={"file": ("questions.csv", raw, "text/csv")}
    )


def confirm(c, path, data):
    return c.post(
        path + "/import/confirm", json={"preview_token": data["preview_token"]}
    )


def prepare(db, teacher):
    course = Course(title="Счёт", teacher_id=teacher.id)
    db.add(course)
    db.flush()
    topic = Topic(course_id=course.id, title=ROW[0], position=1, is_required=True)
    db.add(topic)
    db.flush()
    return f"/api/v1/courses/{course.id}/questions", topic


@pytest.fixture
def bank(browser, db, teacher):
    path, topic = prepare(db, teacher)
    return browser[0], path.removeprefix("/api/v1/"), topic


def test_round_trip(bank, db):
    c, path, topic = bank
    multi = [ROW[0], "multiple_choice", "  =5", "\t@x", "", ROW[5], "[1,2]"]
    data = upload(c, path, encode(ROW, multi, ROW)).json()
    assert not data["errors"] and data["warnings"][0]["line"] == 5
    record = db.scalar(select(CsvPreview).filter_by(course_id=topic.course_id))
    assert record.token_hash == question_csv.digest(data["preview_token"])
    assert record.expires_at - record.created_at == timedelta(minutes=15)
    assert confirm(c, path, data).json() == {"imported_count": 3}
    assert confirm(c, path, data).status_code == 409
    export = c.get(path + "/export")
    assert export.headers["content-type"] == "text/csv; charset=utf-8"
    header, *rows = csv.reader(io.StringIO(export.text, newline=""))
    assert header == question_csv.HEADER and len(rows) == 3
    assert rows[0][3] == ROW[3]
    assert rows[1][2:4] == ["'  =5", "'\t@x"]
    assert rows[1][6] == "[1, 2]"
    again = upload(c, path, export.content).json()
    assert not again["errors"] and again["warnings"]


def test_errors_and_limits(bank, db):
    c, path, topic = bank
    bad = [ROW[:-1] + [key] for key in ["[true]", "[0]", "[1,1]", "[2,1]", "{}"]]
    data = upload(
        c,
        path,
        encode(
            ROW,
            *bad,
            ["missing", *ROW[1:]],
            ROW[:2] + ["<b>x</b>", *ROW[3:]],
            ROW[:5] + ['["a",""]', "[2]"],
            ["x"],
        ),
    ).json()
    assert len(data["errors"]) == 9
    assert {e["field"] for e in data["errors"]} == {
        "correct_options",
        "topic",
        "question_text",
        "options",
        "row",
    }
    assert confirm(c, path, data).status_code == 409
    assert not db.scalar(select(Question).filter_by(topic_id=topic.id))
    assert upload(c, path, encode(*([ROW] * 1001))).status_code == 422
    assert upload(c, path, b"x" * (question_csv.LIMIT + 1)).status_code == 422
    assert upload(c, path, b"\xff").status_code == 422
    for raw in [
        b"bad",
        encode(),
        encode() + b'"bad',
        encode(ROW).replace(b"2 + 2", b'2"4'),
    ]:
        assert upload(c, path, raw).json()["errors"]
    db.add(
        Topic(
            course_id=topic.course_id, title=topic.title, is_required=False, position=2
        )
    )
    db.flush()
    assert upload(c, path, encode(ROW)).json()["errors"][0]["field"] == "topic"


def test_access_and_stale(bank, db, teacher, make_user, authorize, monkeypatch):
    c, path, topic = bank
    data = upload(c, path, encode(ROW)).json()
    other = prepare(db, teacher)[0].removeprefix("/api/v1/")
    assert confirm(c, other, data).status_code == 404
    for role, code in [("admin", 403), ("student", 403), ("teacher", 404)]:
        authorize(make_user(role))
        assert upload(c, path, encode(ROW)).status_code == code
        assert confirm(c, path, data).status_code == code
        assert c.get(path + "/export").status_code == code
    authorize(teacher)
    course = db.get(Course, topic.course_id)
    course.status = "active"
    db.flush()
    assert upload(c, path, encode(ROW)).status_code == 409
    assert confirm(c, path, data).status_code == 409
    assert c.get(path + "/export").status_code == 200
    course.status = "suspended"
    topic.title = "Другая"
    db.flush()
    assert confirm(c, path, data).status_code == 409
    topic.title = ROW[0]
    db.flush()
    monkeypatch.setattr(
        question_csv, "utc_now", lambda: utc_now() + timedelta(minutes=15)
    )
    assert confirm(c, path, data).status_code == 409


def test_confirm_race(db_engine):
    with Session(db_engine, expire_on_commit=False) as db, db.begin():
        teacher = User(
            email=f"{uuid4()}@example.com",
            role="teacher",
            first_name="A",
            last_name="B",
            password_hash="test",
            email_verified_at=utc_now(),
        )
        db.add(teacher)
        db.flush()
        path, topic = prepare(db, teacher)
        token, _, sid = sessions.issue(db, teacher, None)
    csrf = signed_token(sid)

    def client():
        return TestClient(
            app,
            headers={
                "Authorization": "Bearer " + token,
                "Origin": "http://localhost:8080",
                "X-CSRF-Token": csrf,
            },
            cookies={"csrf_token": csrf},
        )

    with client() as c:
        data = upload(c, path, encode(ROW, ROW)).json()
    barrier = Barrier(2, timeout=10)

    def race():
        with client() as c:
            barrier.wait()
            return confirm(c, path, data).status_code

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(race) for _ in range(2)]
        assert sorted(f.result() for f in futures) == [201, 409]
    with Session(db_engine) as db:
        assert len(db.scalars(select(Question).filter_by(topic_id=topic.id)).all()) == 2


def test_failed_write_rolls_back_whole_batch(bank, db):
    from sqlalchemy import event
    from sqlalchemy.exc import SQLAlchemyError

    c, path, topic = bank
    data = upload(c, path, encode(ROW, ROW)).json()
    conn = db.connection()

    def fail_options(_conn, _cursor, statement, *_):
        if statement.startswith("INSERT INTO question_options"):
            raise SQLAlchemyError("simulated failure")

    event.listen(conn, "before_cursor_execute", fail_options)
    try:
        assert confirm(c, path, data).status_code == 503
    finally:
        event.remove(conn, "before_cursor_execute", fail_options)
    assert not db.scalar(select(Question).filter_by(topic_id=topic.id))
    assert confirm(c, path, data).json() == {"imported_count": 2}


def test_limit_inclusive(bank):
    c, path, _ = bank
    payload = encode(*([ROW] * 1000))
    data = upload(c, path, payload).json()
    assert len(data["rows"]) == 1000 and not data["errors"]
    assert confirm(c, path, data).json() == {"imported_count": 1000}
    assert len(list(csv.reader(io.StringIO(c.get(path + "/export").text)))) == 1001


@pytest.mark.parametrize("text", [" =1", "\t+1", "-1", "\r@A1"])
def test_safe_formula(text):
    assert question_csv.safe(text) == "'" + text
