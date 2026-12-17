# PostgreSQL database design

Согласованная схема 1.3 включает 35 таблиц. Ниже дан обзор. Полный состав столбцов, ключей и допустимых значений приведён в [словаре данных](erd/DICTIONARY.md), правила и частичные индексы — в [проекте схемы](DATABASE_DESIGN.md). [ER-диаграмма](erd/overview.svg).

## Общие соглашения
PostgreSQL 16+, UUID PK для сущностей, составные PK для зависимостей тем и счётчиков, TIMESTAMPTZ UTC, проценты NUMERIC(5,2) с диапазоном 0–100, JSONB для snapshots и гибких payload. Все изменения схемы через Alembic. Исторические данные не удалять автоматически.

## Пользователи и безопасность
`users`: id, email (unique normalized lowercase), password_hash, first_name, last_name, role (student/teacher/admin), status (active/blocked), email_verified_at, created_at, updated_at.
`refresh_sessions`: id, user_id, token_hash unique, expires_at, revoked_at, created_at, optional user_agent/ip.
`email_verification_tokens`: id, user_id, purpose (verify_email/set_password), token_hash, expires_at, used_at, created_at.
`password_reset_codes`: id, user_id, code_hash, expires_at, attempts_count, verified_at, reset_token_hash, reset_expires_at, used_at, created_at.
`user_avatars`: id, user_id unique, storage_path, mime_type, file_size, created_at.

`operation_limits`: operation (login/reset/join), subject_hash, window_start, failures, expires_at. Составной ключ по операции, субъекту и началу окна.

## Дисциплины
`courses`: id, teacher_id, title, description, status (draft/active/suspended/archived), mastery_threshold default 80, exam_threshold default 70, created_at, updated_at, archived_at.
`course_enrollments`: id, course_id, student_id, status (active/revoked), joined_at, revoked_by, revoked_at, rejoin_allowed_at; unique(course_id, student_id).
`course_invitation_codes`: id, course_id, code_hash unique, expires_at, max_uses, uses_count, is_active, created_at. Лимит uses проверять и увеличивать атомарно.

## Темы
`topics`: id, course_id, title, description, position, is_required, is_active, created_at, updated_at, archived_at.
`topic_prerequisites`: topic_id, prerequisite_topic_id; composite PK; запрет self-reference; циклы проверять сервисом в транзакции.

## Материалы
`content_blocks`: id, topic_id, title, content, tier, position, is_active, created_at, updated_at, archived_at.
`content_block_links`: id, content_block_id, url, title, position.
`content_block_progress`: id, enrollment_id, content_block_id, is_completed, completed_at; unique(enrollment_id, content_block_id). Изучение материала не означает освоение темы. Markdown без raw HTML, проверка ссылок на backend.

## Практические задания
`practical_tasks`: id, topic_id, title, description, task_type (self_assessment/text_answer/auto_test), tier, position, is_active, created_at, updated_at, archived_at.
`task_submissions`: id, task_id, enrollment_id, submission_number, text_answer nullable, submission_data JSONB nullable, status, submitted_at, completed_at, updated_at, optional test_attempt_id; unique(task_id, enrollment_id, submission_number).
`task_submission_reviews`: id, submission_id, reviewer_id, score nullable 0–100, comment, review_status (accepted/revision_requested), created_at.
`task_test_configs`: id, task_id unique, course_id, task_type, single_choice_count, multiple_choice_count, time_limit_minutes, updated_at.
Для auto_test отправка или истечение с непустым выбором хотя бы в одном вопросе создаёт completed submission. Пустая попытка сохраняется без submission.
Каждая новая текстовая версия — отдельная submission. Auto-test связан с тестовой попыткой; проверять принадлежность попытки тому же студенту и заданию.

## Вопросы
`questions`: id, topic_id, question_text, question_type (single_choice/multiple_choice), difficulty nullable, explanation nullable, is_active, created_at, updated_at, archived_at.
`question_options`: id, question_id, option_text, is_correct, position.
Минимум 2 варианта; single_choice — ровно один правильный; multiple_choice — минимум два правильных.

`csv_import_previews`: id, course_id, author_id, token_hash unique, preview JSONB, expires_at, consumed_at, created_at.

## Конфигурации
`test_configs`: id, course_id, test_type (diagnostic/intermediate/final), time_limit_minutes nullable, is_active; unique(course_id, test_type).
`test_topic_configs`: id, test_config_id, topic_id, single_choice_count, multiple_choice_count; unique(test_config_id, topic_id). Проверять, что тема относится к той же дисциплине.

## Попытки
`test_attempts`: id, course_id, enrollment_id, test_type, test_config_id nullable, task_test_config_id nullable, task_id nullable, topic_id nullable (обязателен для intermediate), attempt_number, status (in_progress/submitted/expired/cancelled), started_at, deadline_at, submitted_at, finished_at, cancel_reason (только для cancelled, см. C6), score_percent, total_questions, correct_count, incorrect_count, config_snapshot JSONB.
В рамках одного подключения разрешена одна активная попытка на тему для intermediate (включая перепроверку) и одна на задание для auto_test. Разные темы и задания независимы. Diagnostic и final исключительны в обоих направлениях. Для их старта требуется завершить или отменить остальные попытки дисциплины, а во время их прохождения другие старты в ней запрещены. Номера и активные попытки защищают частичные индексы по контексту, исключительность — блокировка enrollment. См. [проект схемы](DATABASE_DESIGN.md), раздел 2. Допуск к final фиксируется при старте. В config_snapshot сохраняются версия программы, ID обязательных неархивных тем, ID всех их предков, подтверждение освоения, пороги и настройки экзамена. При отправке и истечении срока применяются условия снимка. Изменения программы не требуют пересдачи начатого экзамена. Действительность доступа проверяется отдельно. Ровно один источник — test_config_id либо task_test_config_id вместе с task_id.
`test_attempt_questions`: id, attempt_id, question_id nullable, question_snapshot JSONB (question text/type/explanation/options and correctness), position.
`test_answers`: id, attempt_question_id unique, selected_option_ids JSONB, is_correct, answered_at. Выбранные IDs валидировать относительно snapshot.
`test_attempt_topic_results`: id, attempt_id, topic_id, total_questions, correct_count, score_percent; unique(attempt_id, topic_id).

## Индивидуальная траектория
`learning_plans`: id, enrollment_id, status, created_at, updated_at. Один активный план на enrollment.
`learning_plan_items`: id, learning_plan_id, topic_id, latest_result_id nullable, failure_streak, mastery_status (not_assessed/in_progress/mastered/requires_review), knowledge_level (low/medium/high nullable), latest_score nullable, priority (low/medium/high), position, mastered_at, review_required_at, last_assessed_at, updated_at; unique(learning_plan_id, topic_id).
Доступность темы (`locked`/`available`) вычисляется по всей цепочке prerequisites, не смешивается с mastery_status.
`plan_assignments`: id, plan_item_id, content_block_id nullable, practical_task_id nullable, assignment_type, source (algorithm/teacher), assigned_by nullable, status, assigned_at, completed_at. Ровно одна из ссылок content_block_id/practical_task_id заполнена.
`plan_change_logs`: id, learning_plan_id, plan_item_id, changed_by nullable для system, change_type, old_value JSONB, new_value JSONB, reason, created_at.

## Уведомления и завершение
`notifications`: id, user_id, notification_type, title, message, is_read, created_at, deleted_at.
`course_completions`: id, enrollment_id unique, final_exam_attempt_id, final_score, completed_at. Первоначальное завершение неизменяемо.

## Аудит и backup
`audit_logs`: id, user_id, action, entity_type, entity_id, old_data JSONB, new_data JSONB, ip_address, created_at. Не логировать секреты.
`backup_logs`: id, backup_path, status, file_size, backup_type (automatic/manual), created_by nullable, checksum, started_at, finished_at, verified_at, error_message. Файлы backup находятся вне БД.

## Индексы и транзакции
Индексы: normalized email unique; courses.teacher_id/status; enrollments course/student/status; topics course/position; questions topic/type/active; attempts enrollment/status/started_at; notifications user/read/created; audit created_at/user.
Транзакционно защищать подключение по коду, старт попытки, submit+scoring, изменение графа зависимостей, обновление плана, completion и CSV confirm.
