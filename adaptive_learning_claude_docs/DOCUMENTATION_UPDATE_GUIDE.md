# Руководство по обновлению документации

Этот файл вместе с `DECISIONS.md` передаётся DeepSeek/OpenCode как дополнительный источник требований.

## Важно

Исходные 10 документов не нужно переписывать целиком. Нужно внести согласованные точечные правки и сохранить все не затронутые требования. `DECISIONS.md` является источником истины по решениям C1–C14.

## Файлы, которые нужно проверить и обновить

| Исходный документ | Что исправить |
|---|---|
| `DATABASE.md` | Пороговые поля; удалить `test_configs.passing_threshold`; добавить `tier`; `task_test_configs`; `csv_import_previews`; `verified_at`, `reset_token_hash`; `revoked_by`, `revoked_at`; статус `cancelled`; CHECK/unique/index ограничения; уточнить enum и `submission_data`. |
| `BUSINESS_LOGIC.md` | Уточнить границы score и точность сравнения; формулу адаптации; счётчик неудач; статусы mastery; диагностику; sync_plan; prerequisites; архивные темы; auto-test; таймер/отмену; итоговый экзамен; completion/readiness. |
| `API_SPECIFICATION.md` | Добавить request/response схемы, роли/права, фильтры и ошибки для каждого endpoint; описать CSV preview; password reset token; ручные назначения; avatar GET; cancel attempt; readiness; передачу дисциплины; единый формат ошибок и пагинацию. |
| `PROJECT_SPECIFICATION.md` | Уточнить границы MVP, роли и сценарии там, где они расходятся с решениями; убрать admin access/notifications, если не обеспечены API/моделью. |
| `ARCHITECTURE.md` | Уточнить структуру репозитория и Docker Compose; не добавлять Redis/Celery; описать backend-процесс истечения попыток; backup/restore через CLI; Nginx maintenance mode. |
| `FRONTEND_SPECIFICATION.md` | Согласовать экраны с реальными API; добавить нейтральный ответ регистрации, установку пароля преподавателя, readiness, cancel attempt, безопасный Markdown; убрать неподдерживаемые admin access/notifications. |
| `TESTING.md` | Добавить дробные границы 49.50/79.99; переходы mastery; гонки refresh; лимиты; атомарность invitation code; истечение/отмену; completion; CSV injection; backup verify/restore. |
| `IMPLEMENTATION_PLAN.md` | Использовать обновлённую последовательность этапов ниже; DoD требует фактический вывод команд; frontend входит в каждый функциональный этап. |
| `CLAUDE_CODE_GUIDE.md` | Заменить на `OPENCODE_GUIDE.md` или переименовать и полностью адаптировать к OpenCode + DeepSeek, работающему локально. |
| `README.md` | Убрать формулировку «комплект для Claude Code»; указать, что документы — источник требований для OpenCode/DeepSeek и разработчиков. |

## Точечные изменения схемы БД

DeepSeek должен сверить фактическую схему `DATABASE.md`, не придумывая поля вне контекста:

1. Удалить `test_configs.passing_threshold`; источники порогов — `courses.mastery_threshold` и `courses.exam_threshold`.
2. Добавить `tier` в `content_blocks` и `practical_tasks`, enum: `core`, `basic`, `practice`, `extended`.
3. Добавить `task_test_configs` (одна конфигурация на auto-test практическое задание).
4. Добавить `csv_import_previews` с одноразовым хешированным токеном, автором, курсом, JSONB preview, сроком действия и `consumed_at`.
5. Добавить `verified_at` и `reset_token_hash` в сущность кодов сброса пароля.
6. Добавить `revoked_by` и `revoked_at` в `course_enrollments`.
7. Добавить `cancelled` в статусы попытки.
8. Проверить CHECK constraints для процентов, порогов, счётчиков, взаимоисключающих ссылок и `uses_count <= max_uses`.
9. Проверить partial unique indexes: одна незавершённая попытка на контекст и один активный план на enrollment. Проверить исключительность diagnostic и final под блокировкой enrollment.
10. Проверить индексы из аудита Claude, особенно refresh_sessions(user_id), attempt_questions(attempt_id, position), test_attempt_topic_results(topic_id), learning_plan_items(topic_id), plan_assignments(plan_item_id, status), task_submissions(task_id, enrollment_id), deadline_at для незавершённых попыток.
11. Исторические сущности не удалять каскадно. Для сущностей, на которые ссылается история, предпочитать RESTRICT; конкретные FK сверить с существующей моделью.
12. Уточнить, нужен ли `total_questions` в `test_attempts`, чтобы корректно считать пропуски.

## Обновлённый порядок разработки

0. Зафиксировать решения в `DECISIONS.md`.
1. Bootstrap: монорепозиторий, Compose, Nginx, Backend, Frontend, PostgreSQL, health checks.
2. База данных и авторизация.
3. Дисциплины, enrollment, invitation codes и жизненный цикл.
4. Темы, prerequisites и учебный контент.
5. Практические задания (`self_assessment`, `text_answer`, версии и проверка).
6. Банк вопросов, CSV, конфигурации тестов, проверка достаточности.
7. Движок тестов: попытки, snapshots, timer, expiry, resume, cancel.
8. Обучающий движок: диагностика, план, mastery, адаптация, назначения, auto-test.
9. Readiness, итоговый экзамен, completion и режим повторения.
10. Аналитика и уведомления.
11. Admin, аудит и backup/restore CLI.
12. Hardening: E2E, нагрузочные проверки, demo seed, README и сценарий демонстрации.

Frontend реализуется постепенно в каждом этапе, а не отдельным поздним блоком.

## Требования к работе DeepSeek

- Сначала изучить все документы и составить карту противоречий.
- Внести правки в документацию, не начинать код, пока пользователь не проверит обновлённые документы.
- Не заменять целые документы сокращёнными версиями.
- Не удалять существующие требования, если они не противоречат решениям.
- Сначала показать список файлов и план изменений.
- После изменений показать `git diff --stat` и краткий перечень решений.
- Если для точного исправления не хватает исходного контекста, задать вопрос, а не додумывать.
