# REST API specification

## Общие правила
Base `/api/v1`; JSON; UUID; Pydantic schemas; единый формат ошибок; pagination для списков; Backend проверяет роль, ownership и enrollment. Архивирование вместо физического удаления. Правильные ответы скрыты до завершения теста.

Пагинация:
```json
{"data":[],"pagination":{"page":1,"page_size":20,"total":100,"total_pages":5}}
```
Ошибка:
```json
{"error":{"code":"VALIDATION_ERROR","message":"Проверьте введённые данные","details":[]}}
```

## Auth

Этап 2.2.1 — [согласованные контракты](AUTH_API.md) и [OpenAPI 3.1](auth.openapi.yaml). Решения Q1–Q11 утверждены. На этапе 2 подключена 21 операция авторизации. На этапе 3 реализованы операции по дисциплинам и программе. Остальные разделы содержат также запланированные маршруты.

`GET /auth/csrf`, `POST /auth/set-password`, `POST /auth/register`, `/auth/verify-email`, `/auth/resend-verification`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/logout-all`, `/auth/password/forgot`, `/auth/password/verify`, `/auth/password/reset`.
Публичная регистрация создаёт только student. До подтверждения email вход запрещён. Для всех изменений обязательны Origin и CSRF. Reset code одноразовый, 10 минут, 5 попыток, resend не чаще 1 раза/мин; не раскрывать существование Email; после смены пароля отозвать все refresh sessions.

## Users
`GET /users/me`, `PATCH /users/me`, `PATCH /users/me/password`, `POST /users/me/avatar`, `DELETE /users/me/avatar`, `GET /users/me/sessions`, `DELETE /users/me/sessions/{sessionId}`.

## Admin
`GET /admin/users`, `POST /admin/users` (только teacher), `POST /admin/users/{userId}/resend-invitation`, `GET /admin/users/{userId}`, `PATCH /admin/users/{userId}`, `POST /admin/users/{userId}/block`, `POST /admin/users/{userId}/unblock`, `PATCH /admin/users/{userId}/role`, `GET /admin/teachers`, `GET /admin/courses`, `GET /admin/statistics`, `GET /admin/audit-logs`, `GET /admin/audit-logs/{logId}`.

## Courses/enrollments
[Контракт этапа 3](COURSES_API.md) уточняет права, тела запросов и ответов, передачу владения и коды. Передача владельца — `POST /admin/courses/{courseId}/transfer` с teacher_id. Списки — `GET /admin/courses`, `GET /admin/teachers`.
`POST /courses`, `GET /courses`, `GET /courses/{courseId}`, `PATCH /courses/{courseId}`, `PATCH /courses/{courseId}/status`, `GET /courses/{courseId}/students`, `GET /courses/{courseId}/statistics`, `POST /courses/{courseId}/archive`.
Codes: `POST/GET /courses/{courseId}/invitation-codes`, `PATCH /courses/{courseId}/invitation-codes/{codeId}`, `POST /courses/{courseId}/invitation-codes/{codeId}/regenerate`.
После выхода студент подключается по действующему коду. После отзыва преподавателем владелец курса сначала явно разрешает повторное подключение через изменение статуса студента. Разрешение не активирует запись само по себе. Восстановление расходует одно использование кода и сохраняет прогресс.

Enrollment: `POST /enrollments/join`, `GET /enrollments`, `GET /enrollments/{enrollmentId}`, `DELETE /enrollments/{enrollmentId}` (logical revoke). Student management: `GET /courses/{courseId}/students/{studentId}`, `PATCH /courses/{courseId}/students/{studentId}/status`, `DELETE /courses/{courseId}/students/{studentId}`.

## Curriculum
`POST/GET /courses/{courseId}/topics`, `GET/PATCH /topics/{topicId}`, `PATCH /courses/{courseId}/topics/reorder`, `POST /topics/{topicId}/archive`, `GET/PUT /topics/{topicId}/prerequisites`.

## Materials
[Контракт материалов и практики этапа 4](CONTENT_API.md).
`POST/GET /topics/{topicId}/materials`, `GET/PATCH /materials/{materialId}`, `PATCH /topics/{topicId}/materials/reorder`, `POST /materials/{materialId}/archive`, `POST /materials/{materialId}/links`, `DELETE /materials/{materialId}/links/{linkId}`, `GET/PUT /materials/{materialId}/progress`.

## Questions
[Проект контракта этапа 5](ASSESSMENT_API.md) уточняет схемы банка, CSV, настроек и попыток.
`POST/GET /topics/{topicId}/questions`, `GET/PATCH /questions/{questionId}`, `POST /questions/{questionId}/archive`, `POST /courses/{courseId}/questions/import/preview`, `POST /courses/{courseId}/questions/import/confirm`, `GET /courses/{courseId}/questions/export`.
CSV preview возвращает временный preview token, срок действия, строки и ошибки; confirm принимает действующий token и импортирует атомарно.

## Tests
При активной диагностике backend отклоняет самостоятельную отмену и выход студента через `DELETE /enrollments/{enrollmentId}`. Отзыв преподавателем остаётся доступен. Для открытой попытки разрешён resume, повторный start запрещён. После системной отмены и восстановления доступа разрешён start новой попытки. После submitted или expired диагностика больше не запускается на этом подключении.

Configs: `GET /courses/{courseId}/tests/configs`, `GET/PUT /courses/{courseId}/tests/configs/{type}`.
Attempts: `POST /tests/start`, `GET /tests/attempts`, `GET /tests/attempts/{attemptId}`, `GET /tests/attempts/{attemptId}/status`, `PUT /tests/attempts/{attemptId}/answers/{questionId}`, `POST /tests/attempts/{attemptId}/submit`, `POST /tests/attempts/{attemptId}/resume`, `GET /tests/attempts/{attemptId}/result`.
В адресе сохранения ответа questionId — UUID test_attempt_questions.id внутри указанной попытки. Автосохранение заменяет предыдущий выбор. Intermediate требует topic_id. Auto-test использует task context. Backend проверяет доступность, банк вопросов и отсутствие конфликтующей попытки на всех путях старта, включая auto-attempts/start. В рамках одного подключения разрешена одна активная попытка на тему для intermediate (включая перепроверку) и одна на задание для auto_test. Разные темы и задания независимы. Diagnostic и final исключительны в обоих направлениях. Для их старта требуется завершить или отменить остальные попытки дисциплины, а во время их прохождения другие старты в ней запрещены. Допуск к final фиксируется при старте. В config_snapshot сохраняются версия программы, ID обязательных неархивных тем, подтверждение освоения, пороги и настройки экзамена. При отправке и истечении срока применяются условия снимка. Изменения программы не требуют пересдачи начатого экзамена. Действительность доступа проверяется отдельно. Submit/timeout транзакционно завершает попытку.

## Tasks
Для автотеста при ручной отправке и истечении времени требуется хотя бы один непустой ответ на момент завершения. Неверный ответ тоже засчитывается как участие. Без ответов сохраняются попытка и 0%, задание не засчитывается. Порога прохождения нет. Факт выполнения и балл возвращать раздельно.

`POST/GET /topics/{topicId}/tasks`, `GET/PATCH /tasks/{taskId}`, `POST /tasks/{taskId}/archive`, `POST /tasks/{taskId}/submissions`, `GET /tasks/{taskId}/submissions/me`, `GET /courses/{courseId}/submissions`, `GET /submissions/{submissionId}`, `POST /submissions/{submissionId}/review`, `POST /submissions/{submissionId}/resubmit`, `POST /tasks/{taskId}/auto-attempts/start`.
Resubmit создаёт новую submission. Проверять, что reviewer — преподаватель дисциплины.

## Learning
`GET /courses/{courseId}/learning-plan`, `GET /learning/topics/{topicId}/status`, `POST /learning/topics/{topicId}/start`, `POST /learning/topics/{topicId}/review`, `GET /learning/recommendations`, `GET /learning/history`, `PATCH /learning/plan-items/{itemId}` (teacher only).
Возвращать отдельно `mastery_status` и вычисляемый `availability_status`.

[Экзамен и завершение](COMPLETION_API.md) дополняют ответы плана, попыток и подключений.

## Analytics
[Контракт этапа 7](ANALYTICS_API.md) определяет расчёты, права, обязательный course_id для индивидуальной аналитики и операции личной ленты.

`GET /analytics/student/overview`, `GET /analytics/courses/{courseId}`, `GET /analytics/courses/{courseId}/students`, `GET /analytics/courses/{courseId}/topics`, `GET /analytics/students/{studentId}`, `GET /analytics/students/{studentId}/history`.

## Notifications
`GET /notifications`, `GET /notifications/unread-count`, `PATCH /notifications/{notificationId}/read`, `POST /notifications/read-all`, `DELETE /notifications/{notificationId}`. Polling достаточно.

## Backup
`GET /admin/backups`, `GET /admin/backups/{backupId}`, `POST /admin/backups`, `POST /admin/backups/{backupId}/verify`, `POST /admin/backups/{backupId}/restore`.
Restore только admin, повторное подтверждение, maintenance mode, предварительная копия, audit. Не принимать filesystem path от клиента.

Каждый endpoint должен иметь request/response schema, права, ошибки, pagination/filtering и OpenAPI описание.
