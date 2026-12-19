"""One transactional curriculum for a dedicated, local demo database."""

import os

from sqlalchemy import select, text

from app.core.config import settings
from app.core.database import get_session_factory
from app.core.security import hash_password
from app.models import (
    Course,
    Enrollment,
    Material,
    Prerequisite,
    Question,
    QuestionOption,
    Task,
    TestConfig,
    TestTopicConfig,
    Topic,
    User,
)
from app.models.common import utc_now
from app.services import attempts, publication

LESSONS = [
    (
        "Чётность",
        "Чётные числа делятся на два без остатка.",
        "Какое число чётное?",
        ("8", "7", "5"),
        "Выберите чётные числа.",
        ("2", "6", "9"),
    ),
    (
        "Сложение",
        "Сумма двух одинаковых чисел равна удвоенному числу.",
        "Сколько будет 4 + 4?",
        ("8", "7", "6"),
        "Какие суммы равны десяти?",
        ("3 + 7", "6 + 4", "5 + 6"),
    ),
    (
        "Вычитание",
        "Разность можно проверить сложением.",
        "Сколько будет 9 − 3?",
        ("6", "7", "5"),
        "Какие разности равны пяти?",
        ("7 − 2", "9 − 4", "8 − 2"),
    ),
    (
        "Умножение",
        "Произведение 3 × 4 равно сумме трёх четвёрок.",
        "Сколько будет 3 × 5?",
        ("15", "12", "10"),
        "Выберите произведения, равные 12.",
        ("3 × 4", "2 × 6", "5 × 2"),
    ),
    (
        "Деление",
        "Умножение частного на делитель даёт делимое.",
        "Чему равно 18 ÷ 3?",
        ("6", "9", "3"),
        "Выберите частные, равные четырём.",
        ("8 ÷ 2", "12 ÷ 3", "20 ÷ 4"),
    ),
]
TITLE = "Арифметика · от чисел к действиям"


def person(role, name, password, first):
    return User(
        email=name + "@example.com",
        role=role,
        first_name=first,
        last_name="Демо",
        password_hash=hash_password(password),
        email_verified_at=utc_now(),
        is_demo=True,
    )


def populate(db, teacher):
    course = Course(title=TITLE, teacher_id=teacher.id, is_demo=True)
    db.add(course)
    db.flush()
    configs = [
        TestConfig(
            course_id=course.id, test_type=k, is_active=True, time_limit_minutes=15
        )
        for k in ("diagnostic", "intermediate", "final")
    ]
    db.add_all(configs)
    topics = []
    for index, (title, lesson, one, options, many, choices) in enumerate(LESSONS, 1):
        topic = Topic(
            course_id=course.id, title=title, position=index, is_required=index != 1
        )
        db.add(topic)
        db.flush()
        topics.append(topic)
        context = {"course_id": course.id, "topic_id": topic.id}
        if index > 1:
            db.add(Prerequisite(**context, prerequisite_topic_id=topics[index - 2].id))
        for pos, tier in enumerate(["basic", "core", "extended"], 1):
            db.add(
                Material(
                    **context,
                    tier=tier,
                    position=pos,
                    title=f"{title} · {['Основы', 'Пример', 'Закрепление'][pos - 1]}",
                    content=[
                        lesson,
                        lesson + "\n\n" + one + " Ответ — " + options[0] + ".",
                        many
                        + " Сравните "
                        + choices[0]
                        + " и "
                        + choices[1]
                        + ". Объясните свой выбор.",
                    ][pos - 1],
                )
            )
        for pos, tier in enumerate(["practice", "extended"], 1):
            db.add(
                Task(
                    **context,
                    tier=tier,
                    position=pos,
                    title=title
                    + " · "
                    + ("Объяснение" if pos == 1 else "Самопроверка"),
                    description=one + " Объясните решение."
                    if pos == 1
                    else "Составьте и проверьте два аналогичных примера.",
                    task_type="text_answer" if pos == 1 else "self_assessment",
                )
            )
        for kind, body, answers, n in [
            ("single_choice", one, options, 1),
            ("multiple_choice", many, choices, 2),
        ]:
            q = Question(
                topic_id=topic.id,
                question_text=body,
                question_type=kind,
                explanation=lesson,
            )
            db.add(q)
            db.flush()
            db.add_all(
                QuestionOption(
                    question_id=q.id, position=i, option_text=value, is_correct=i <= n
                )
                for i, value in enumerate(answers, 1)
            )
        for cfg in configs:
            db.add(
                TestTopicConfig(
                    **context,
                    test_config_id=cfg.id,
                    test_type=cfg.test_type,
                    single_choice_count=1,
                    multiple_choice_count=int(cfg.test_type == "intermediate"),
                )
            )
    db.flush()
    publication.transition(db, teacher, course.id, "active")
    return course


def seed():
    url = settings.sqlalchemy_url
    if (
        settings.app_env != "test"
        or (url.host, url.database) != ("postgres", "adaptive_demo")
        or settings.database_url
    ):
        raise ValueError("Нужна отдельная база adaptive_demo на стенде demo.")
    with get_session_factory().begin() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(792145)"))
        if db.scalar(select(User.id).where(~User.is_demo)) or db.scalar(
            select(Course.id).where(~Course.is_demo)
        ):
            raise ValueError("Обнаружены обычные данные.")
        if db.scalar(select(Course.id).filter_by(is_demo=True)):
            return
        password = os.environ.get("DEMO_PASSWORD", "")
        admin = person("admin", "admin", password, "Анна")
        teacher = person("teacher", "teacher", password, "Павел")
        students = [
            person("student", name, password, first)
            for name, first in [
                ("student", "Нина"),
                ("beginner", "Игорь"),
                ("advanced", "Алёна"),
                ("guest", "Лев"),
            ]
        ]
        db.add_all([admin, teacher, *students])
        db.flush()
        course = populate(db, teacher)
        for student, limit in zip(students[:3], [None, 1, 5], strict=True):
            db.add(Enrollment(course_id=course.id, student_id=student.id))
            db.flush()
            if limit is None:
                continue
            row = attempts.start(db, student, "diagnostic", course.id)
            for q in row["questions"][:limit]:
                attempts.operate(
                    db, student, row["id"], "answer", q["id"], [q["options"][0]["id"]]
                )
                db.flush()
            attempts.operate(db, student, row["id"], "submit")
