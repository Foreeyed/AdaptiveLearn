# Архитектура

## Стиль
Модульный монолит: один Backend, один Frontend, одна PostgreSQL, REST API, единая авторизация. Не вводить микросервисы, Redis, Celery или Kubernetes в MVP без согласования.

## Стек
Backend: Python 3.12+, FastAPI, SQLAlchemy 2.x, Alembic, PostgreSQL 16+, Pydantic, JWT HS256, Argon2id, Pytest, HTTPX, OpenAPI.
Frontend: React, TypeScript, Vite, Tailwind, shadcn/ui, React Router, TanStack Query, React Hook Form, Zod, Axios, Recharts (только полезная аналитика), Vitest, React Testing Library, Playwright.
Infrastructure: Docker, Docker Compose, Nginx, cron или backup-контейнер.

## Backend layers
API routes → Services → Repositories → SQLAlchemy Models. Pydantic Schemas описывают вход/выход. Core содержит config, security, database, exceptions, permissions. CLI содержит create-admin и seed-demo. Бизнес-логика не должна находиться в route handlers.

Рекомендуемые модули: auth, users, courses, enrollments, curriculum, materials, questions, tests, tasks, learning, analytics, notifications, admin, audit, storage, email, backup.

## Frontend
`app/` (router/providers/layouts), `pages/` (auth/student/teacher/admin/common), `features/` (authentication/courses/curriculum/materials/questions/tests/tasks/learning-plans/analytics/notifications/profile), `entities/` (user/course/topic/question/learning-plan), `shared/` (api/ui/hooks/lib/types/utils).

## Состояние и API
REST JSON под `/api/v1`. Axios — единый HTTP-клиент; TanStack Query — серверное состояние; React state — локальное UI-состояние; React Hook Form + Zod — формы. Frontend не рассчитывает оценки, mastery или readiness. Только при 401 защищённого Bearer-запроса до выполнения действия — общий refresh и один повтор после успеха. Для публичных запросов и самого refresh это правило не применяется. Гонка вкладок описана в [контракте](AUTH_API.md).

Access Token хранить только в памяти. Refresh Token — HttpOnly Cookie. Не использовать localStorage/sessionStorage. Cookie Secure в production, корректные SameSite, credentials и CSRF-защита.

## Docker
Сервисы: nginx, frontend, backend, postgres, backup. Для разработки допустим override с Vite dev server и autoreload. Production Frontend отдаётся как статические файлы через Nginx. Один origin предпочтителен: `/` — frontend, `/api/v1` — backend. PostgreSQL не публиковать в интернет.

Volumes: `postgres_data`, `media_data`, `backup_data`. `docker compose down` не должен удалять volumes.

## Конфигурация
Секреты в `.env`, `.env` не коммитить; хранить `.env.example` без секретов. Не логировать секреты. Production: `APP_DEBUG=false`.

## Миграции и данные
Alembic — единственный механизм изменения схемы. Не использовать `create_all()` как production-миграции. Команды: `python -m app.cli create-admin`, `python -m app.cli seed-demo`. Seed идемпотентный, demo-записи маркируются. Очистка затрагивает только demo-записи.

## Email и файлы
EmailService через SMTP для подтверждения и восстановления пароля. StorageService: локальный volume в MVP, путь и метаданные в БД; аватары JPEG/PNG/WebP до ~5 MB, проверять MIME, фактический тип, размер и безопасное имя. Позднее MinIO/S3 без изменения бизнес-логики.

## Backup
Ежедневный `pg_dump`, хранить 7 последних копий, ручной запуск, backup аватаров, checksum, журнал. Перед restore создать копию текущего состояния, проверить выбранную копию, включить maintenance mode. Backup-файлы вне контейнера PostgreSQL.

## Логи
Структурированные логи. Не писать пароли, JWT, refresh tokens, коды и секреты. Не показывать пользователю traceback/SQL.
