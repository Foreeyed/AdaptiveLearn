"""Transactional projection. Callers hold the enrollment lock before loading a plan."""

from decimal import Decimal
from fractions import Fraction
from uuid import uuid4

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import load_only

from app.models import (
    Assignment,
    Attempt,
    Course,
    Enrollment,
    Material,
    Notification,
    Plan,
    PlanItem,
    PlanLog,
    Reading,
    Submission,
    Task,
    TopicResult,
)
from app.models.common import utc_now
from app.repositories import courses
from app.services.scoring import Score

MODELS = {"material": Material, "task": Task}
PRIORITY = {"low": "high", "medium": "medium", "high": "low"}


def level(correct, total, threshold):
    score = Score(correct, total)
    if score.meets(Decimal(str(threshold))):
        return "high"
    return "medium" if correct * 2 >= total else "low"


def needs(item):
    if item.knowledge_level in (None, "high"):
        return {}
    if item.failure_streak >= 3:
        return {"material": "extended", "task": "extended"}
    both = {"material": "basic", "task": "practice"}
    if item.failure_streak == 2:
        return both
    kind = "material" if item.knowledge_level == "low" else "task"
    return {kind: both[kind]}


def blockers(graph, items, tid):
    stack = list(graph.get(tid, ()))
    seen = set()
    while stack:
        key = stack.pop()
        if key not in seen:
            seen.add(key)
            stack.extend(graph.get(key, ()))
    return sorted(
        k for k in seen if k not in items or items[k].mastery_status != "mastered"
    )


def state(item):
    return {
        k: getattr(item, k)
        for k in (
            "mastery_status",
            "knowledge_level",
            "latest_score",
            "latest_result_id",
            "failure_streak",
            "mastered_at",
            "review_required_at",
            "last_assessed_at",
            "priority",
            "position",
        )
    }


def target(row):
    return row.content_block_id or row.practical_task_id


def assignment_data(row):
    return {
        "id": row.id,
        "target_id": target(row),
        "assignment_type": row.assignment_type,
        "source": row.source,
        "status": row.status,
        "reason": row.reason,
    }


def percentage(ratio):
    # Round just once, half up, even for averages of repeating fractions.
    return int(ratio * 10000 + Fraction(1, 2)) / 100


class Trajectory:
    def __init__(self, db, course, member, plan):
        self.db = db
        self.course = course
        self.member = member
        self.plan = plan
        self.topics = {t.id: t for t in db.scalars(courses.topics(course.id))}
        self.graph = courses.graph(db, course.id)
        self.items = {
            i.topic_id: i
            for i in db.scalars(
                select(PlanItem)
                .filter_by(learning_plan_id=plan.id, archived_at=None)
                .order_by(PlanItem.position)
            )
        }
        self.active = list(
            db.scalars(
                select(Assignment)
                .join(PlanItem, PlanItem.id == Assignment.plan_item_id)
                .where(
                    PlanItem.learning_plan_id == plan.id, Assignment.status == "active"
                )
                .order_by(Assignment.id)
                .with_for_update(of=Assignment)
            )
        )
        requests = (
            select(PlanLog.plan_item_id, PlanLog.reason, PlanLog.created_at)
            .filter_by(learning_plan_id=plan.id, change_type="review_request")
            .order_by(PlanLog.created_at)
        )
        self.requests = {
            key: (reason, when) for key, reason, when in db.execute(requests)
        }
        self.targets = {}
        for kind, model in MODELS.items():
            for row in db.scalars(
                select(model)
                .options(load_only(model.id, model.title, model.topic_id, model.tier))
                .filter_by(course_id=course.id, is_active=True, archived_at=None)
                .order_by(model.position, model.id)
            ):
                self.targets[kind, row.id] = row
        self.completed = {
            ("material", key)
            for key in db.scalars(
                select(Reading.content_block_id).filter_by(
                    enrollment_id=member.id, is_completed=True
                )
            )
        }
        self.completed.update(
            ("task", key)
            for key in db.scalars(
                select(Submission.task_id).filter_by(
                    enrollment_id=member.id, status="completed"
                )
            )
        )

    def log(self, item, kind, reason, new, old=None, actor=None):
        self.plan.updated_at = utc_now()
        self.db.add(
            PlanLog(
                learning_plan_id=self.plan.id,
                plan_item_id=item.id if item else None,
                change_type=kind,
                reason=reason,
                changed_by=actor,
                old_value=jsonable_encoder(old),
                new_value=jsonable_encoder(new),
            )
        )

    def notify(self, item, kind, message, teacher=False):
        self.db.add(
            Notification(
                user_id=self.course.teacher_id if teacher else self.member.student_id,
                notification_type=kind,
                title=f"{self.course.title} · {self.topics[item.topic_id].title}",
                message=message,
            )
        )

    def sync(self):
        for tid, item in list(self.items.items()):
            if tid not in self.topics:
                item.archived_at = utc_now()
                self.log(item, "archive", "Тема архивирована", {"topic_id": tid})
        for row in list(self.active):
            if (
                row.topic_id not in self.topics
                or (row.assignment_type, target(row)) not in self.targets
            ):
                self.close(row, "Контент архивирован")
        self.items = {k: v for k, v in self.items.items() if not v.archived_at}
        for tid in self.topics:
            if tid not in self.items:
                item = PlanItem(
                    learning_plan_id=self.plan.id,
                    enrollment_id=self.member.id,
                    course_id=self.course.id,
                    topic_id=tid,
                    priority="medium",
                    position=len(self.items) + 1,
                )
                self.db.add(item)
                self.items[tid] = item
        for pos, item in enumerate(self.items.values(), 1):
            item.position = pos
        self.db.flush()
        self.log(
            None,
            "sync",
            "Обновление программы",
            {"version": self.course.curriculum_version, "topics": list(self.items)},
        )
        self.plan.synced_version = self.course.curriculum_version
        for item in self.items.values():
            if item.latest_result_id:
                self.adapt(item, False)

    def begin(self, item, actor):
        if item.mastery_status == "not_assessed":
            item.mastery_status = "in_progress"
            self.log(
                item,
                "sync",
                "Начато изучение",
                {"mastery_status": "in_progress"},
                {"mastery_status": "not_assessed"},
                actor,
            )

    def close(self, row, reason, actor=None, completed=False):
        old = assignment_data(row)
        row.status = "completed" if completed else "cancelled"
        if completed:
            row.completed_at = utc_now()
        else:
            row.cancelled_at = utc_now()
        self.active.remove(row)
        self.log(
            self.items[row.topic_id],
            "assignment",
            reason,
            assignment_data(row),
            old,
            actor,
        )
        self.db.flush()

    def assign(self, item, kind, key, reason, actor=None):
        resource = self.targets.get((kind, key))
        if not resource or resource.topic_id != item.topic_id:
            raise HTTPException(404)
        for row in list(self.active):
            if row.assignment_type == kind and target(row) == key:
                if not actor:
                    return
                if row.source == "teacher":
                    raise HTTPException(409, "Уже назначено.")
                self.close(row, "Заменено ручным назначением", actor)
        done = (kind, key) in self.completed
        if done and not actor:
            return
        now = utc_now()
        row = Assignment(
            id=uuid4(),
            plan_item_id=item.id,
            topic_id=item.topic_id,
            assignment_type=kind,
            content_block_id=key if kind == "material" else None,
            practical_task_id=key if kind == "task" else None,
            source="teacher" if actor else "algorithm",
            assigned_by=actor,
            reason=reason,
            assigned_at=now,
            status="completed" if done else "active",
            completed_at=now if done else None,
        )
        self.db.add(row)
        if not done:
            self.active.append(row)
        self.begin(item, actor)
        self.log(item, "assignment", reason, assignment_data(row), actor=actor)
        self.notify(item, "assignment", resource.title + " · " + reason)

    def adapt(self, item, assessed=True):
        desired = {}
        missing = []
        for kind, tier in needs(item).items():
            pool = [
                r
                for (k, _), r in self.targets.items()
                if k == kind and r.topic_id == item.topic_id
            ]
            chosen = [r for r in pool if r.tier == tier]
            if not chosen:
                chosen = [r for r in pool if r.tier == "core"]
                missing.append(tier)
            for row in chosen:
                desired[kind, row.id] = (
                    f"Уровень {tier}"
                    if row.tier == tier
                    else f"Нет {tier}, выбран core"
                )
        for row in list(self.active):
            if (
                row.plan_item_id == item.id
                and row.source == "algorithm"
                and (row.assignment_type, target(row)) not in desired
            ):
                self.close(row, "Изменение рекомендаций")
        newly_assigned = (
            set(desired)
            - {(r.assignment_type, target(r)) for r in self.active}
            - self.completed
        )
        for (kind, key), reason in desired.items():
            self.assign(item, kind, key, reason)
        if missing and (assessed or newly_assigned):
            reason = "Не хватает контента: " + ", ".join(sorted(set(missing)))
            self.log(item, "assignment", reason, {"missing": missing})
            self.notify(item, "content_missing", reason, True)
        if assessed and item.failure_streak >= 3:
            self.notify(
                item,
                "repeated_failure",
                f"Неудачных проверок подряд: {item.failure_streak}. Студент {self.member.student_id}",
                True,
            )

    def assess(self, a, part):
        item = self.items.get(part.topic_id)
        if not item or item.latest_result_id == part.id:
            return
        before = state(item)
        item.latest_result_id = part.id
        item.latest_score = part.score_percent
        item.last_assessed_at = a.finished_at
        item.knowledge_level = level(
            part.correct_count,
            part.total_questions,
            a.config_snapshot["mastery_threshold"],
        )
        item.priority = PRIORITY[item.knowledge_level]
        if item.knowledge_level == "high":
            item.mastery_status = "mastered"
            item.mastered_at = item.mastered_at or a.finished_at
            item.review_required_at = None
            item.failure_streak = 0
        else:
            if a.test_type == "intermediate":
                item.failure_streak += 1
            if item.mastered_at:
                item.mastery_status = "requires_review"
                item.review_required_at = item.review_required_at or a.finished_at
            else:
                item.mastery_status = "in_progress"
        self.log(
            item,
            "assessment",
            "Диагностика" if a.test_type == "diagnostic" else "Промежуточный тест",
            state(item),
            before,
        )
        self.adapt(item)

    def blocked(self, tid):
        return blockers(self.graph, self.items, tid)

    def view(self, item):
        topic = self.topics[item.topic_id]
        blocked = self.blocked(topic.id)
        reason, when = self.requests.get(item.id, (None, None))
        return state(item) | {
            "review_request": reason
            if when and (not item.last_assessed_at or when > item.last_assessed_at)
            else None,
            "id": item.id,
            "topic_id": topic.id,
            "title": topic.title,
            "is_required": topic.is_required,
            "availability_status": "locked" if blocked else "available",
            "blocked_by": blocked,
            "prerequisite_ids": sorted(self.graph.get(topic.id, ())),
            "assignments": [
                assignment_data(r)
                | {"title": self.targets[r.assignment_type, target(r)].title}
                for r in self.active
                if r.plan_item_id == item.id
            ],
        }

    def summary(self):
        rows = [
            self.view(i) for i in sorted(self.items.values(), key=lambda i: i.position)
        ]
        required = [r for r in rows if r["is_required"]]
        mastered = sum(r["mastery_status"] == "mastered" for r in required)
        results = self.db.scalars(
            select(TopicResult).where(
                TopicResult.id.in_(
                    [r["latest_result_id"] for r in rows if r["latest_result_id"]]
                )
            )
        )
        ratios = [Fraction(p.correct_count, p.total_questions) for p in results]
        pending = [
            r
            for r in rows
            if not r["blocked_by"]
            and (
                r["mastery_status"] != "mastered"
                or r["assignments"]
                or r["review_request"]
            )
        ]
        pending.sort(key=lambda r: ("high", "medium", "low").index(r["priority"]))
        return {
            "id": self.plan.id,
            "diagnostic_required": False,
            "items": rows,
            "recommendations": [r["topic_id"] for r in pending],
            "progress_percent": percentage(Fraction(mastered, len(required)))
            if required
            else None,
            "average_score": percentage(sum(ratios) / len(ratios)) if ratios else None,
        }


def sync_plan(db, course, member, attempt=None):
    """Bootstrap once from stage 5 history. Later assessments arrive inside finish()."""
    plan = db.scalar(
        select(Plan)
        .filter_by(enrollment_id=member.id, status="active")
        .with_for_update()
    )
    graded = select(Attempt).where(
        Attempt.enrollment_id == member.id, Attempt.status.in_(("submitted", "expired"))
    )
    if not plan:
        diagnostic = db.scalar(graded.filter_by(test_type="diagnostic"))
        if not diagnostic:
            return None
        plan = Plan(
            enrollment_id=member.id,
            course_id=course.id,
            synced_version=course.curriculum_version,
        )
        db.add(plan)
        db.flush()
        trajectory = Trajectory(db, course, member, plan)
        trajectory.sync()
        history = (
            graded.filter_by(test_type="intermediate")
            .where(Attempt.started_at >= diagnostic.finished_at)
            .order_by(Attempt.finished_at, Attempt.id)
        )
        attempts = [diagnostic, *db.scalars(history)]
    else:
        trajectory = Trajectory(db, course, member, plan)
        if plan.synced_version != course.curriculum_version:
            trajectory.sync()
        attempts = [attempt] if attempt else []
    for a in attempts:
        for part in db.scalars(select(TopicResult).filter_by(attempt_id=a.id)):
            trajectory.assess(a, part)
        db.flush()
    db.flush()
    return trajectory


def after_attempt(db, a):
    course = db.get(Course, a.course_id)
    member = db.get(Enrollment, a.enrollment_id)
    if a.test_type in ("diagnostic", "intermediate"):
        sync_plan(db, course, member, a)
    elif a.task_id:
        complete(db, member, "task", a.task_id)


def complete(db, member, kind, key):
    db.flush()
    trajectory = sync_plan(db, db.get(Course, member.course_id), member)
    if trajectory and (kind, key) in trajectory.completed:
        for row in list(trajectory.active):
            if row.assignment_type == kind and target(row) == key:
                trajectory.close(row, "Выполнено", completed=True)
