# Материалы и практика · этап 4

База /api/v1. Права, Bearer, Origin, CSRF, пагинация и ошибки как в [дисциплинах](COURSES_API.md). Создание возвращает 201, чтение и изменение 200, удаление ссылки и сортировка 204. Чужой ресурс 404, роль 403, конфликт 409, поля 422. Публикация содержимого происходит вместе с курсом. Владелец редактирует программу в draft или suspended. Студент работает в active при действующем зачислении. До подключения состояния освоения в этапе 6 зависимая тема закрыта для студента. Данные прогресса не дают mastery.

## Общие поля

Материал и задание содержат id, topic_id, title (1–200), position от 1, tier (core по умолчанию, basic, practice, extended), is_active и archived_at. Учебный текст до 50 000 символов, Markdown без HTML, изображений и ссылок кроме абсолютных HTTP(S). PATCH принимает непустое подмножество редактируемых полей. Архивирование сохраняет историю, возвращает объект. Списки программы без архива. GET доступен владельцу и студенту с доступом.

## Материалы

- GET и POST /topics/{topicId}/materials — список и создание по title, content и необязательному tier. GET и PATCH /materials/{materialId}, POST /materials/{materialId}/archive. Ответ содержит content и links.
- PATCH /topics/{topicId}/materials/reorder — material_ids, полная перестановка.
- POST /materials/{materialId}/links — title, url. Возвращает id, title, url, position. DELETE /materials/{materialId}/links/{linkId} архивирует.
- GET и PUT /materials/{materialId}/progress — только свой прогресс студента. PUT принимает is_completed. Ответ is_completed и completed_at. Повтор сохраняет дату.

## Практика

- GET и POST /topics/{topicId}/tasks, GET и PATCH /tasks/{taskId}, POST /tasks/{taskId}/archive. Поля title, description, tier, task_type (self_assessment, text_answer, auto_test). Только для auto_test обязателен config с single_choice_count, multiple_choice_count (целые от нуля, сумма положительна) и time_limit_minutes (положительное целое или null). После настройки автотеста или отправки работы тип фиксирован. Запуск автотеста и признак выполнения по C4 относятся к движку этапа 5.
- POST /tasks/{taskId}/submissions — студент передаёт либо submission_data с v=1 и completed=true, либо text_answer (непустой простой текст до 50 000 символов). Самопроверка завершается сразу, повтор не создаёт дубликат. Текст получает submitted. GET /tasks/{taskId}/submissions/me — свои версии от новых к старым.
- GET /courses/{courseId}/submissions — владелец, список версий с необязательным фильтром status. POST /submissions/{submissionId}/review — владелец действующей дисциплины, review_status (accepted либо revision_requested), comment (1–5000), score (0–100 с точностью до сотой только при принятии). Возвращает обновлённую версию. Решение однократно под блокировкой.
- POST /submissions/{submissionId}/resubmit — студент отправляет text_answer только для последней версии revision_requested. 201, следующая версия. Архив запрещает новые отправки, история остаётся.
- GET /submissions/{submissionId} — одна версия с отзывами для владельца курса или автора при действующем доступе.
- Версия содержит id, task_id, task_title, enrollment_id, student_id, student_name, task_type, submission_number, text_answer, submission_data, status, submitted_at, completed_at, reviews (reviewer_id, review_status, comment, score, created_at). Оценка практики не меняет результат тестирования.
