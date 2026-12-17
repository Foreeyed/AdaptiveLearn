# AdaptiveLearn

Система адаптивного обучения: анализ знаний студента, выявление пробелов и
индивидуальная образовательная траектория. Проект разрабатывается этапами;
текущее состояние — **Bootstrap 1.2**.

В этапе 1.3 подготовлены [проект БД](adaptive_learning_claude_docs/DATABASE_DESIGN.md),
[словарь данных](adaptive_learning_claude_docs/erd/DICTIONARY.md) и
[ER-диаграмма](adaptive_learning_claude_docs/erd/overview.svg).
Схема согласована. В ней 35 таблиц, 311 столбцов и 57 внешних ключей. Модели и миграции пока отсутствуют.

## Стек

| Слой | Технологии |
| --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic Settings |
| Frontend | React, TypeScript, Vite, Axios |
| Database | PostgreSQL 16 |
| Infrastructure | Docker Compose, Nginx |

Архитектура — модульный монолит. Один origin: `/` отдаёт frontend,
`/api/v1` проксируется в backend через Nginx.

## Структура

```text
.
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/health.py   # GET /api/v1/health, /api/v1/ready
│   │   ├── api/v1/router.py
│   │   ├── core/config.py               # настройки из env
│   │   ├── core/csrf.py                 # основа CSRF-защиты
│   │   ├── core/database.py             # SQLAlchemy engine/session/Base
│   │   ├── core/exceptions.py           # единый формат ошибок
│   │   ├── core/logging.py              # JSON-логи с редакцией секретов
│   │   └── main.py                      # точка входа FastAPI
│   ├── tests/
│   ├── logging.json                     # конфигурация логов Uvicorn
│   ├── Dockerfile
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/
│   ├── src/
│   │   ├── app/                         # корневой компонент
│   │   ├── pages/home/                  # стартовая страница
│   │   ├── features/system-status/      # проверка доступности API
│   │   ├── entities/
│   │   └── shared/                      # api, types, ui
│   ├── Dockerfile
│   ├── nginx.conf
│   └── vite.config.ts
├── nginx/nginx.conf                     # маршрутизация единого origin
├── adaptive_learning_claude_docs/       # проектная документация
├── docker-compose.yml
├── .env.example
└── README.md
```

## Быстрый запуск (Docker Compose)

Требования: Docker Desktop / Docker Engine с Compose v2.

```bash
cp -n .env.example .env
# замените POSTGRES_PASSWORD в .env на локальное значение
docker compose up --build -d
```

Открыть:

- приложение: <http://localhost:8080>
- Swagger UI: <http://localhost:8080/api/v1/docs> (отключён при `APP_ENV=production`)
- health endpoint: <http://localhost:8080/api/v1/health>
- readiness endpoint: <http://localhost:8080/api/v1/ready>

Проверка:

```bash
curl http://localhost:8080/api/v1/health
# {"status":"ok","service":"Adaptive Learning API","version":"0.1.0","environment":"development"}

curl http://localhost:8080/api/v1/ready
# {"status":"ready","database":"ok"}

docker compose ps
```

При открытии главная страница проверяет и API (`/health`), и соединение
с PostgreSQL (`/ready`). Статус «Онлайн» требует обеих успешных проверок.
При ответе 503 от `/ready` отображается «Не готово». Для новой проверки
обновите страницу. Ссылка на Swagger UI видна в development и test после
получения статуса. В production документация отключена.

Readiness возвращает `503` с единым форматом ошибки, если PostgreSQL
недоступна. Логи backend и Uvicorn выводятся в JSON; пароли, токены и
`DATABASE_URL` редактируются.

Остановка (данные PostgreSQL сохраняются в volume):

```bash
docker compose down
```

Полное удаление вместе с данными (использовать осознанно):

```bash
docker compose down -v
```

## Локальная разработка

Для запуска всего стека достаточно Compose. Вариант ниже запускает оба
приложения на хосте. PostgreSQL из Compose доступен только внутри сети Docker.
Для локального Uvicorn используйте отдельную PostgreSQL 16+ с созданной
БД и пользователем. В корневом `.env` задайте POSTGRES_HOST, POSTGRES_PORT,
POSTGRES_DB, POSTGRES_USER и POSTGRES_PASSWORD этой БД. Uvicorn, запущенный
из backend, читает этот файл. Без доступной БД health работает, ready вернёт
503. Для запуска одних модульных тестов PostgreSQL не нужна.

Backend (Python 3.12+):

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000 --log-config logging.json
```

Frontend (Node.js 22.12+):

```bash
cd frontend
npm ci
npm run dev        # http://localhost:5173, /api проксируется на :8000
npm test           # проверка логики статуса через node:test
npm run build      # typecheck + production build
```

Backend-тесты:

```bash
cd backend
pytest
```

## Конфигурация

Все настройки передаются через переменные окружения; шаблон — `.env.example`.
Реальный `.env` не коммитится. Backend получает `POSTGRES_*` и сам безопасно
собирает SQLAlchemy URL (спецсимволы в пароле экранируются). PostgreSQL не
публикуется на хост.

Основные переменные:

| Переменная | Назначение |
| --- | --- |
| `APP_ENV` | `development` / `test` / `production` |
| `APP_DEBUG` | debug-режим FastAPI (`true` запрещён при `APP_ENV=production`) |
| `APP_PORT` | порт Nginx на хосте (по умолчанию 8080) |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | параметры БД |
| `DATABASE_CONNECT_TIMEOUT_SECONDS` | таймаут подключения для readiness-проверки |
| `CORS_ORIGINS` | JSON-массив разрешённых origin (wildcard запрещён) |
| `CORS_ALLOW_METHODS`, `CORS_ALLOW_HEADERS` | JSON-массивы методов и заголовков CORS (wildcard запрещён) |

Для подключения к БД допустимо 1–30 с, по умолчанию 3 с. HTTP-проверка
готовности ждёт до 35 с, внешний лимит Docker составляет 40 с. Compose
наследует команду и таймаут из backend/Dockerfile.

## Границы текущего этапа

Реализованы инфраструктура, health/readiness endpoints, базовая настройка
SQLAlchemy, структурированные JSON-логи, основа CSRF-защиты и стартовая
страница. Авторизация, бизнес-логика, таблицы БД, Alembic-миграции, backup и
остальные модули появятся на следующих этапах согласно проектной документации
в `adaptive_learning_claude_docs/`. Результаты проверок и открытые вопросы см. в [HANDOFF.md](HANDOFF.md).
