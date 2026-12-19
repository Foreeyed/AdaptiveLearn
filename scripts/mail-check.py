"""Loopback-only STARTTLS inbox and real HTTP onboarding, in a disposable DB."""

import json
import os
import socketserver
import ssl
import threading
import time
from datetime import timedelta
from email import policy
from email.parser import BytesParser
from http.cookiejar import CookieJar
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from urllib.request import HTTPCookieProcessor, Request, build_opener

import uvicorn

from app.core.config import settings
from app.core.database import get_session_factory
from app.models.common import utc_now
from app.services.admin import create_first_admin

if (
    settings.app_env != "test"
    or settings.sqlalchemy_url.database != "adaptive_mail"
    or settings.sqlalchemy_url.host != "postgres"
    or settings.smtp_host != "127.0.0.1"
):
    raise SystemExit("Require mail test DB and loopback")
password = os.environ["DEMO_PASSWORD"]
inbox = Queue()
tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)


class Sink(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(10)
        self.wfile.write(b"220 localhost\r\n")
        while line := self.rfile.readline():
            verb = line.split()[0].upper()
            if verb == b"EHLO":
                self.wfile.write(b"250-localhost\r\n250 STARTTLS\r\n")
            elif verb == b"STARTTLS":
                self.wfile.write(b"220 Ready\r\n")
                self.connection = tls.wrap_socket(self.connection, server_side=True)
                self.rfile = self.connection.makefile("rb")
                self.wfile = self.connection.makefile("wb", buffering=0)
            elif verb == b"QUIT":
                self.wfile.write(b"221 Bye\r\n")
                return
            elif verb == b"DATA":
                assert isinstance(self.connection, ssl.SSLSocket)
                self.wfile.write(b"354 Proceed\r\n")
                parts = []
                while (chunk := self.rfile.readline()) not in (b".\r\n", b""):
                    parts.append(chunk)
                inbox.put(
                    BytesParser(policy=policy.default).parsebytes(b"".join(parts))
                )
                self.wfile.write(b"250 OK\r\n")
            else:
                self.wfile.write(b"250 OK\r\n")


def token(address, path):
    msg = inbox.get(timeout=10)
    assert msg["To"] == address
    prefix = settings.public_origin + "/" + path + "#token="
    assert prefix in msg.get_content()
    return msg.get_content().split(prefix)[1].strip()


class Browser:
    def __init__(self):
        self.jar = CookieJar()
        self.http = build_opener(HTTPCookieProcessor(self.jar))
        self.headers = {
            "Origin": settings.public_origin,
            "Content-Type": "application/json",
        }
        self.send("auth/csrf", method="GET")

    def send(self, path, data=None, method="POST"):
        for cookie in self.jar:
            if cookie.name == "csrf_token":
                self.headers["X-CSRF-Token"] = cookie.value
        req = Request(
            "http://127.0.0.1:8000/api/v1/" + path,
            json.dumps(data).encode() if data else None,
            self.headers,
            method=method,
        )
        with self.http.open(req, timeout=10) as response:
            body = response.read()
            return json.loads(body) if body else None

    def login(self, email):
        result = self.send("auth/login", {"email": email, "password": password})
        self.headers["Authorization"] = "Bearer " + result["access_token"]


def exercise():
    names = {"first_name": "Тест", "last_name": "Почта"}
    create_first_admin(
        get_session_factory(),
        email="admin@example.com",
        password=password,
        email_confirmed=True,
        **names,
    )
    admin, teacher, student = Browser(), Browser(), Browser()
    admin.login("admin@example.com")
    admin.send(
        "admin/users", names | {"email": "teacher@example.com", "role": "teacher"}
    )
    teacher.send(
        "auth/set-password",
        {
            "token": token("teacher@example.com", "set-password"),
            "new_password": password,
        },
    )
    teacher.login("teacher@example.com")
    course = "courses/" + teacher.send("courses", {"title": "Вводная"})["id"]
    sections = []
    for title in ["Сложение", "Умножение"]:
        tid = teacher.send(course + "/topics", {"title": title})["id"]
        path = f"topics/{tid}/"
        if sections:
            teacher.send(
                path + "prerequisites", {"topic_ids": [sections[0]["topic_id"]]}, "PUT"
            )
        teacher.send(path + "materials", {"title": "Основы", "content": "Пример"})
        teacher.send(
            path + "tasks",
            {"title": "Разбор", "task_type": "text_answer", "description": "Объясните"},
        )
        teacher.send(
            path + "questions",
            {
                "question_text": "2 + 2" if not sections else "2 × 2",
                "question_type": "single_choice",
                "options": [
                    {"option_text": "4", "is_correct": True},
                    {"option_text": "5", "is_correct": False},
                ],
            },
        )
        sections.append(
            {"topic_id": tid, "single_choice_count": 1, "multiple_choice_count": 0}
        )
    for kind in ["diagnostic", "intermediate", "final"]:
        teacher.send(
            course + "/tests/configs/" + kind,
            {"is_active": True, "topics": sections},
            "PUT",
        )
    teacher.send(course + "/status", {"status": "active"}, "PATCH")
    code = teacher.send(
        course + "/invitation-codes",
        {"max_uses": 1, "expires_at": (utc_now() + timedelta(days=1)).isoformat()},
    )["code"]
    student.send(
        "auth/register", names | {"email": "student@example.com", "password": password}
    )
    student.send(
        "auth/verify-email", {"token": token("student@example.com", "verify-email")}
    )
    student.login("student@example.com")
    assert student.send("enrollments/join", {"code": code})["status"] == "active"
    print(
        "STARTTLS PASS: teacher invitation, password, course creation, publication, registration, verification, join"
    )


with (
    TemporaryDirectory() as folder,
    socketserver.TCPServer(("127.0.0.1", settings.smtp_port), Sink) as smtp,
):
    cert = Path(folder) / "cert.pem"
    key = Path(folder) / "key.pem"
    cert.write_text(os.environ.pop("TEST_CERT"))
    key.write_text(os.environ.pop("TEST_KEY"))
    tls.load_cert_chain(cert, key)
    os.environ["SSL_CERT_FILE"] = str(cert)
    threading.Thread(target=smtp.serve_forever, daemon=True).start()
    server = uvicorn.Server(
        uvicorn.Config(
            "app.main:app",
            host="127.0.0.1",
            port=8000,
            log_level="error",
            access_log=False,
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    try:
        exercise()
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        smtp.shutdown()
