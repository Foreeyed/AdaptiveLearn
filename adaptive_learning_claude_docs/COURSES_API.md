# Дисциплины и программа · этап 3

Контракт от 18 декабря 2026 г. База /api/v1. Правила C1, C5, C8, C10–C11 и [словарь](erd/DICTIONARY.md). Bearer обязателен. Для изменений также Origin и подписанная пара CSRF из [контракта доступа](AUTH_API.md). Массивы ресурсов возвращаются как data и pagination (page от 1, page_size 1–100, по умолчанию 20, total, total_pages). Пустой результат имеет total_pages 0. UUID в путях. Время с зоной. Проценты передаются десятичными числами либо строками с точностью до сотой, возвращаются строками. PATCH меняет переданные поля. Неизвестные поля запрещены.

401 — нет действующей сессии, 403 — роль, блокировка или CSRF, 404 — чужая или отсутствующая запись, 409 — конфликт состояния, 422 — ошибка полей, 429 — лимит с Retry-After, 503 — недоступность БД. Формат error.code/message/details как у авторизации. Чтение и изменение возвращают 200, создание 201, DELETE 204. Изменения аудитируются без кодов и хешей.

## Дисциплины

- POST /courses — преподаватель создаёт draft. Поля title (1–200 после обрезки), description (необязательно, до 5000 или null), mastery_threshold (50–100, по умолчанию 80), exam_threshold (0–100, по умолчанию 70). Ответ Course содержит эти поля, id, teacher_id, status, curriculum_version, created_at, updated_at, archived_at.
- GET /courses и GET /courses/{courseId} — свои дисциплины преподавателя, у студента только доступные active с действующим зачислением. PATCH /courses/{courseId} — владелец, поля создания. Архив только для чтения.
- PATCH /courses/{courseId}/status принимает status по C11. POST /courses/{courseId}/archive без тела. Оба возвращают Course. При активации и возобновлении 409 с перечнем проблем в details, если отсутствует обязательная тема, активные diagnostic/intermediate/final, задания промежуточного теста для каждой активной темы или достаточное число пригодных вопросов. Диагностика и экзамен могут охватывать часть тем. Для изменения структуры опубликованной программы сначала приостановить курс.
- GET /courses/{courseId}/statistics — владелец, числа active_students, revoked_students, topics, required_topics. Учебная аналитика относится к этапу 7.
- GET /admin/courses — администратор, список Course. GET /admin/teachers — подтверждённые действующие преподаватели (id, first_name, last_name, email). POST /admin/courses/{courseId}/transfer принимает teacher_id, возвращает Course. При передаче закрываются коды прежнего владельца. Сначала передать все неархивные дисциплины, затем блокировать преподавателя или менять роль. Для студента смена роли требует закрытия активных подключений к неархивным курсам.

## Темы

- POST /courses/{courseId}/topics — владелец, title, description как у Course, is_required по умолчанию true. Ответ Topic содержит эти поля, id, course_id, position от 1, is_active, archived_at. PATCH /topics/{topicId} — те же изменяемые поля. POST /topics/{topicId}/archive — без тела, возвращает Topic. При входящей зависимости 409.
- GET /courses/{courseId}/topics и GET /topics/{topicId} — программа владельца или метаданные действующего курса для зачисленного студента. У студента нет доступа к архивным темам. Список по умолчанию без архива. Просмотр структуры не открывает учебный контент.
- PATCH /courses/{courseId}/topics/reorder принимает topic_ids — полную перестановку неархивных тем. Ответ 204. GET и PUT /topics/{topicId}/prerequisites читают и заменяют объект topic_ids из прямых предшественников. Запись только владельцем. Не допускаются дубли, чужие темы, самоссылки и циклы. Порядок показа не определяет доступ. Изменение программы увеличивает curriculum_version, повтор без изменений сохраняет версию.

## Коды и доступ

- POST /courses/{courseId}/invitation-codes — владелец активной дисциплины, expires_at в будущем, max_uses от 1. Ответ Code содержит id, course_id, created_at, expires_at, max_uses, uses_count, is_active и однократно code. GET по тому же пути возвращает список без code. PATCH /courses/{courseId}/invitation-codes/{codeId} принимает is_active=false для закрытия. POST /courses/{courseId}/invitation-codes/{codeId}/regenerate — новый срок и лимит, 201 с новым кодом, старый закрывается.
- POST /enrollments/join — студент, code без внешних пробелов, регистр не важен. 200 Enrollment с id, course_id, student_id, status, joined_at, revoked_at, rejoin_allowed_at и полями course_title, course_status, self_left. Непригодный код или запрет подключения дают общий 400. Десять отказов за окно 15 минут на UUID, далее 429. Действующее подключение не расходует ещё одно место. Восстановление расходует одно.
- GET /enrollments и GET /enrollments/{enrollmentId} — собственные подключения студента. DELETE /enrollments/{enrollmentId} — выход с сохранением истории. Отзыв преподавателя нельзя изменить самостоятельным выходом.
- GET /courses/{courseId}/students и GET /courses/{courseId}/students/{studentId} — владелец, Enrollment с first_name, last_name и email. DELETE /courses/{courseId}/students/{studentId} — отзыв. PATCH /courses/{courseId}/students/{studentId}/status принимает status из revoked и rejoin_allowed. Возвращает запись студента. Разрешение только после отзыва преподавателем, само подключение остаётся revoked до ввода кода.

## Граница с тестированием

Этап 3 проверяет опубликованные данные банка и конфигурации по словарю. До появления редактора этапа 5 новый пустой курс остаётся черновиком. Примеры готового банка существуют только в тестах. При реализации попыток добавить запрет выхода во время диагностики и отмены C6, при подключении планов — sync_plan по версии программы.
