# Словарь данных · Bootstrap 1.3

Согласовано на этапе 1.3 · PostgreSQL 16+ · [Решения и инварианты](../DATABASE_DESIGN.md) · [Общая ER-диаграмма](overview.svg)

35 таблиц, 311 столбцов, 57 внешних ключей. Все FK имеют ON DELETE RESTRICT и ON UPDATE RESTRICT. Идентификаторы неизменяемы. Столбцы с пометкой NULL необязательны, остальные NOT NULL. Знак = указывает DEFAULT. Даты создания и изменения задаёт backend в UTC. Для одиночных UUID первичных ключей backend создаёт UUID v4. Ключи и индексы перечислены в порядке столбцов. Частичные ключи и общие правила указаны в [проекте схемы](../DATABASE_DESIGN.md).

В строке FK сначала указана дочерняя таблица через её поля. После стрелки — родитель и его ключ. В скобках после ссылки указано число родителей на одну дочернюю строку и число дочерних строк на одного родителя. Композитные ссылки используют MATCH SIMPLE. Для необязательной ссылки условие её включения задаёт первый столбец.

- [ER 1 · Доступ и профиль](domain-1.svg) — [users](#users), [refresh_sessions](#refresh_sessions), [email_verification_tokens](#email_verification_tokens), [password_reset_codes](#password_reset_codes), [user_avatars](#user_avatars), [operation_limits](#operation_limits)
- [ER 2 · Дисциплины и зачисления](domain-2.svg) — [courses](#courses), [course_enrollments](#course_enrollments), [course_invitation_codes](#course_invitation_codes)
- [ER 3 · Программа и материалы](domain-3.svg) — [topics](#topics), [topic_prerequisites](#topic_prerequisites), [content_blocks](#content_blocks), [content_block_links](#content_block_links), [content_block_progress](#content_block_progress)
- [ER 4 · Практика](domain-4.svg) — [practical_tasks](#practical_tasks), [task_test_configs](#task_test_configs), [task_submissions](#task_submissions), [task_submission_reviews](#task_submission_reviews)
- [ER 5 · Банк вопросов и конфигурации](domain-5.svg) — [questions](#questions), [question_options](#question_options), [csv_import_previews](#csv_import_previews), [test_configs](#test_configs), [test_topic_configs](#test_topic_configs)
- [ER 6 · Попытки и результаты](domain-6.svg) — [test_attempts](#test_attempts), [test_attempt_questions](#test_attempt_questions), [test_answers](#test_answers), [test_attempt_topic_results](#test_attempt_topic_results), [course_completions](#course_completions)
- [ER 7 · План и адаптация](domain-7.svg) — [learning_plans](#learning_plans), [learning_plan_items](#learning_plan_items), [plan_assignments](#plan_assignments), [plan_change_logs](#plan_change_logs)
- [ER 8 · Уведомления и эксплуатация](domain-8.svg) — [notifications](#notifications), [audit_logs](#audit_logs), [backup_logs](#backup_logs)

## Доступ и профиль

[Открыть связи раздела](domain-1.svg)

### users

Учётная запись и актуальные права.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `email` | `text` | — | — |
| `password_hash` | `text` | NULL | — |
| `first_name` | `text` | — | — |
| `last_name` | `text` | — | — |
| `role` | `varchar` | — | `student`, `teacher`, `admin` |
| `status` | `varchar` | = `active` | `active`, `blocked` |
| `email_verified_at` | `timestamptz` | NULL | — |
| `created_at` | `timestamptz` | — | — |
| `updated_at` | `timestamptz` | — | — |
| `is_demo` | `boolean` | = `false` | — |

- PK `(id)`
- UNIQUE `(email)`
- Индексы `(role, status)`
- email = lower(btrim(email)), непустой. NULL пароля только для приглашённого преподавателя до установки. Такой пользователь не может войти. Хеш Argon2id.

### refresh_sessions

Одно поколение refresh-сессии.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `user_id` | `uuid` | — | — |
| `token_hash` | `bytea` | — | — |
| `family_id` | `uuid` | — | — |
| `previous_id` | `uuid` | NULL | — |
| `expires_at` | `timestamptz` | — | — |
| `revoked_at` | `timestamptz` | NULL | — |
| `rotated_at` | `timestamptz` | NULL | — |
| `user_agent` | `text` | NULL | — |
| `ip` | `inet` | NULL | — |
| `created_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(user_id)` → [users](#users) `(id)` (родителей 1, дочерних строк 0..N)
- FK `(previous_id, user_id, family_id)` → [refresh_sessions](#refresh_sessions) `(id, user_id, family_id)` (родителей 0..1, дочерних строк 0..1)
- UNIQUE `(id, user_id, family_id)`, `(token_hash)`, `(previous_id)`
- Индексы `(user_id, revoked_at)`, `(family_id)`
- expires_at > created_at. Ротация означает отзыв, previous_id отличается от id. Один преемник у поколения, один неотозванный токен на family_id (частичная уникальность).

### email_verification_tokens

Подтверждение почты или первичная установка пароля.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `user_id` | `uuid` | — | — |
| `token_hash` | `bytea` | — | — |
| `purpose` | `varchar` | — | `verify_email`, `set_password` |
| `expires_at` | `timestamptz` | — | — |
| `used_at` | `timestamptz` | NULL | — |
| `created_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(user_id)` → [users](#users) `(id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(token_hash)`
- Индексы `(user_id, purpose, created_at)`
- expires_at > created_at. Тип действия проверяется при погашении. При перевыпуске закрыть старые токены того же назначения.

### password_reset_codes

Проверка кода и одноразовый переход к смене пароля.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `user_id` | `uuid` | — | — |
| `code_hash` | `bytea` | — | — |
| `attempts_count` | `integer` | = `0` | — |
| `expires_at` | `timestamptz` | — | — |
| `verified_at` | `timestamptz` | NULL | — |
| `reset_token_hash` | `bytea` | NULL | — |
| `reset_expires_at` | `timestamptz` | NULL | — |
| `used_at` | `timestamptz` | NULL | — |
| `created_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(user_id)` → [users](#users) `(id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(reset_token_hash)`
- Индексы `(user_id, created_at)`
- attempts_count от 0 до 5. expires_at > created_at. Тройка verified_at, reset_token_hash, reset_expires_at заполнена вместе либо вся NULL. При проверке created_at ≤ verified_at < expires_at и verified_at < reset_expires_at. Погашение возможно только после проверки.

### user_avatars

Текущий аватар.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `user_id` | `uuid` | — | — |
| `storage_path` | `text` | — | — |
| `mime_type` | `varchar` | — | `image/jpeg`, `image/png`, `image/webp` |
| `file_size` | `bigint` | — | — |
| `created_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(user_id)` → [users](#users) `(id)` (родителей 1, дочерних строк 0..1)
- UNIQUE `(user_id)`, `(storage_path)`
- file_size от 1 до 5 242 880 байт. В БД использовать MIME image/jpeg, image/png, image/webp. Сервис сверяет фактический тип и хранит относительный ключ объекта.

### operation_limits

Счётчик неудачных операций в фиксированном окне.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `operation` | `varchar` | — | `login`, `reset`, `join` |
| `subject_hash` | `bytea` | — | — |
| `window_start` | `timestamptz` | — | — |
| `failures` | `integer` | = `0` | — |
| `expires_at` | `timestamptz` | — | — |

- PK `(operation, subject_hash, window_start)`
- Индексы `(expires_at)`
- Длина subject_hash 32 байта. failures ≥ 0, expires_at > window_start. Субъект может не иметь аккаунта, поэтому FK на пользователя нет. Лимиты и сроки приведены в разделе 5 проекта схемы.

## Дисциплины и зачисления

[Открыть связи раздела](domain-2.svg)

### courses

Дисциплина и пороги будущих попыток.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `teacher_id` | `uuid` | — | — |
| `title` | `text` | — | — |
| `description` | `text` | NULL | — |
| `status` | `varchar` | = `draft` | `draft`, `active`, `suspended`, `archived` |
| `mastery_threshold` | `numeric(5,2)` | = `80` | — |
| `exam_threshold` | `numeric(5,2)` | = `70` | — |
| `curriculum_version` | `bigint` | = `1` | — |
| `created_at` | `timestamptz` | — | — |
| `updated_at` | `timestamptz` | — | — |
| `archived_at` | `timestamptz` | NULL | — |
| `is_demo` | `boolean` | = `false` | — |

- PK `(id)`
- FK `(teacher_id)` → [users](#users) `(id)` (родителей 1, дочерних строк 0..N)
- Индексы `(teacher_id, status)`
- mastery_threshold ≥ 50. curriculum_version ≥ 1. archived_at заполнено ровно в archived. Версию увеличивать при изменениях, требующих синхронизации плана.

### course_enrollments

Единственное подключение студента к дисциплине.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `student_id` | `uuid` | — | — |
| `status` | `varchar` | = `active` | `active`, `revoked` |
| `joined_at` | `timestamptz` | — | — |
| `revoked_by` | `uuid` | NULL | — |
| `revoked_at` | `timestamptz` | NULL | — |
| `rejoin_allowed_at` | `timestamptz` | NULL | — |

- PK `(id)`
- FK `(course_id)` → [courses](#courses) `(id)` (родителей 1, дочерних строк 0..N)
- FK `(student_id)` → [users](#users) `(id)` (родителей 1, дочерних строк 0..N)
- FK `(revoked_by)` → [users](#users) `(id)` (родителей 0..1, дочерних строк 0..N)
- UNIQUE `(course_id, student_id)`, `(id, course_id)`
- Индексы `(student_id, status)`, `(course_id, status)`
- Для revoked обязательны обе отметки отзыва, для active обе NULL. revoked_at ≥ joined_at. joined_at фиксирует первое подключение. Разрешение rejoin_allowed_at возможно только при revoked после отзыва преподавателем и не раньше revoked_at. При восстановлении и новом отзыве очищать разрешение. Причину, автора и изменения сохранять в аудите.

### course_invitation_codes

Коды подключения и их лимиты.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `code_hash` | `bytea` | — | — |
| `expires_at` | `timestamptz` | — | — |
| `max_uses` | `integer` | — | — |
| `uses_count` | `integer` | = `0` | — |
| `is_active` | `boolean` | = `true` | — |
| `created_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(course_id)` → [courses](#courses) `(id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(code_hash)`
- Индексы `(course_id, is_active)`
- max_uses > 0, 0 ≤ uses_count ≤ max_uses, expires_at > created_at. Только HMAC-SHA256. Регенерация закрывает старую строку и создаёт новую.

## Программа и материалы

[Открыть связи раздела](domain-3.svg)

### topics

Тема программы.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `title` | `text` | — | — |
| `description` | `text` | NULL | — |
| `position` | `integer` | — | — |
| `is_required` | `boolean` | — | — |
| `is_active` | `boolean` | = `true` | — |
| `created_at` | `timestamptz` | — | — |
| `updated_at` | `timestamptz` | — | — |
| `archived_at` | `timestamptz` | NULL | — |

- PK `(id)`
- FK `(course_id)` → [courses](#courses) `(id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(id, course_id)`
- Индексы `(course_id, position)`
- Уникальная позиция среди неархивных тем курса. Перед архивированием убрать входящие зависимости активных тем.

### topic_prerequisites

Ребро от темы к её предварительному условию.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `course_id` | `uuid` | — | — |
| `topic_id` | `uuid` | — | — |
| `prerequisite_topic_id` | `uuid` | — | — |

- PK `(topic_id, prerequisite_topic_id)`
- FK `(topic_id, course_id)` → [topics](#topics) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- FK `(prerequisite_topic_id, course_id)` → [topics](#topics) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- Индексы `(prerequisite_topic_id, course_id)`
- topic_id ≠ prerequisite_topic_id. Активный граф хранит только действующие рёбра. Изменения и удаление ребра фиксирует аудит. Циклы проверяет сервис.

### content_blocks

Учебный материал.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `topic_id` | `uuid` | — | — |
| `title` | `text` | — | — |
| `content` | `text` | — | — |
| `tier` | `varchar` | = `core` | `core`, `basic`, `practice`, `extended` |
| `position` | `integer` | — | — |
| `is_active` | `boolean` | = `true` | — |
| `created_at` | `timestamptz` | — | — |
| `updated_at` | `timestamptz` | — | — |
| `archived_at` | `timestamptz` | NULL | — |

- PK `(id)`
- FK `(topic_id, course_id)` → [topics](#topics) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(id, course_id)`, `(id, topic_id)`
- Индексы `(topic_id, tier, position)`
- Непустой Markdown без raw HTML. Фильтрация ссылок и лимит длины до записи.

### content_block_links

Внешняя ссылка материала.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `content_block_id` | `uuid` | — | — |
| `url` | `text` | — | — |
| `title` | `text` | — | — |
| `position` | `integer` | — | — |
| `archived_at` | `timestamptz` | NULL | — |

- PK `(id)`
- FK `(content_block_id)` → [content_blocks](#content_blocks) `(id)` (родителей 1, дочерних строк 0..N)
- Индексы `(content_block_id, position)`
- Разрешены только абсолютные HTTP(S) URL. Удаление через архивирование.

### content_block_progress

Отметка чтения материала.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `enrollment_id` | `uuid` | — | — |
| `content_block_id` | `uuid` | — | — |
| `is_completed` | `boolean` | = `false` | — |
| `completed_at` | `timestamptz` | NULL | — |

- PK `(id)`
- FK `(enrollment_id, course_id)` → [course_enrollments](#course_enrollments) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- FK `(content_block_id, course_id)` → [content_blocks](#content_blocks) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(enrollment_id, content_block_id)`
- Индексы `(content_block_id)`
- is_completed эквивалентно наличию completed_at. Не выставляет освоение темы.

## Практика

[Открыть связи раздела](domain-4.svg)

### practical_tasks

Практическое задание.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `topic_id` | `uuid` | — | — |
| `title` | `text` | — | — |
| `description` | `text` | — | — |
| `task_type` | `varchar` | — | `self_assessment`, `text_answer`, `auto_test` |
| `tier` | `varchar` | = `core` | `core`, `basic`, `practice`, `extended` |
| `position` | `integer` | — | — |
| `is_active` | `boolean` | = `true` | — |
| `created_at` | `timestamptz` | — | — |
| `updated_at` | `timestamptz` | — | — |
| `archived_at` | `timestamptz` | NULL | — |

- PK `(id)`
- FK `(topic_id, course_id)` → [topics](#topics) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(id, topic_id)`, `(id, course_id, task_type)`
- Индексы `(topic_id, tier, position)`
- Тип задания фиксируется после создания конфигурации или первой отправки.

### task_test_configs

Конфигурация автотеста одного задания.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `task_id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `task_type` | `varchar` | = `auto_test` | `auto_test` |
| `single_choice_count` | `integer` | — | — |
| `multiple_choice_count` | `integer` | — | — |
| `time_limit_minutes` | `integer` | NULL | — |
| `updated_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(task_id, course_id, task_type)` → [practical_tasks](#practical_tasks) `(id, course_id, task_type)` (родителей 1, дочерних строк 0..1)
- UNIQUE `(task_id)`, `(id, course_id, task_id)`
- task_type строго auto_test. Сумма количеств > 0. Для каждого опубликованного автотеста сервис требует конфигурацию.

### task_submissions

Неизменяемое содержимое одной версии ответа.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `task_id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `enrollment_id` | `uuid` | — | — |
| `task_type` | `varchar` | — | `self_assessment`, `text_answer`, `auto_test` |
| `submission_number` | `integer` | — | — |
| `text_answer` | `text` | NULL | — |
| `submission_data` | `jsonb` | NULL | — |
| `test_attempt_id` | `uuid` | NULL | — |
| `status` | `varchar` | — | `submitted`, `completed`, `revision_requested` |
| `submitted_at` | `timestamptz` | — | — |
| `completed_at` | `timestamptz` | NULL | — |
| `updated_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(task_id, course_id, task_type)` → [practical_tasks](#practical_tasks) `(id, course_id, task_type)` (родителей 1, дочерних строк 0..N)
- FK `(enrollment_id, course_id)` → [course_enrollments](#course_enrollments) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- FK `(test_attempt_id, enrollment_id, task_id)` → [test_attempts](#test_attempts) `(id, enrollment_id, task_id)` (родителей 0..1, дочерних строк 0..1)
- UNIQUE `(task_id, enrollment_id, submission_number)`, `(test_attempt_id)`
- Индексы `(enrollment_id, status)`
- submission_number ≥ 1. completed_at заполнено ровно для completed. Форма данных приведена в разделе 3 проекта схемы. Для auto_test требуется submitted или expired с непустым выбором хотя бы в одном вопросе. Новая версия получает новый номер и строку.

### task_submission_reviews

Проверка текстового ответа.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `submission_id` | `uuid` | — | — |
| `reviewer_id` | `uuid` | — | — |
| `score` | `numeric(5,2)` | NULL | — |
| `comment` | `text` | — | — |
| `review_status` | `varchar` | — | `accepted`, `revision_requested` |
| `created_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(submission_id)` → [task_submissions](#task_submissions) `(id)` (родителей 1, дочерних строк 0..N)
- FK `(reviewer_id)` → [users](#users) `(id)` (родителей 1, дочерних строк 0..N)
- Индексы `(submission_id, created_at)`, `(reviewer_id)`
- Комментарий непустой. При accepted оценка обязательна, при revision_requested отсутствует. История проверок дополняется, проверяющий владеет дисциплиной на момент решения.

## Банк вопросов и конфигурации

[Открыть связи раздела](domain-5.svg)

### questions

Вопрос банка.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `topic_id` | `uuid` | — | — |
| `question_text` | `text` | — | — |
| `question_type` | `varchar` | — | `single_choice`, `multiple_choice` |
| `difficulty` | `varchar` | NULL | `easy`, `medium`, `hard` |
| `explanation` | `text` | NULL | — |
| `is_active` | `boolean` | = `true` | — |
| `created_at` | `timestamptz` | — | — |
| `updated_at` | `timestamptz` | — | — |
| `archived_at` | `timestamptz` | NULL | — |

- PK `(id)`
- FK `(topic_id)` → [topics](#topics) `(id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(id, topic_id)`
- Индексы `(topic_id, question_type, is_active)`
- Непустой текст. Перед публикацией проверять число вариантов и правильных ответов. Изменение вопроса не меняет снимки.

### question_options

Вариант ответа.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `question_id` | `uuid` | — | — |
| `option_text` | `text` | — | — |
| `is_correct` | `boolean` | — | — |
| `position` | `integer` | — | — |
| `archived_at` | `timestamptz` | NULL | — |

- PK `(id)`
- FK `(question_id)` → [questions](#questions) `(id)` (родителей 1, дочерних строк 0..N)
- Индексы `(question_id, position)`
- Уникальная позиция среди неархивных вариантов одного вопроса. Вариант имеет стабильный UUID.

### csv_import_previews

Одноразовый предпросмотр импорта.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `author_id` | `uuid` | — | — |
| `token_hash` | `bytea` | — | — |
| `preview` | `jsonb` | — | — |
| `expires_at` | `timestamptz` | — | — |
| `consumed_at` | `timestamptz` | NULL | — |
| `created_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(course_id)` → [courses](#courses) `(id)` (родителей 1, дочерних строк 0..N)
- FK `(author_id)` → [users](#users) `(id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(token_hash)`
- Индексы `(course_id, author_id)`, `(expires_at)`
- expires_at > created_at. При наличии consumed_at он лежит в [created_at, expires_at). preview содержит версию формата, строки, ошибки и предупреждения. Подтверждать только валидный набор целиком.

### test_configs

Настройки теста дисциплины.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `test_type` | `varchar` | — | `diagnostic`, `intermediate`, `final` |
| `time_limit_minutes` | `integer` | NULL | — |
| `is_active` | `boolean` | = `false` | — |
| `updated_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(course_id)` → [courses](#courses) `(id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(course_id, test_type)`, `(id, course_id, test_type)`
- Настройки не содержат порога. Проверка готовности банка выполняется при активации и перед каждым стартом.

### test_topic_configs

Количество вопросов по теме.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `test_config_id` | `uuid` | — | — |
| `test_type` | `varchar` | — | `diagnostic`, `intermediate`, `final` |
| `topic_id` | `uuid` | — | — |
| `single_choice_count` | `integer` | — | — |
| `multiple_choice_count` | `integer` | — | — |

- PK `(id)`
- FK `(test_config_id, course_id, test_type)` → [test_configs](#test_configs) `(id, course_id, test_type)` (родителей 1, дочерних строк 0..N)
- FK `(topic_id, course_id)` → [topics](#topics) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(test_config_id, topic_id)`
- Индексы `(topic_id)`
- Сумма количеств > 0. Нулевое участие темы в диагностике обозначает отсутствие строки. Не запускать тест с нулём вопросов.

## Попытки и результаты

[Открыть связи раздела](domain-6.svg)

### test_attempts

Попытка в одном контексте.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `enrollment_id` | `uuid` | — | — |
| `test_type` | `varchar` | — | `diagnostic`, `intermediate`, `final`, `auto_test` |
| `test_config_id` | `uuid` | NULL | — |
| `task_test_config_id` | `uuid` | NULL | — |
| `task_id` | `uuid` | NULL | — |
| `topic_id` | `uuid` | NULL | — |
| `attempt_number` | `integer` | — | — |
| `status` | `varchar` | = `in_progress` | `in_progress`, `submitted`, `expired`, `cancelled` |
| `started_at` | `timestamptz` | — | — |
| `deadline_at` | `timestamptz` | NULL | — |
| `submitted_at` | `timestamptz` | NULL | — |
| `finished_at` | `timestamptz` | NULL | — |
| `cancel_reason` | `varchar` | NULL | `student_cancelled`, `course_suspended`, `course_archived`, `access_revoked`, `account_blocked`, `student_left` |
| `total_questions` | `integer` | — | — |
| `correct_count` | `integer` | NULL | — |
| `incorrect_count` | `integer` | NULL | — |
| `score_percent` | `numeric(5,2)` | NULL | — |
| `config_snapshot` | `jsonb` | — | — |

- PK `(id)`
- FK `(enrollment_id, course_id)` → [course_enrollments](#course_enrollments) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- FK `(test_config_id, course_id, test_type)` → [test_configs](#test_configs) `(id, course_id, test_type)` (родителей 0..1, дочерних строк 0..N)
- FK `(task_test_config_id, course_id, task_id)` → [task_test_configs](#task_test_configs) `(id, course_id, task_id)` (родителей 0..1, дочерних строк 0..N)
- FK `(topic_id, course_id)` → [topics](#topics) `(id, course_id)` (родителей 0..1, дочерних строк 0..N)
- UNIQUE `(id, enrollment_id, task_id)`, `(id, course_id)`, `(id, enrollment_id)`, `(id, course_id, enrollment_id)`
- Индексы `(enrollment_id, status, started_at)`
- attempt_number и total_questions положительны. deadline_at при наличии > started_at. Матрицы контекста, результата, времени и частичных ключей обязательны для этой таблицы.

### test_attempt_questions

Замороженный вопрос в порядке показа.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `attempt_id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `topic_id` | `uuid` | — | — |
| `question_id` | `uuid` | NULL | — |
| `question_snapshot` | `jsonb` | — | — |
| `position` | `integer` | — | — |

- PK `(id)`
- FK `(attempt_id, course_id)` → [test_attempts](#test_attempts) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- FK `(topic_id, course_id)` → [topics](#topics) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- FK `(question_id, topic_id)` → [questions](#questions) `(id, topic_id)` (родителей 0..1, дочерних строк 0..N)
- UNIQUE `(attempt_id, position)`, `(attempt_id, question_id)`
- Индексы `(question_id)`
- Источник nullable по исходной спецификации. Для штатного банка UUID обязателен при старте. В snapshot хранить версию, текст, тип, объяснение, порядок, UUID, тексты и правильность вариантов.

### test_answers

Последний сохранённый выбор по вопросу попытки.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `attempt_question_id` | `uuid` | — | — |
| `selected_option_ids` | `jsonb` | — | — |
| `is_correct` | `boolean` | NULL | — |
| `answered_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(attempt_question_id)` → [test_attempt_questions](#test_attempt_questions) `(id)` (родителей 1, дочерних строк 0..1)
- UNIQUE `(attempt_question_id)`
- JSON-массив уникальных UUID из снимка. is_correct отсутствует до оценки и при отмене. До завершения допускается замена выбора, пустой массив означает снятый выбор.

### test_attempt_topic_results

Результат по теме на момент оценки.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `attempt_id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `enrollment_id` | `uuid` | — | — |
| `topic_id` | `uuid` | — | — |
| `total_questions` | `integer` | — | — |
| `correct_count` | `integer` | — | — |
| `score_percent` | `numeric(5,2)` | — | — |

- PK `(id)`
- FK `(attempt_id, course_id, enrollment_id)` → [test_attempts](#test_attempts) `(id, course_id, enrollment_id)` (родителей 1, дочерних строк 0..N)
- FK `(topic_id, course_id)` → [topics](#topics) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(attempt_id, topic_id)`, `(id, enrollment_id, topic_id)`
- Индексы `(topic_id)`
- total_questions > 0, correct_count от 0 до total_questions. При отсутствии вопросов по теме нет строки. Итоговый экзамен сохраняет разбивку только для отчёта.

### course_completions

Первоначальный факт завершения.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `enrollment_id` | `uuid` | — | — |
| `final_exam_attempt_id` | `uuid` | — | — |
| `final_score` | `numeric(5,2)` | — | — |
| `completed_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(enrollment_id)` → [course_enrollments](#course_enrollments) `(id)` (родителей 1, дочерних строк 0..1)
- FK `(final_exam_attempt_id, enrollment_id)` → [test_attempts](#test_attempts) `(id, enrollment_id)` (родителей 1, дочерних строк 0..1)
- UNIQUE `(enrollment_id)`, `(final_exam_attempt_id)`
- Только вставка. В той же транзакции сервис проверяет успешный final по снимку условий допуска на старте и действительность доступа. Дата, попытка и балл навсегда относятся к первому завершению.

## План и адаптация

[Открыть связи раздела](domain-7.svg)

### learning_plans

План одного подключения.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `enrollment_id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `status` | `varchar` | = `active` | `active`, `archived` |
| `synced_version` | `bigint` | — | — |
| `created_at` | `timestamptz` | — | — |
| `updated_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(enrollment_id, course_id)` → [course_enrollments](#course_enrollments) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- UNIQUE `(id, enrollment_id, course_id)`
- Индексы `(enrollment_id, status)`
- synced_version ≥ 1. Частичная уникальность по enrollment_id для active. Завершение курса не закрывает доступ к повторению.

### learning_plan_items

Текущее состояние темы в плане.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `learning_plan_id` | `uuid` | — | — |
| `enrollment_id` | `uuid` | — | — |
| `course_id` | `uuid` | — | — |
| `topic_id` | `uuid` | — | — |
| `latest_result_id` | `uuid` | NULL | — |
| `mastery_status` | `varchar` | = `not_assessed` | `not_assessed`, `in_progress`, `mastered`, `requires_review` |
| `knowledge_level` | `varchar` | NULL | `low`, `medium`, `high` |
| `latest_score` | `numeric(5,2)` | NULL | — |
| `priority` | `varchar` | — | `low`, `medium`, `high` |
| `position` | `integer` | — | — |
| `failure_streak` | `integer` | = `0` | — |
| `mastered_at` | `timestamptz` | NULL | — |
| `review_required_at` | `timestamptz` | NULL | — |
| `last_assessed_at` | `timestamptz` | NULL | — |
| `archived_at` | `timestamptz` | NULL | — |
| `updated_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(learning_plan_id, enrollment_id, course_id)` → [learning_plans](#learning_plans) `(id, enrollment_id, course_id)` (родителей 1, дочерних строк 0..N)
- FK `(topic_id, course_id)` → [topics](#topics) `(id, course_id)` (родителей 1, дочерних строк 0..N)
- FK `(latest_result_id, enrollment_id, topic_id)` → [test_attempt_topic_results](#test_attempt_topic_results) `(id, enrollment_id, topic_id)` (родителей 0..1, дочерних строк 0..N)
- UNIQUE `(learning_plan_id, topic_id)`, `(id, topic_id)`, `(id, learning_plan_id)`
- Индексы `(topic_id)`, `(learning_plan_id, position)`
- failure_streak ≥ 0. latest_result_id, latest_score, knowledge_level и last_assessed_at заданы вместе. mastered и requires_review требуют mastered_at. review_required_at заполнено только и обязательно при requires_review. Доступ вычисляется.

### plan_assignments

Назначение конкретного материала или задания.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `plan_item_id` | `uuid` | — | — |
| `topic_id` | `uuid` | — | — |
| `content_block_id` | `uuid` | NULL | — |
| `practical_task_id` | `uuid` | NULL | — |
| `assignment_type` | `varchar` | — | `material`, `task` |
| `source` | `varchar` | — | `algorithm`, `teacher` |
| `assigned_by` | `uuid` | NULL | — |
| `status` | `varchar` | = `active` | `active`, `completed`, `cancelled` |
| `assigned_at` | `timestamptz` | — | — |
| `completed_at` | `timestamptz` | NULL | — |
| `cancelled_at` | `timestamptz` | NULL | — |
| `reason` | `text` | NULL | — |

- PK `(id)`
- FK `(plan_item_id, topic_id)` → [learning_plan_items](#learning_plan_items) `(id, topic_id)` (родителей 1, дочерних строк 0..N)
- FK `(content_block_id, topic_id)` → [content_blocks](#content_blocks) `(id, topic_id)` (родителей 0..1, дочерних строк 0..N)
- FK `(practical_task_id, topic_id)` → [practical_tasks](#practical_tasks) `(id, topic_id)` (родителей 0..1, дочерних строк 0..N)
- FK `(assigned_by)` → [users](#users) `(id)` (родителей 0..1, дочерних строк 0..N)
- Индексы `(plan_item_id, status)`, `(assigned_by)`
- Ровно одна цель, соответствующая assignment_type. assigned_by обязателен только для teacher, для algorithm всегда NULL. В active обе даты завершения пусты, в конечном состоянии заполнена только соответствующая дата.

### plan_change_logs

История изменений плана.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `learning_plan_id` | `uuid` | — | — |
| `plan_item_id` | `uuid` | NULL | — |
| `changed_by` | `uuid` | NULL | — |
| `change_type` | `varchar` | — | `sync`, `assessment`, `priority`, `reorder`, `assignment`, `review_request`, `archive` |
| `old_value` | `jsonb` | NULL | — |
| `new_value` | `jsonb` | NULL | — |
| `reason` | `text` | — | — |
| `created_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(learning_plan_id)` → [learning_plans](#learning_plans) `(id)` (родителей 1, дочерних строк 0..N)
- FK `(plan_item_id, learning_plan_id)` → [learning_plan_items](#learning_plan_items) `(id, learning_plan_id)` (родителей 0..1, дочерних строк 0..N)
- FK `(changed_by)` → [users](#users) `(id)` (родителей 0..1, дочерних строк 0..N)
- Индексы `(learning_plan_id, created_at)`, `(plan_item_id, created_at)`
- Хотя бы одно значение задано. NULL автора означает системное действие. Для изменения всего плана plan_item_id пуст. Обязательно сохранять причину и инициатора ручного изменения.

## Уведомления и эксплуатация

[Открыть связи раздела](domain-8.svg)

### notifications

Внутреннее уведомление.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `user_id` | `uuid` | — | — |
| `notification_type` | `varchar` | — | `assignment`, `review_request`, `submission_review`, `repeated_failure`, `content_missing`, `course_completed`, `access_changed` |
| `title` | `text` | — | — |
| `message` | `text` | — | — |
| `is_read` | `boolean` | = `false` | — |
| `created_at` | `timestamptz` | — | — |
| `deleted_at` | `timestamptz` | NULL | — |

- PK `(id)`
- FK `(user_id)` → [users](#users) `(id)` (родителей 1, дочерних строк 0..N)
- Индексы `(user_id, is_read, created_at)`
- Удаление скрывает уведомление через deleted_at. Выборки и счётчик исключают скрытые.

### audit_logs

Неизменяемый журнал существенных событий.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `user_id` | `uuid` | NULL | — |
| `action` | `text` | — | — |
| `entity_type` | `text` | — | — |
| `entity_id` | `uuid` | NULL | — |
| `old_data` | `jsonb` | NULL | — |
| `new_data` | `jsonb` | NULL | — |
| `ip_address` | `inet` | NULL | — |
| `created_at` | `timestamptz` | — | — |

- PK `(id)`
- FK `(user_id)` → [users](#users) `(id)` (родителей 0..1, дочерних строк 0..N)
- Индексы `(created_at)`, `(user_id, created_at)`, `(entity_type, entity_id, created_at)`
- Непустые action и entity_type. NULL автора для системы или анонимного запроса. Объект определяется типом и UUID, это исторический адрес, без полиморфного FK. Снимки по разрешённому перечню полей, без секретов.

### backup_logs

Журнал резервного копирования.

| Поле | Тип | NULL / DEFAULT | Допустимые значения |
|---|---|---|---|
| `id` | `uuid` | — | — |
| `backup_path` | `text` | — | — |
| `status` | `varchar` | — | `running`, `succeeded`, `verified`, `failed` |
| `file_size` | `bigint` | NULL | — |
| `backup_type` | `varchar` | — | `automatic`, `manual` |
| `created_by` | `uuid` | NULL | — |
| `checksum` | `bytea` | NULL | — |
| `alembic_revision` | `text` | — | — |
| `started_at` | `timestamptz` | — | — |
| `finished_at` | `timestamptz` | NULL | — |
| `verified_at` | `timestamptz` | NULL | — |
| `error_message` | `text` | NULL | — |

- PK `(id)`
- FK `(created_by)` → [users](#users) `(id)` (родителей 0..1, дочерних строк 0..N)
- Индексы `(started_at)`, `(status, started_at)`
- Для manual требуется автор. running без finished_at, остальные с датой окончания. succeeded и verified требуют размер > 0 и контрольную сумму. verified требует verified_at, failed — безопасное описание ошибки.
