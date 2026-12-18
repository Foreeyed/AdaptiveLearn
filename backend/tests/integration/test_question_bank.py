from uuid import UUID

from sqlalchemy import select

from app.models import Course, QuestionOption, Topic


def test_question_bank_ownership_lifecycle_and_option_history(
    db, teacher, browser, make_user, authorize
):
    course = Course(title="Алгебра", teacher_id=teacher.id)
    db.add(course)
    db.flush()
    topic = Topic(course_id=course.id, title="Матрицы", position=1, is_required=True)
    db.add(topic)
    db.flush()
    client = browser[0]
    authorize(teacher)
    collection = f"topics/{topic.id}/questions"
    options = [
        {"option_text": "Да", "is_correct": True},
        {"option_text": "Нет", "is_correct": False},
    ]
    payload = {"question_text": "Это матрица?", "question_type": "single_choice", "options": options}
    invalid = payload | {"question_type": "multiple_choice"}
    assert client.post(collection, json=invalid).status_code == 422
    assert client.post(collection, json=payload | {"question_text": "<script>x</script>"}).status_code == 422
    created = client.post(collection, json=payload)
    assert created.status_code == 201, created.text
    question = created.json()
    url = f"questions/{question['id']}"
    old_id = question["options"][0]["id"]
    assert client.get(collection).json()["data"][0]["id"] == question["id"]
    assert client.patch(url, json={"question_type": "multiple_choice"}).status_code == 422
    assert client.patch(url, json={"explanation": None}).status_code == 200
    changed = client.patch(url, json={"options": options[::-1]})
    assert changed.status_code == 200, changed.text
    assert changed.json()["options"][0]["option_text"] == "Нет"
    assert str(db.scalar(select(QuestionOption.id).where(QuestionOption.id == UUID(old_id), QuestionOption.archived_at.is_not(None)))) == old_id
    authorize(make_user("teacher"))
    assert client.get(url).status_code == 404
    authorize(make_user("student"))
    assert client.get(url).status_code == 403
    authorize(teacher)
    course.status = "active"
    db.flush()
    assert client.post(url + "/archive").status_code == 409
    course.status = "suspended"
    db.flush()
    assert client.post(url + "/archive").json()["archived_at"]
    assert not client.get(collection).json()["data"]
