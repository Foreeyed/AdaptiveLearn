# AdaptiveLearn

Система адаптивного обучения: анализ знаний студента, выявление пробелов и
индивидуальная образовательная траектория. Проект разрабатывается этапами;
текущее состояние — **этап 3, дисциплины и программа обучения**.

В этапе 1.3 подготовлены [проект БД](adaptive_learning_claude_docs/DATABASE_DESIGN.md),
[словарь данных](adaptive_learning_claude_docs/erd/DICTIONARY.md) и
[ER-диаграмма](adaptive_learning_claude_docs/erd/overview.svg).
Схема согласована. В ней 35 таблиц, 311 столбцов и 57 внешних ключей. Реализованы 16 таблиц в четырёх ревизиях. Последняя ревизия — `0004_assessment`.

## Стек

| Слой | Технологии |
| --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic Settings, SQLAlchemy 2.x, Alembic |
| Frontend | React, TypeScript, Vite, Axios, React Router, TanStack Query |
| Database | PostgreSQL 16 |
| Infrastructure | Docker Compose, Nginx |

Архитектура — модульный монолит. Один origin: `/` отдаёт frontend,
`/api/v1` проксируется в backend через Nginx.

## Структура

```text
.
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/            # health, auth, users, admin, courses, enrollments
│   │   ├── api/v1/router.py
│   │   ├── core/config.py               # настройки из env
│   │   ├── core/csrf.py                 # подписанная CSRF cookie и Origin
│   │   ├── core/database.py             # SQLAlchemy engine/session/Base
│   │   ├── core/exceptions.py           # единый формат ошибок
│   │   ├── core/logging.py              # JSON-логи с редакцией секретов
│   │   ├── models/                      # users, auth, audit
│   │   └── main.py                      # точка входа FastAPI
│   ├── alembic.ini
│   ├── migrations/                      # env.py и версионные ревизии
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
├── scripts/test-db.sh                  # проверка в одноразовой PostgreSQL
├── docker-compose.test.yml              # отдельный Compose-проект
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

Страница [состояния системы](http://localhost:8080/status) проверяет и API (`/health`), и соединение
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
npm test           # тесты статуса, сессий и дисциплин через node:test
npm run build      # typecheck + production build
```

Backend-тесты:

```bash
cd backend
pytest
```

## Первый администратор

Команда изменяет БД, заданную настройками backend. Перед запуском проверьте целевое окружение и наличие ревизии `0001_access`. Команда не выполняет миграции. Для тестов используйте изолированный сценарий ниже.

В интерактивном терминале из каталога backend с установленными зависимостями выполните `python -m app.cli create-admin`. В уже запущенном целевом стеке эквивалентная команда из корня проекта — `docker compose exec backend python -m app.cli create-admin`.

1. Введите email, имя и фамилию. После независимой проверки адреса введите «да». Письмо не отправляется.
2. Дважды введите пароль длиной 15–128 символов. Ввод скрыт. Пробелы сохраняются. Распространённые пароли отклоняются. Передача параметров через аргументы команды не поддерживается.
3. При успехе появится сообщение о создании первого администратора. Аккаунт активен, почта подтверждена. Команда не выдаёт сессию. При занятом email или наличии любого администратора, включая заблокированного, команда завершается без перезаписи данных.

Коды выхода — 0 при успехе, 1 при отказе или ошибке выполнения, 2 при неверных аргументах. Для восстановления доступа существующего администратора эта команда не предназначена.

## Миграции и интеграционные тесты

При обычном запуске приложение не применяет миграции. Проверка `/ready`
выполняет `SELECT 1` и не проверяет версию схемы. Для тестирования из корня
репозитория нужны Docker Compose v2, POSIX shell и OpenSSL.

```bash
./scripts/test-db.sh
```

Скрипт использует отдельный Compose-файл, случайное имя проекта, временный
пароль и PostgreSQL 16 в tmpfs. Порт БД не публикуется. Скрипт не загружает
корневой `.env` и не подключает тома обычного стека. Он выполняет миграции
из рабочего образа backend, сверяет схему, откатывает её до base, проверяет
отсутствие прикладных таблиц, повторяет upgrade и проверяет сохранность
записи при повторном запуске. Затем запускает все backend-тесты в отдельном
образе. После выхода тестовые контейнеры и сеть убираются. Обычный локальный
`pytest` пропускает интеграционные проверки без явного тестового окружения.

Просмотр ревизий и SQL без соединения с БД из каталога backend:

```bash
python -m alembic heads
python -m alembic upgrade head --sql
```

Для подключения Alembic требуется отдельная переменная процесса
`ALEMBIC_DATABASE_URL` с адресом `postgresql+psycopg`. Скрипт сам задаёт
её для временного сервиса. Подстановки из `DATABASE_URL` и `POSTGRES_*`
нет. Не переносите команду отката в рабочую БД — downgrade первой ревизии
удаляет все семь таблиц с данными.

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

Этап 2 включает [21 операцию авторизации](adaptive_learning_claude_docs/AUTH_API.md).
На главной странице доступны вход, регистрация и восстановление доступа.
В профиле доступны смена пароля и завершение сессий. Администратор может
приглашать преподавателей и управлять доступом по UUID пользователя.
После входа открывается раздел дисциплин. Техническая страница доступна на `/status`.

Этап 3 добавляет [30 операций](adaptive_learning_claude_docs/COURSES_API.md).
Преподаватель создаёт черновики, задаёт пороги, составляет программу, редактирует
зависимости и управляет кодами и студентами. Студент подключается по коду.
Администратор передаёт неархивную дисциплину другому преподавателю.

**Активация.** Нужны обязательная тема, три типа активных тестов и достаточный
банк пригодных вопросов. Для пустого курса API возвращает 409 с перечнем проблем.
Ввод банка через редактор относится к этапу 5. Для воспроизводимой проверки
успешной активации используются только тестовые данные в одноразовой БД.

**Развёртывание.** Для всех функций этапа 3 нужна ревизия `0004_assessment`.
Для сохранения действительности кодов между запусками нужен стабильный
`AUTH_SECRET`. При замене ключа потребуется перевыпустить коды.
Запуск Compose и проверка готовности не применяют ревизию.
Проверить весь backend без изменения рабочей БД можно командой
`./scripts/test-db.sh`. Указания по работе с основной БД даются отдельно. См. [HANDOFF.md](HANDOFF.md).

## Ключ авторизации

Для production задайте отдельный случайный `AUTH_SECRET` (например, результат `openssl rand -hex 32`) через защищённое окружение всех процессов backend. Не публикуйте значение. Без него авторизация в production недоступна. В локальной разработке пустое значение создаёт временный ключ на один процесс. При его перезапуске старые подписи не проходят проверку.

## Почта и ссылки

Параметры backend задаются через окружение. `PUBLIC_ORIGIN` задаёт адрес UI без завершающего слеша, он должен входить в `CORS_ORIGINS`. В production используйте HTTPS. Для SMTP с STARTTLS задайте SMTP_HOST, SMTP_PORT (587), SMTP_FROM и при необходимости SMTP_USER и SMTP_PASSWORD. Без настроенного отправителя операции отправки возвращают 503. Письмо отправляется после фиксации транзакции в фоновой задаче FastAPI. При ошибке доставки повторите отправку вручную через минуту. Постоянной очереди нет. Ссылка открывает /verify-email или /set-password с одноразовым значением во фрагменте адреса.
