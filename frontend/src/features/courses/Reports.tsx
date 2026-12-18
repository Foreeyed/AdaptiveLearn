import { useState, type ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { authorized } from '../auth/session'
import { Pending, useAction } from './shared'

const polling = 30000
function useReport<T>(path: string, interval?: number) {
  return useQuery({
    queryKey: ['report', path],
    queryFn: () => authorized<T>(path),
    refetchInterval: interval,
  })
}

type Page<T> = { data: T[]; pagination: { total_pages: number; total: number } }
function List<T>({
  path,
  render,
  empty,
  interval,
}: {
  path: string
  render: (row: T) => ReactNode
  empty: string
  interval?: number
}) {
  const [page, setPage] = useState(1)
  const query = useReport<Page<T>>(
    path + (path.includes('?') ? '&' : '?') + 'page=' + page + '&page_size=10',
    interval,
  )
  if (query.isError || !query.data) return <Pending query={query} />
  const { data, pagination } = query.data
  return (
    <>
      {data.length ? data.map(render) : <p>{empty}</p>}
      {(page > 1 || pagination.total_pages > 1) && (
        <div className="actions">
          <button disabled={page === 1} onClick={() => setPage(page - 1)}>
            Назад
          </button>
          <small>
            Страница {page} из {Math.max(page, pagination.total_pages)}
          </small>
          <button disabled={page >= pagination.total_pages} onClick={() => setPage(page + 1)}>
            Далее
          </button>
        </div>
      )}
    </>
  )
}

export function InboxLink() {
  const count = useReport<{ count: number }>('/notifications/unread-count', polling)
  return (
    <NavLink to="/notifications">
      Уведомления {count.data?.count ? <b className="badge">{count.data.count}</b> : null}
    </NavLink>
  )
}

type Notice = { id: string; title: string; message: string; is_read: boolean; created_at: string }
const date = (value: string) =>
  new Date(value).toLocaleString('ru-RU', { dateStyle: 'medium', timeStyle: 'short' })
export function Inbox() {
  const { run, busy, error } = useAction()
  return (
    <>
      <header className="heading">
        <h1>Уведомления</h1>
        <button disabled={busy} onClick={() => run(() => authorized('/notifications/read-all', 'post'))}>
          Прочитать все
        </button>
      </header>
      {error}
      <section className="sheet">
        <List<Notice>
          path="/notifications"
          interval={polling}
          empty="Уведомлений пока нет."
          render={(n) => (
            <article className="topic expanded" key={n.id}>
              <div className="line">
                <strong>{n.title}</strong>
                <small>
                  {!n.is_read && 'Новое · '}
                  {date(n.created_at)}
                </small>
              </div>
              <p>{n.message}</p>
              <div className="actions">
                {!n.is_read && (
                  <button
                    disabled={busy}
                    onClick={() => run(() => authorized('/notifications/' + n.id + '/read', 'patch'))}
                  >
                    Отметить прочитанным
                  </button>
                )}
                <button
                  disabled={busy}
                  onClick={() => run(() => authorized('/notifications/' + n.id, 'delete'))}
                >
                  Удалить
                </button>
              </div>
            </article>
          )}
        />
      </section>
    </>
  )
}

type Stats = { progress_percent: number | null; average_score: number | null }
type Metrics = Stats & { required: number; mastered: number }
type Student = Metrics & { student_id: string; name: string }
type Topic = { topic_id: string; title: string }
type Detail = Student & {
  topics: (Topic & { score: number | null; is_required: boolean; level: 'high' | 'low' | 'medium' | null })[]
}
const percent = (n: number | null) => (n === null ? '—' : Number(n).toLocaleString('ru-RU') + ' %')
function Summary({ row }: { row: Stats }) {
  return (
    <div className="summary">
      <div>
        Прогресс <b>{percent(row.progress_percent)}</b>
        {row.progress_percent !== null && (
          <progress aria-label="Прогресс" max="100" value={row.progress_percent} />
        )}
      </div>
      <div>
        Средний результат <b>{percent(row.average_score)}</b>
      </div>
    </div>
  )
}
const kinds = {
  diagnostic: 'Диагностика',
  intermediate: 'Промежуточный тест',
  auto_test: 'Автотест',
  final: 'Экзамен',
}
const statuses = {
  submitted: 'Отправлена',
  expired: 'Время истекло',
  cancelled: 'Отменена',
  in_progress: 'В процессе',
}
const levels = { low: 'Низкий', medium: 'Средний', high: 'Высокий' }
type Attempt = {
  id: string
  test_type: keyof typeof kinds
  status: keyof typeof statuses
  topic: string | null
  started_at: string
  score_percent: number | null
}
function Profile({ course, student, close }: { course: string; student: string; close: () => void }) {
  const path = '/analytics/students/' + student
  const filter = '?course_id=' + course
  const query = useReport<Detail>(path + filter)
  const row = query.data
  return (
    <>
      <div className="heading">
        <button onClick={close}>← К сводке</button>
      </div>
      {query.isError || !row ? (
        <Pending query={query} />
      ) : (
        <>
          <section className="sheet">
            <h2>{row.name}</h2>
            <Summary row={row} />
            <p>
              Освоено обязательных тем — {row.mastered} из {row.required}
            </p>
            {row.topics.map((t) => (
              <div key={t.topic_id} className="line">
                <div>
                  {t.title} {!t.is_required && <small> · по выбору</small>}
                </div>
                <b>{t.level ? levels[t.level] + ' · ' + percent(t.score) : 'Без оценки'}</b>
              </div>
            ))}
          </section>
          <section className="sheet">
            <h2>История попыток</h2>
            <List<Attempt>
              path={path + '/history' + filter}
              empty="Попыток пока нет."
              render={(a) => (
                <div className="line" key={a.id}>
                  <div>
                    {kinds[a.test_type]}
                    {a.topic && ' · ' + a.topic}
                    <br />
                    <small>
                      {date(a.started_at)} · {statuses[a.status]}
                    </small>
                  </div>
                  <b>{percent(a.score_percent)}</b>
                </div>
              )}
            />
          </section>
        </>
      )}
    </>
  )
}
const guide = (
  <p className="intro">
    Прогресс учитывает обязательные темы. Средний результат рассчитан по последним оценкам тем, включая темы
    по выбору. Практика в расчёт не входит.
  </p>
)

type Course = Metrics & { course_id: string; title: string }
export function Overview({ student }: { student: string }) {
  const [course, select] = useState<Course>()
  return (
    <>
      <header className="heading">
        <h1>{course?.title ?? 'Моя аналитика'}</h1>
      </header>
      {guide}
      {course ? (
        <Profile student={student} course={course.course_id} close={() => select(undefined)} />
      ) : (
        <List<Course>
          path="/analytics/student/overview"
          empty="Нет активных дисциплин."
          render={(row) => (
            <section className="sheet" key={row.course_id}>
              <h2>{row.title}</h2>
              <Summary row={row} />
              <div>
                <button onClick={() => select(row)}>Темы и история</button>
              </div>
            </section>
          )}
        />
      )}
    </>
  )
}

type Breakdown = Topic & { assessed: number; mastered: number; average_score: number | null }
export function CourseReport({ course }: { course: string }) {
  const path = '/analytics/courses/' + course
  const query = useReport<Stats & { students: number; assessed: number }>(path)
  const [student, select] = useState<string>()
  if (student) return <Profile student={student} course={course} close={() => select(undefined)} />
  if (query.isError || !query.data) return <Pending query={query} />
  return (
    <>
      <section className="sheet">
        <h2>Сводка по дисциплине</h2>
        <Summary row={query.data} />
        <p>
          Есть оценки у {query.data.assessed} из {query.data.students} студентов
        </p>
        {guide}
      </section>
      <section className="sheet">
        <h2>Результаты по темам</h2>
        <List<Breakdown>
          path={path + '/topics'}
          empty="Активных тем пока нет."
          render={(t) => (
            <div className="line" key={t.topic_id}>
              <div>
                {t.title}
                <br />
                <small>
                  Освоили {t.mastered} из {t.assessed} оценённых
                </small>
              </div>
              <b>{percent(t.average_score)}</b>
            </div>
          )}
        />
      </section>
      <section className="sheet">
        <h2>Студенты</h2>
        <List<Student>
          path={path + '/students'}
          empty="Нет активных подключений."
          render={(s) => (
            <div key={s.student_id} className="topic expanded">
              <div className="line">
                <strong>{s.name}</strong>
                <button onClick={() => select(s.student_id)}>Темы и история</button>
              </div>
              <Summary row={s} />
            </div>
          )}
        />
      </section>
    </>
  )
}
