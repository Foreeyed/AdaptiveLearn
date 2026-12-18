from datetime import timedelta

from app.models import Course, Question, QuestionOption, Topic
from app.models import TestConfig as Config
from app.models import TestTopicConfig as Quota
from app.models.common import utc_now


def test_publication(browser, db, teacher, make_user, authorize):
    c, _ = browser
    course = Course(title="Алгебра", teacher_id=teacher.id)
    db.add(course)
    db.flush()
    path = f"courses/{course.id}"

    def change(status):
        return c.patch(path + "/status", json={"status": status})

    result = change("active")
    assert result.status_code == 409 and len(result.json()["error"]["details"]) == 4
    topic = Topic(title="Матрицы", course_id=course.id, position=1, is_required=True)
    db.add(topic)
    db.flush()
    for kind in ("diagnostic", "intermediate", "final"):
        config = Config(course_id=course.id, test_type=kind, is_active=True)
        db.add(config)
        db.flush()
        db.add(
            Quota(
                course_id=course.id,
                topic_id=topic.id,
                test_config_id=config.id,
                test_type=kind,
                single_choice_count=1,
                multiple_choice_count=0,
            )
        )
    question = Question(
        topic_id=topic.id, question_text="Вопрос", question_type="single_choice"
    )
    db.add(question)
    db.flush()
    answers = [
        QuestionOption(
            question_id=question.id, position=p, option_text=str(p), is_correct=True
        )
        for p in (1, 2)
    ]
    db.add_all(answers)
    db.flush()
    assert change("active").status_code == 409
    answers[1].is_correct = False
    db.flush()
    assert change("active").json()["status"] == "active"
    assert c.post(path + "/topics", json={"title": "Новая"}).status_code == 409
    payload = {"max_uses": 2, "expires_at": (utc_now() + timedelta(days=1)).isoformat()}
    code = c.post(path + "/invitation-codes", json=payload).json()["code"]
    student = make_user("student")
    authorize(student)
    assert c.post("enrollments/join", json={"code": code}).status_code == 200
    assert c.get(path + "/topics").status_code == 200
    assert c.post(path + "/archive").status_code == 403
    authorize(teacher)
    assert change("suspended").status_code == 200
    authorize(student)
    assert c.get(path + "/topics").status_code == 404
    assert c.post("enrollments/join", json={"code": code}).status_code == 400
    authorize(teacher)
    answers[1].archived_at = utc_now()
    db.flush()
    assert change("active").status_code == 409
    answers[1].archived_at = None
    db.flush()
    assert change("active").status_code == 200
    assert c.post(path + "/archive").json()["archived_at"]
    assert change("active").status_code == 409
    assert c.patch(path, json={"title": "Замена"}).status_code == 409
    assert not c.get(path + "/invitation-codes").json()["data"][0]["is_active"]
    authorize(student)
    assert c.get("enrollments").json()["data"][0]["course_status"] == "archived"
    assert c.get(path).status_code == 404


def test_transfer(browser, db, teacher, authorize, make_user):
    c, _ = browser
    other = make_user("teacher")
    admin = make_user("admin")
    student = make_user("student")
    course = Course(title="Передача", teacher_id=teacher.id, status="active")
    db.add(course)
    db.flush()
    path = f"courses/{course.id}"
    action = f"admin/{path}/transfer"
    data = {"teacher_id": str(other.id)}
    assert c.post(action, json=data).status_code == 403
    code = c.post(
        path + "/invitation-codes",
        json={
            "max_uses": 2,
            "expires_at": (utc_now() + timedelta(hours=1)).isoformat(),
        },
    ).json()["code"]
    authorize(student)
    assert c.post("enrollments/join", json={"code": code}).status_code == 200
    authorize(admin)
    assert c.get("admin/courses").status_code == 200
    assert str(other.id) in c.get("admin/teachers?page_size=100").text
    assert c.post(f"admin/users/{teacher.id}/block").status_code == 409
    for user in (student, teacher):
        assert (
            c.patch(f"admin/users/{user.id}/role", json={"role": "admin"}).status_code
            == 409
        )
    assert c.post(action, json={"teacher_id": str(student.id)}).status_code == 404
    assert c.post(action, json=data).json()["teacher_id"] == str(other.id)
    authorize(teacher)
    assert c.get(path).status_code == 404
    authorize(other)
    assert not c.get(path + "/invitation-codes").json()["data"][0]["is_active"]
    assert c.get(path + "/students").json()["data"][0]["student_id"] == str(student.id)
    authorize(admin)
    assert c.post(f"admin/users/{teacher.id}/block").status_code == 200
