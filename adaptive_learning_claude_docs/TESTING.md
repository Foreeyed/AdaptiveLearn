# Testing strategy

## Backend unit
Pytest. Проверять пороги 0/49/50/79/80/100; scoring; single/multiple choice; генерацию теста; достаточность банка; prerequisites/cycles; adaptation; review; readiness; permissions.

## Backend integration
Использовать отдельную PostgreSQL test DB, например в Docker. Проверять auth, CRUD курсов/тем, invitation code race conditions, тестовые попытки/ответы/timer/timeout, scoring, plan updates, manual assignments, submissions/reviews, CSV preview/confirm, notifications/audit.

## API permissions
Для каждой роли проверить allowed/denied. Студент не получает чужие данные; teacher — только свои курсы; student не меняет роль; правильные ответы скрыты до submit; завершённую попытку нельзя менять; blocked/revoked users теряют соответствующий доступ.

## Frontend
Vitest + React Testing Library: формы, validation, route guards, loading/empty/error, dashboards, test UI, autosave states, responsive key screens.

## E2E
Playwright: admin creates teacher → teacher creates course/topics/prerequisites/content/questions/config → activates course → student registers/verifies/joins → diagnostic → plan → topic study/intermediate test → adaptation → teacher reviews submission → student masters required topics → final exam → completion → review mode.

## Edge cases
Закрытие браузера; resume; deadline; пустые ответы; double submit; parallel start; edit question after prior attempt; archive content; diagnostic mastery with unmet prerequisites; cycle dependencies; disabled invitation code; max uses; block user; SMTP failure; DB unavailable; backup/restore failure.

## Load
Locust или аналог. Цель до 200 concurrent users. Проверять auth, dashboard, course, test answer submissions, analytics. Цели API p95/типовые запросы до 500 ms и основные страницы до 3 s должны быть подтверждены измерениями и окружением.

## MVP mandatory
Unit, integration, permissions, базовые frontend tests, ключевые E2E, базовая нагрузочная проверка. Full security audit, CI/CD и масштабные load tests — после MVP.

## Согласованные сценарии C5–C7

- При активной диагностике отклонить отмену студентом и самостоятельный выход, включая гонку выхода со стартом. Разрыв соединения и resume сохраняют UUID, ответы и исходный deadline.
- После системной отмены нет оценки и первичного плана. До возврата доступа старт запрещён. После возврата новый старт получает новый номер, старая попытка и ответы остаются в истории.
- Проверить submitted и expired по отдельности. Повторная обработка создаёт ровно один первичный план. Новый старт запрещён и после повторного подключения.

- Два старта на одну тему (включая перепроверку) или одно задание дают одну активную попытку. Разные темы и задания допускают параллельную работу.
- Проверить оба порядка и одновременный старт final с intermediate или auto_test. Не допускать пересечения. Аналогично для diagnostic. Исключительность не затрагивает другое подключение.
- После допуска по 10 освоенным темам добавить одиннадцатую и повысить порог с 70 до 95. При действующем доступе 90% дают completion по исходным условиям. Проверить submit и expiry, неизменность снимка и применение новых условий к будущим попыткам.
- Проверить все шесть причин отмены из C6, область действия по студенту, подключению и курсу, попытки с таймером и без него. Ответы сохранены, оценки нет, серия неудач и освоение не меняются. После восстановления доступа resume запрещён.
- При истечении до ограничения и задержке фоновой проверки ожидать expired с оценкой. Проверить гонку ограничения с submit и expiry, исключить повторную обработку и перезапись конечного статуса.

## Приёмка остальных решений 1.3

- Для submitted и expired проверить отсутствующие ответы, опустевший после снятия выбор и один неверный ответ. Во всех трёх случаях возможны 0%, только в последнем создаётся completed submission. Повторная обработка не создаёт вторую запись. Пустая попытка не отменяет прежнее выполнение. Отмена никогда не засчитывается.
- A → B → C, где A необязательна, B освоена диагностикой. До освоения A закрыты B для изучения, C и экзамен, если B или C обязательны. Проверить объяснение при 100% прогресса и сохранность допуска после изменения графа во время финала.
- Первая неудачная перепроверка даёт requires_review и серию 1, вторая — 2, третья вызывает уведомление. Успех сбрасывает серию. Дата первого освоения сохраняется.
- После выхода и отзыва проверить оба пути возврата. До разрешения преподавателя его отзыв не обходится кодом. Разрешение одноразовое, одновременные запросы восстановления расходуют одно использование. Сохраняются первичный enrollment, диагностика, прогресс и завершение.
- Проверить изоляцию счётчиков по операции, субъекту и окну, конкурентные ошибки, границу 429 и истечение окна. Отдельно проверить одноразовость установки пароля, сроки preview и reset, гонку refresh, лимиты Markdown и аватаров.
- Проверить логическое удаление уведомлений, неизменность оценённых ответов и сохранность всех версий текстовых работ.
