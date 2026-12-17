# Implementation plan

Разрабатывать вертикальными этапами. Каждый этап оставляет проект запускаемым. Следующий крупный этап не начинать, пока текущий не проходит проверки.

1. Bootstrap: monorepo, Docker Compose, FastAPI, React/Vite, PostgreSQL, Nginx, env, health checks.
2. DB/Auth: SQLAlchemy, Alembic, users/security, Argon2id, Access/Refresh, email verification, reset, create-admin, permissions.
3. Courses/Curriculum: courses, enrollments, invitation codes, topics, prerequisites, lifecycle.
4. Content/Tasks: content blocks, links, progress, practical tasks, submissions/reviews/versioning.
5. Questions/Testing: question bank, CSV, configs, attempts, snapshots, answers, timer, scoring, resume.
6. Learning engine: plans/items, mastery, availability, assignments, adaptation, logs, recommendations.
7. Analytics/Notifications: student/teacher analytics, notifications and polling.
8. Completion: readiness, final exam unlock, completion, review mode.
9. Frontend integration: role dashboards, CRUD, trajectory, topic study, test UI, task review, analytics, responsive polish. Frontend разрабатывать постепенно вместе с Backend, не откладывать целиком.
10. Hardening/demo: full tests, E2E, basic load, fixes, backup/restore, seed demo, README, defense scenario.

## Demo data
Одна дисциплина, 5–7 тем с зависимостями, теория, вопросы обоих типов, практические задания, teacher, admin и несколько студентов с разными уровнями знаний. Seed идемпотентный, demo records маркируются.

## Definition of Done каждого этапа
- архитектура соблюдена;
- миграции добавлены при изменении БД;
- API contracts обновлены;
- unit/integration tests добавлены;
- permissions проверены;
- UI имеет loading/empty/error states;
- нет критических ошибок;
- документация обновлена;
- проект запускается.
