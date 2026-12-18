"""Validate once, then import only the server-side preview under the course lock."""

import csv
import hashlib
import io
import json
import secrets
from collections import defaultdict
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import insert, select

from app.api.v1.assessment_types import NewQuestion
from app.models import CsvPreview, Question, QuestionOption, Topic
from app.models.common import utc_now
from app.repositories.courses import topics
from app.services import courses, question_bank

LIMIT = 5 * 1024 * 1024
HEADER = [
    "topic",
    "question_type",
    "question_text",
    "explanation",
    "difficulty",
    "options",
    "correct_options",
]
# A valid JSON array of 50 Markdown options can exceed the stdlib 128 KiB default.
csv.field_size_limit(LIMIT)


def digest(token):
    return hashlib.sha256(token.encode()).digest()


def topic_index(db, cid):
    index = defaultdict(list)
    for topic in db.scalars(topics(cid)):
        index[topic.title].append(str(topic.id))
    return index


def issue(line, field, message):
    return {"line": line, "field": field, "message": message}


def parse_row(line, values, index, errors):
    if len(values) != len(HEADER):
        errors.append(issue(line, "row", "Нужно семь столбцов."))
        return None
    data = dict(zip(HEADER, values, strict=True))
    name = data.pop("topic").strip()
    ids = index.get(name, [])
    if len(ids) != 1:
        errors.append(
            issue(
                line,
                "topic",
                "Неоднозначное название темы." if ids else "Активная тема не найдена.",
            )
        )
        return None
    for field in ["options", "correct_options"]:
        try:
            data[field] = json.loads(data[field])
        except (ValueError, RecursionError):
            data[field] = None
        if not isinstance(data[field], list):
            errors.append(issue(line, field, "Нужен JSON-массив."))
            return None
    options = data.pop("options")
    keys = data.pop("correct_options")
    if not 2 <= len(options) <= 50 or not all(isinstance(o, str) for o in options):
        errors.append(issue(line, "options", "Укажите от 2 до 50 текстовых вариантов."))
        return None
    if not all(type(k) is int and 1 <= k <= len(options) for k in keys) or len(
        set(keys)
    ) != len(keys):
        errors.append(
            issue(
                line,
                "correct_options",
                "Нужны уникальные номера вариантов, начиная с 1.",
            )
        )
        return None
    for field in ["explanation", "difficulty"]:
        data[field] = data[field] or None
    data["options"] = [
        {"option_text": o, "is_correct": i in keys} for i, o in enumerate(options, 1)
    ]
    try:
        row = NewQuestion.model_validate(data).model_dump()
        question_bank.check_options(row["question_type"], row["options"])
    except ValidationError as exc:
        for field in dict.fromkeys(
            str(err["loc"][0]) for err in exc.errors(include_input=False)
        ):
            errors.append(
                issue(line, field, "Проверьте значение, длину и формат поля.")
            )
        return None
    except HTTPException as exc:
        errors.append(issue(line, "correct_options", exc.detail))
        return None
    return {"line": line, "topic": name, "topic_id": ids[0], **row}


def checked_lines(body):
    """The stdlib strict dialect still accepts bare quotes in unquoted fields."""
    quoted = False
    for line in io.StringIO(body, newline=""):
        start = True
        for char in line:
            if char == '"':
                if not quoted and not start:
                    raise csv.Error("Unexpected quote")
                quoted = not quoted
                # A second quote here is the escaped quote of RFC 4180.
                start = not quoted
            elif not quoted:
                start = char == ","
        yield line


def parse(raw, index, seen):
    rows, errors, warnings = [], [], []
    try:
        body = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "Сохраните файл в UTF-8.") from None
    reader = csv.reader(checked_lines(body), strict=True)
    line = 1
    try:
        if next(reader, None) != HEADER:
            errors.append(issue(1, "header", "Ожидаются столбцы " + ",".join(HEADER)))
        else:
            for n in range(1001):
                line = reader.line_num + 1
                values = next(reader, None)
                if values is None:
                    break
                if n == 1000:
                    raise HTTPException(422, "Допускается до 1000 строк данных.")
                row = parse_row(line, values, index, errors)
                if row:
                    key = (row["topic_id"], row["question_text"].strip().casefold())
                    if key in seen:
                        warnings.append(
                            issue(
                                line,
                                "question_text",
                                "В этой теме уже есть вопрос с таким текстом.",
                            )
                        )
                    seen.add(key)
                    rows.append(row)
    except csv.Error:
        errors.append(issue(line, "row", "Неверные кавычки или структура CSV."))
    if not rows and not errors:
        errors.append(issue(2, "row", "Нет вопросов для импорта."))
    return {"v": 1, "rows": rows, "errors": errors, "warnings": warnings}


def preview(db, user, cid, file):
    courses.find(db, user, cid, write=True, structure=True)
    raw = file.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise HTTPException(422, "Файл больше 5 МБ.")
    index = topic_index(db, cid)
    bank = select(Question.topic_id, Question.question_text).where(
        Question.topic_id.in_(topics(cid).with_only_columns(Topic.id).order_by(None)),
        Question.archived_at.is_(None),
    )
    seen = {(str(tid), text.strip().casefold()) for tid, text in db.execute(bank)}
    data = parse(raw, index, seen)
    token = secrets.token_urlsafe(32)
    now = utc_now()
    record = CsvPreview(
        course_id=cid,
        author_id=user.id,
        token_hash=digest(token),
        preview=data,
        created_at=now,
        expires_at=now + timedelta(minutes=15),
    )
    db.add(record)
    return {"preview_token": token, "expires_at": record.expires_at, **data}


def confirm(db, user, cid, token):
    course = courses.find(db, user, cid, write=True, structure=True)
    record = db.scalar(
        select(CsvPreview)
        .filter_by(course_id=cid, author_id=user.id, token_hash=digest(token))
        .with_for_update()
    )
    if not record:
        raise HTTPException(404)
    now = utc_now()
    if record.consumed_at or now >= record.expires_at:
        raise HTTPException(
            409, "Предпросмотр уже использован или истёк. Загрузите файл заново."
        )
    data = record.preview
    if data["v"] != 1 or data["errors"] or not data["rows"]:
        raise HTTPException(409, "Исправьте ошибки и повторите предпросмотр.")
    index = topic_index(db, cid)
    questions, options = [], []
    for row in data["rows"]:
        if index.get(row["topic"]) != [row["topic_id"]]:
            raise HTTPException(409, "Состав тем изменился. Повторите предпросмотр.")
        qid = uuid4()
        questions.append(
            {
                "id": qid,
                "topic_id": UUID(row["topic_id"]),
                "question_type": row["question_type"],
                "question_text": row["question_text"],
                "explanation": row["explanation"],
                "difficulty": row["difficulty"],
            }
        )
        options.extend(
            {"question_id": qid, "position": i, **o}
            for i, o in enumerate(row["options"], 1)
        )
    db.execute(insert(Question), questions)
    db.execute(insert(QuestionOption), options)
    record.consumed_at = now
    courses.bump(course)
    result = {"imported_count": len(questions)}
    courses.audit(
        db,
        user,
        record,
        "question.import",
        new={**result, "course_id": cid, "question_ids": [q["id"] for q in questions]},
    )
    db.flush()
    return result


def safe(value):
    if value and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export(db, user, cid):
    courses.require(user, "teacher")
    courses.find(db, user, cid)
    names = {t.id: t.title for t in db.scalars(topics(cid))}
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(HEADER)
    query = (
        select(Question)
        .where(
            Question.topic_id.in_(names),
            Question.is_active,
            Question.archived_at.is_(None),
        )
        .order_by(Question.topic_id, Question.created_at, Question.id)
    )
    for batch in db.scalars(query).partitions(100):
        for row in question_bank.expand(db, batch):
            options = row["options"]
            writer.writerow(
                [
                    safe(names[row["topic_id"]]),
                    row["question_type"],
                    safe(row["question_text"]),
                    safe(row["explanation"]),
                    row["difficulty"],
                    json.dumps([o.option_text for o in options], ensure_ascii=False),
                    json.dumps([i for i, o in enumerate(options, 1) if o.is_correct]),
                ]
            )
    return buf.getvalue()
