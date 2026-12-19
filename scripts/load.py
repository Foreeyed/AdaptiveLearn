"""Small closed-batch HTTP benchmark, executed only inside the disposable QA backend."""

import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from threading import Barrier

from sqlalchemy import select

from app.core.config import settings
from app.core.database import get_session_factory
from app.models import Course, Enrollment
from app.services.demo import TITLE, person

password = os.environ["DEMO_PASSWORD"]
count = int(os.environ.get("LOAD_USERS", "20"))
if not (
    1 <= count <= 200
    and settings.app_env == "test"
    and settings.sqlalchemy_url.database == "adaptive_demo"
    and settings.sqlalchemy_url.host == "postgres"
    and os.environ["QA_PROJECT"].startswith("adaptive-qa-")
):
    raise SystemExit("Require isolated QA")
with get_session_factory().begin() as db:
    course = db.scalars(select(Course).filter_by(title=TITLE, is_demo=True)).one()
    cid = str(course.id)
    for i in range(count):
        user = person("student", f"load{i}", password, "Тест")
        db.add(user)
        db.flush()
        db.add(Enrollment(student_id=user.id, course_id=course.id))
    db.flush()


class Client:
    def __init__(self, index):
        self.http = HTTPConnection("127.0.0.1", 8000, timeout=45)
        self.headers = {
            "Origin": settings.public_origin,
            "Content-Type": "application/json",
        }
        self.index = index

    def send(self, url, body=None, method=None):
        begin = time.perf_counter()
        self.http.request(
            method or ("POST" if body else "GET"),
            "/api/v1/" + url,
            json.dumps(body) if body else None,
            self.headers,
        )
        response = self.http.getresponse()
        data = response.read()
        elapsed = 1000 * (time.perf_counter() - begin)
        if response.status not in (200, 201, 204):
            raise RuntimeError(f"HTTP {response.status} for {url.split('/')[0]}")
        for key, value in response.getheaders():
            if key.lower() == "set-cookie":
                cookies = SimpleCookie(value)
                if "csrf_token" in cookies:
                    token = cookies["csrf_token"].value
                    self.headers.update(
                        {"X-CSRF-Token": token, "Cookie": "csrf_token=" + token}
                    )
        return elapsed, json.loads(data) if data else None

    def prepare(self):
        self.send("auth/csrf")
        ms, result = self.send(
            "auth/login",
            {"email": f"load{self.index}@example.com", "password": password},
        )
        self.headers["Authorization"] = "Bearer " + result["access_token"]
        self.student_id = result["user"]["id"]
        _, row = self.send("tests/start", {"course_id": cid, "test_type": "diagnostic"})
        q = row["questions"][0]
        self.path = f"tests/attempts/{row['id']}/answers/{q['id']}"
        self.payload = {"selected_option_ids": [q["options"][0]["id"]]}
        return ms


def report(label, times):
    data = sorted(times)
    print(
        f"{label} n={len(data)} p50={data[len(data) // 2]:.1f}ms p95={data[math.ceil(0.95 * len(data)) - 1]:.1f}ms max={data[-1]:.1f}ms"
    )


clients = [Client(i) for i in range(count)]
# Limit Argon2 memory to four simultaneous password checks.
with ThreadPoolExecutor(min(4, count)) as pool:
    report("login", list(pool.map(Client.prepare, clients)))


def batch(pool, label, request):
    gate = Barrier(count, timeout=20)

    def sample(client):
        # Earlier logins can outlive Uvicorn’s idle keep-alive timeout.
        client.http.close()
        gate.wait()
        return request(client)[0]

    report(label, list(pool.map(sample, clients)))


with ThreadPoolExecutor(count) as pool:
    batch(pool, "dashboard", lambda c: c.send("analytics/student/overview"))
    batch(pool, "course", lambda c: c.send("courses/" + cid))
    batch(pool, "answer", lambda c: c.send(c.path, c.payload, "PUT"))
    batch(
        pool,
        "analytics",
        lambda c: c.send(
            "analytics/students/" + str(c.student_id) + "?course_id=" + cid
        ),
    )
