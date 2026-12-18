from uuid import UUID

from sqlalchemy import select
from test_learning import plan, seed, take

from app.models import Enrollment, Notification


def test_reports(db, teacher, browser, authorize, make_user):
    c = browser[0]
    student = make_user("student")
    course, (a, _, _) = seed(db, teacher, student)
    peer = make_user("student")
    db.add(Enrollment(course_id=course.id, student_id=peer.id))
    db.flush()
    overview = "analytics/student/overview"
    root = f"analytics/courses/{course.id}"
    profile = f"analytics/students/{student.id}"
    query = f"?course_id={course.id}"
    history = profile + "/history" + query
    assert c.get(overview).status_code == 403
    assert c.get(root).json()["average_score"] is None
    authorize(student)
    assert c.get(root).status_code == 403
    assert c.get(overview).json()["data"][0]["average_score"] is None
    take(c, course)
    take(c, course, a, correct=2)
    latest = plan(c, course)
    for result in [c.get(overview).json()["data"][0], c.get(profile + query).json()]:
        assert result["average_score"] == latest["average_score"] == 100
        assert result["progress_percent"] == latest["progress_percent"] == 50
    assert c.get(profile + query).json()["topics"][-1]["score"] is None
    page = c.get(history + "&page_size=1")
    assert page.headers["cache-control"] == "no-store"
    assert page.json()["pagination"]["total"] == 2
    assert page.json()["data"][0]["test_type"] == "intermediate"
    assert "snapshot" not in page.text
    authorize(peer)
    assert c.get(history).status_code == 404
    authorize(teacher)
    assert c.get(root).json() == {
        "students": 2,
        "assessed": 1,
        "progress_percent": 25,
        "average_score": 100,
    }
    assert c.get(root + "/students?page_size=1").json()["pagination"]["total"] == 2
    topics = c.get(root + "/topics").json()["data"]
    assert [t["mastered"] for t in topics] == [1, 1, 0]
    assert c.get(history).json()["data"][1]["test_type"] == "diagnostic"
    authorize(make_user("teacher"))
    for url in (root, root + "/topics", root + "/students", profile + query, history):
        assert c.get(url).status_code == 404
    authorize(make_user("admin"))
    assert c.get(history).status_code == 403


def test_inbox(db, teacher, browser, authorize, make_user):
    c = browser[0]
    student = make_user("student")
    course, (a, _, _) = seed(db, teacher, student)
    authorize(student)
    take(c, course)
    take(c, course, a)
    assert c.get("notifications/unread-count").json()["count"] == 1
    take(c, course, a)
    take(c, course, a)
    inbox = "notifications"
    count = inbox + "/unread-count"
    page = c.get(inbox + "?page_size=1")
    assert page.headers["cache-control"] == "no-store"
    assert len(page.json()["data"]) == 1
    total = page.json()["pagination"]["total"]
    assert c.get(count).json()["count"] == total >= 2
    nid = page.json()["data"][0]["id"]
    url = inbox + "/" + nid
    authorize(teacher)
    assert c.patch(url + "/read").status_code == 404
    assert c.delete(url).status_code == 404
    c.post(inbox + "/read-all")
    authorize(student)
    assert c.get(count).json()["count"] == total
    assert c.delete(url).status_code == 200
    assert c.get(count).json()["count"] == total - 1
    assert c.patch(url + "/read").status_code == 404
    assert db.scalar(select(Notification.deleted_at).filter_by(id=UUID(nid)))
    page = c.get(inbox).json()
    assert page["pagination"]["total"] == total - 1
    for _ in range(2):
        assert c.patch(inbox + "/" + page["data"][0]["id"] + "/read").status_code == 200
    assert c.post(inbox + "/read-all").json()["updated"] == total - 2
    assert c.get(count).json()["count"] == 0
    assert all(n["is_read"] for n in c.get(inbox).json()["data"])


def test_access_change(db, teacher, browser, authorize, make_user):
    c = browser[0]
    student = make_user("student")
    course, _ = seed(db, teacher, student)
    authorize(student)
    take(c, course)
    authorize(teacher)
    assert c.post(f"courses/{course.id}/archive").status_code == 200
    assert c.post(f"courses/{course.id}/archive").status_code == 409
    authorize(student)
    assert c.get("analytics/student/overview").json()["data"] == []
    path = f"analytics/students/{student.id}/history?course_id={course.id}"
    assert c.get(path).status_code == 404
    events = c.get("notifications").json()["data"]
    assert sum(n["notification_type"] == "access_changed" for n in events) == 1
