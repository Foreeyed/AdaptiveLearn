"""Owner-only question management, serialized with curriculum updates."""

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import select, update

from app.models import Question, QuestionOption
from app.models.common import utc_now
from app.repositories.courses import paginate
from app.services import curriculum
from app.services.content import columns
from app.services.courses import audit, bump, require


def expand(db, rows):
    if not rows:
        return []
    options = defaultdict(list)
    query = (
        select(QuestionOption)
        .where(
            QuestionOption.question_id.in_([row.id for row in rows]),
            QuestionOption.archived_at.is_(None),
        )
        .order_by(QuestionOption.position)
    )
    for option in db.scalars(query):
        options[option.question_id].append(option)
    return [columns(row) | {"options": options[row.id]} for row in rows]


def get(db, user, question_id, *, write=False):
    require(user, "teacher")
    topic_id = db.scalar(select(Question.topic_id).where(Question.id == question_id))
    if topic_id is None:
        raise HTTPException(404)
    course, _ = curriculum.get(db, user, topic_id, write)
    question = db.get(Question, question_id, populate_existing=True)
    if write and question.archived_at is not None:
        raise HTTPException(404)
    return course, question


def listing(db, user, topic_id, params):
    require(user, "teacher")
    curriculum.get(db, user, topic_id)
    query = (
        select(Question)
        .where(Question.topic_id == topic_id, Question.archived_at.is_(None))
        .order_by(Question.created_at.desc(), Question.id)
    )
    page = paginate(db, query, params)
    page["data"] = expand(db, page["data"])
    return page


def check_options(kind, options):
    correct = sum(option["is_correct"] for option in options)
    if len(options) < 2 or (kind == "single_choice" and correct != 1) or (
        kind == "multiple_choice" and correct < 2
    ):
        raise HTTPException(422, "Для выбранного типа неверно число правильных вариантов.")


def _add_options(db, question, options):
    db.add_all(
        QuestionOption(question_id=question.id, position=position, **option)
        for position, option in enumerate(options, 1)
    )
    db.flush()


def create(db, user, topic_id, data):
    course, _ = curriculum.get(db, user, topic_id, True)
    fields = data.model_dump()
    options = fields.pop("options")
    check_options(fields["question_type"], options)
    question = Question(topic_id=topic_id, **fields)
    db.add(question)
    db.flush()
    _add_options(db, question, options)
    bump(course)
    audit(db, user, question, "question.create", new=data.model_dump())
    return expand(db, [question])[0]


def detail(db, user, question_id):
    _, question = get(db, user, question_id)
    return expand(db, [question])[0]


def edit(db, user, question_id, data):
    course, question = get(db, user, question_id, write=True)
    fields = data.model_dump(exclude_unset=True)
    current = expand(db, [question])[0]["options"]
    old_options = [
        {"option_text": option.option_text, "is_correct": option.is_correct}
        for option in current
    ]
    new_options = fields.pop("options", old_options)
    check_options(fields.get("question_type", question.question_type), new_options)
    changes = {key: value for key, value in fields.items() if getattr(question, key) != value}
    old = {key: getattr(question, key) for key in changes}
    if new_options != old_options:
        db.execute(
            update(QuestionOption)
            .where(QuestionOption.question_id == question.id, QuestionOption.archived_at.is_(None))
            .values(archived_at=utc_now())
        )
        _add_options(db, question, new_options)
        old["options"] = old_options
    for key, value in changes.items():
        setattr(question, key, value)
    if old:
        question.updated_at = utc_now()
        bump(course)
        audit(db, user, question, "question.update", old, data.model_dump(exclude_unset=True))
        db.flush()
    return expand(db, [question])[0]


def archive(db, user, question_id):
    course, question = get(db, user, question_id, write=True)
    now = utc_now()
    question.archived_at = question.updated_at = now
    question.is_active = False
    bump(course)
    audit(db, user, question, "question.archive", new={"archived_at": now})
    db.flush()
    return expand(db, [question])[0]
