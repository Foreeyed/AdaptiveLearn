# Frontend specification

## UX
Современный минималистичный SaaS Dashboard. Светлая тема основная, нейтральная палитра, ясная навигация, компактные карточки и таблицы. Не перегружать главные экраны графиками, цифрами, шкалами и индикаторами. Подробная аналитика — отдельно. MVP полностью на русском; строки вынести из компонентов для будущей локализации.

## Layout
Desktop: sidebar слева, header с breadcrumbs/уведомлениями/профилем.
Tablet: сворачиваемая sidebar.
Mobile: drawer, адаптированные карточки и таблицы.

## Экраны
Public: login, register, email verification, resend verification, teacher password setup, password reset, 403, 404.
Common: profile, notifications.
Student: dashboard, courses, course overview, diagnostic, trajectory, topic study, tasks, tests, final exam, analytics, history.
Teacher: dashboard, courses, students, curriculum, materials, question bank, tasks, submissions review, individual plans, analytics, settings.
Admin: dashboard, users, teachers, courses, access, audit logs, backups, notifications, profile.

## Навигация
Примеры URL:
`/login`, `/register`, `/profile`;
`/student/dashboard`, `/student/courses/:courseId`, `/student/courses/:courseId/trajectory`, `/student/courses/:courseId/topics/:topicId`, `/student/tests/:attemptId`;
`/teacher/dashboard`, `/teacher/courses/:courseId/curriculum`, `/teacher/courses/:courseId/questions`, `/teacher/courses/:courseId/students`;
`/admin/dashboard`, `/admin/users`, `/admin/courses`, `/admin/audit-logs`.

## Студенческий UX
Dashboard — карточки дисциплин с компактным прогрессом, освоенными/оставшимися темами и статусом.
Course overview — постоянная контекстная навигация; до диагностики призыв пройти диагностику, после — траектория, экзамен после readiness, после завершения — review mode.
Trajectory — карта+список; Desktop/Laptop карта по умолчанию, Tablet оба режима, Mobile список. React Flow допустим, но список обязателен как альтернатива.
Topic study — свободная навигация между теорией и практикой, промежуточный тест для тем, не освоенных по диагностике. Если для допуска к экзамену не хватает необязательного предка, показывать недостающую тему даже при 100% обязательного прогресса.
Tasks — список и отдельная страница/панель. Показывать полученные от backend балл и факт выполнения раздельно. Для пустого автотеста объяснять, что нужен хотя бы один ответ.
Test UI — один вопрос, номера, назад/вперёд, счётчик, таймер при наличии, сводка, изменение до submit. Показывать saved/pending/error. Не показывать correct answers до завершения.

## Teacher/Admin UX
Teacher dashboard — карточки дисциплин и компактная статистика. Разделы: дисциплины, студенты, программа, материалы, банк вопросов, задания, проверка работ, индивидуальные планы, аналитика, настройки.
Admin разделы: dashboard, users, teachers, courses, access, audit logs, backups, notifications, profile.

## State/auth
TanStack Query — server state; React state — UI; React Hook Form + Zod — формы. Redux/Zustand не добавлять без причины.
Access Token — только в памяти; Refresh Token — HttpOnly Cookie. Общий refresh и один повтор после успеха только при 401 защищённого Bearer-запроса до выполнения действия. При 401 на входе показать общую ошибку и предложить повторную отправку письма. После подтверждения адреса или установки пароля перейти ко входу. См. [контракт](AUTH_API.md). Backend всё равно проверяет права. Cookie/CSRF/credentials должны быть настроены согласованно.

## Errors
Единые loading/empty/success/error/offline состояния. 400 invalid action or confirmation, 401 unauthorized, 403 forbidden, 404 not found, 409 conflict, 422 field errors, 429 rate limit, 500 generic. Не показывать traceback/SQL.

## Components
Переиспользуемые Button, Input, Select, Dialog, Drawer, Card, Table, Badge, Toast, EmptyState, LoadingState, ErrorState, Pagination, ConfirmDialog. Использовать shadcn/ui/Tailwind.
Доступность: labels, keyboard navigation, visible focus, contrast, accessible names.

## Интерфейс этапа 3

После авторизации открывается список дисциплин текущей роли. Навигация использует React Router, списки и карточки загружаются через TanStack Query и общий Axios. Данные разделены по сеансам. После успешного изменения клиент перечитывает актуальные данные. На узком экране боковое меню переходит в верхнюю навигацию. Профиль и выход доступны всем ролям.

- Преподаватель создаёт черновик, настраивает пороги, порядок и зависимости. Условия публикации показывает сервер. Полный код выводится только сразу после выдачи.
- Студент вводит код и видит программу доступных дисциплин. Участие в архивных и приостановленных курсах видно в истории. Навигация по структуре не означает допуск к материалам.
- Администратор передаёт дисциплину другому действующему преподавателю с предупреждением об отзыве кодов.

## Интерфейс этапа 9

Эти маршруты заменяют стартовую навигацию этапа 3. После обычного входа открывается /{role}/dashboard. При входе по защищённой ссылке сохраняется исходный путь. Для чужого ролевого раздела показывается 403, для неизвестного маршрута — 404. Окончательная проверка объектов выполняется API. Обновление по прямому адресу требует штатного SPA fallback.

- /student/courses/:id открывает обзор. Дочерние пути trajectory, topics/:topicId, history и analytics открывают траекторию, тему, попытки и результаты. Прежняя ссылка curriculum переводит к траектории. Для карты используются прямые зависимости prerequisite_ids из плана. Статусы и блокировки определяет сервер. На экранах уже 700 px доступен список без карты.
- /teacher/courses/:id открывает программу. Дочерние пути curriculum, bank (также questions), students, codes, reviews, analytics и settings ведут к разделам дисциплины. У students и analytics есть дочерний путь /:studentId. В архиве настройки скрыты.
- /admin/users открывает приглашения и управление доступом по UUID. /admin/teachers показывает подтверждённых действующих преподавателей. /admin/courses отвечает за передачу дисциплин. Общий каталог пользователей, журнал аудита и резервные копии не представлены отдельными списками без API.
- /profile и /notifications общие. До 960 px включительно боковая панель заменяется модальным меню. Для вопросов всех типов используются один экран на вопрос, счётчик ответов и навигация. Результат с объяснениями отображается после оценки.
