import { Link } from 'react-router-dom'
import { useState, lazy, Suspense } from 'react'
import { useQuery } from '@tanstack/react-query'
import { authorized } from '../auth/session'
import { collect } from './api'
import { Pending, useAction } from './shared'
import { Start, History } from './Tests'
import { Curriculum } from './Curriculum'

const Learning = lazy(() => import('./Learning'))
const mastery = {
  not_assessed: 'Без оценки',
  in_progress: 'В изучении',
  mastered: 'Освоено',
  requires_review: 'Нужно повторить',
}
const priorities = { high: 'Высокий', medium: 'Средний', low: 'Низкий' }
type Assignment = {
  id: string
  title: string
  assignment_type: 'material' | 'task'
  source: 'algorithm' | 'teacher'
  reason: string
}
type Item = {
  id: string
  topic_id: string
  title: string
  is_required: boolean
  mastery_status: keyof typeof mastery
  priority: keyof typeof priorities
  position: number
  latest_score: number | null
  review_request: string | null
  failure_streak: number
  blocked_by: string[]
  assignments: Assignment[]
}
type Plan = {
  exam_available: boolean
  exam_threshold: number | null
  exam_reason: string | null
  completion: { final_score: number; completed_at: string; final_exam_attempt_id: string } | null
  items: Item[]
  diagnostic_required: boolean
  progress_percent: number | null
  average_score: number | null
  recommendations: string[]
}
type Resource = { id: string; title: string }
type Event = {
  id: string
  created_at: string
  plan_item_id: string | null
  reason: string
  change_type: string
  changed_by: string | null
}
const actions = {
  priority: 'Приоритет',
  reorder: 'Порядок',
  assessment: 'Проверка',
  sync: 'План',
  assignment: 'Назначение',
  archive: 'Архив',
  review_request: 'Просьба повторить',
}

function Changes({ filter, items }: { filter: string; items: Item[] }) {
  const [page, setPage] = useState(1)
  const url = '/learning/history?' + filter + '&page=' + page
  const query = useQuery({
    queryKey: [url],
    queryFn: () => authorized<{ data: Event[]; pagination: { total_pages: number } }>(url),
  })
  if (!query.data) return <Pending query={query} />
  return (
    <div className="sheet">
      {!query.data.data.length && <p>Пока нет изменений.</p>}
      {query.data.data.map((event) => (
        <div key={event.id}>
          <small>
            {new Date(event.created_at).toLocaleString('ru')} ·{' '}
            {actions[event.change_type as keyof typeof actions]} ·{' '}
            {items.find((i) => i.id === event.plan_item_id)?.title ?? 'Программа'}
          </small>
          <p>{event.reason}</p>
        </div>
      ))}
      <div className="actions">
        {page > 1 && <button onClick={() => setPage(page - 1)}>Назад</button>}
        {page < query.data.pagination.total_pages && <button onClick={() => setPage(page + 1)}>Далее</button>}
      </div>
    </div>
  )
}

function Edit({ item, items }: { item: Item; items: Item[] }) {
  const url = '/learning/plan-items/' + item.id
  const path = '/topics/' + item.topic_id
  const { run, error, busy } = useAction()
  const [mode, setMode] = useState('order')
  const [saved, setSaved] = useState(false)
  const resources = useQuery({
    queryKey: ['choices', path],
    queryFn: async () => {
      const [materials, tasks] = await Promise.all([
        collect<Resource>(path + '/materials'),
        collect<Resource>(path + '/tasks'),
      ])
      return [
        ...materials.map((m) => ({ ...m, type: 'material' })),
        ...tasks.map((t) => ({ ...t, type: 'task' })),
      ]
    },
  })
  const manual = item.assignments.filter((r) => r.source === 'teacher')
  const needTarget = mode === 'add' || mode === 'replace'
  return (
    <form
      onChange={() => setSaved(false)}
      onSubmit={(e) => {
        e.preventDefault()
        const f = new FormData(e.currentTarget)
        const reason = String(f.get('reason')).trim()
        void run(async () => {
          if (mode === 'order')
            await authorized(url, 'patch', {
              priority: f.get('priority'),
              position: Number(f.get('position')),
              reason,
            })
          else if (mode === 'review') await authorized(url + '/review', 'post', { reason })
          else if (mode === 'cancel')
            await authorized('/learning/assignments/' + f.get('assignment') + '/cancel', 'post', { reason })
          else {
            const [assignment_type, target_id] = String(f.get('target')).split(':')
            await authorized(
              mode === 'add' ? url + '/assignments' : '/learning/assignments/' + f.get('assignment'),
              mode === 'add' ? 'post' : 'patch',
              { reason, assignment_type, target_id },
            )
          }
          setSaved(true)
          setMode('order')
        })
      }}
    >
      <label>
        Действие
        <select value={mode} onChange={(e) => setMode(e.target.value)}>
          <option value="order">Приоритет и порядок</option>
          <option value="review">Попросить повторить</option>
          <option value="add">Назначить материал или задание</option>
          {!!manual.length && (
            <>
              <option value="replace">Заменить назначение</option>
              <option value="cancel">Отменить назначение</option>
            </>
          )}
        </select>
      </label>
      {mode === 'order' && (
        <div className="pair">
          <label>
            Приоритет
            <select name="priority" defaultValue={item.priority}>
              {Object.entries(priorities).map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Позиция
            <select name="position" defaultValue={item.position}>
              {items
                .filter((i) => !i.blocked_by.length)
                .map((i) => (
                  <option key={i.id} value={i.position}>
                    {i.position}
                  </option>
                ))}
            </select>
          </label>
        </div>
      )}
      {(mode === 'replace' || mode === 'cancel') && (
        <label>
          Ручное назначение
          <select name="assignment" required>
            {manual.map((r) => (
              <option key={r.id} value={r.id}>
                {r.title}
              </option>
            ))}
          </select>
        </label>
      )}
      {needTarget &&
        (!resources.data ? (
          <Pending query={resources} />
        ) : resources.data.length ? (
          <label>
            Контент
            <select name="target" required>
              {resources.data.map((r) => (
                <option key={r.id} value={r.type + ':' + r.id}>
                  {r.type === 'task' ? 'Задание' : 'Материал'} · {r.title}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <p>Нет доступных материалов и заданий.</p>
        ))}
      <label>
        Причина
        <input name="reason" maxLength={1000} required pattern=".*\S.*" />
      </label>
      <button className="solid" disabled={busy || (needTarget && !resources.data?.length)}>
        Применить
      </button>
      {saved && <p role="status">Изменения сохранены</p>}
      {error}
    </form>
  )
}

export default function Trajectory({ path, student }: { path: string; student?: string }) {
  const url = path + '/learning-plan' + (student ? '?student_id=' + student : '')
  const course = path.split('/').pop()!
  const query = useQuery({ queryKey: ['plan', url], gcTime: 0, queryFn: () => authorized<Plan>(url) })
  const [expanded, setExpanded] = useState('')
  const [history, setHistory] = useState(false)
  const { busy, run, error } = useAction()
  if (query.isError || !query.data) return <Pending query={query} />
  const { items, diagnostic_required, progress_percent, average_score, recommendations } = query.data
  if (diagnostic_required)
    return student ? (
      <p>Студент ещё не прошёл диагностику.</p>
    ) : (
      <>
        <section className="sheet">
          <h2>Начните с диагностики</h2>
          <p>После проверки здесь появится индивидуальный план.</p>
        </section>
        <History course={course} diagnostic />
        <Curriculum teacher={false} path={path} editable={false} />
      </>
    )
  const { completion, exam_available, exam_threshold, exam_reason } = query.data
  const title = (id: string) => items.find((i) => i.topic_id === id)?.title
  return (
    <div className="trajectory">
      <section className="sheet">
        {completion ? (
          <>
            <h2>Дисциплина завершена</h2>
            <div className="line">
              <strong>Экзамен · {completion.final_score}%</strong>
              <span>{new Date(completion.completed_at).toLocaleDateString('ru-RU')}</span>
            </div>
            {!student && (
              <Link to={'/student/tests/' + completion.final_exam_attempt_id}>Результат экзамена →</Link>
            )}
            <p>
              В режиме повторения можно изучать материалы и проходить тематические тесты. Текущий прогресс
              может измениться. Результат экзамена сохранится.
            </p>
          </>
        ) : (
          <>
            <h2>Итоговый экзамен</h2>
            {exam_available ? (
              <div className="line">
                <strong>Допуск получен · порог {exam_threshold}%</strong>
                {!student && <Start course={course} final />}
              </div>
            ) : (
              <p>{exam_reason}</p>
            )}
          </>
        )}
      </section>
      <section className="sheet">
        <h2>{completion ? 'Режим повторения' : 'Индивидуальный план'}</h2>
        <div className="line">
          <strong>Освоено {progress_percent ?? '—'}%</strong>
          <span>Средний результат {average_score === null ? '—' : average_score + '%'}</span>
        </div>
        <progress aria-label="Освоение обязательных тем" value={progress_percent ?? 0} max={100} />
        <p>
          {recommendations.length
            ? 'Следующая тема — ' + title(recommendations[0])
            : 'Открытых рекомендаций нет.'}
        </p>
        {error}
        {items.map((item) => {
          const locked = item.blocked_by.length > 0
          const open = expanded === item.id && !locked
          return (
            <article className="topic" key={item.id}>
              <button
                className="topic-label"
                disabled={locked || busy}
                aria-expanded={open}
                onClick={() => {
                  if (open) {
                    setExpanded('')
                    return
                  }
                  if (student) {
                    setExpanded(item.id)
                    return
                  }
                  void run(async () => {
                    await authorized(
                      '/learning/topics/' +
                        item.topic_id +
                        (item.mastery_status === 'mastered' ? '/review' : '/start'),
                      'post',
                    )
                    setExpanded(item.id)
                  })
                }}
              >
                <span>{item.position}</span>
                <b>
                  {item.title}
                  <small>
                    {mastery[item.mastery_status]}
                    {item.latest_score !== null && ' · ' + item.latest_score + '%'}
                    {!item.is_required && ' · По выбору'}
                  </small>
                </b>
              </button>
              {locked ? (
                <p>Сначала освойте темы — {item.blocked_by.map(title).join(', ')}</p>
              ) : (
                <small>
                  Приоритет — {priorities[item.priority]}
                  {item.failure_streak > 0 && ' · Неудачных проверок подряд — ' + item.failure_streak}
                </small>
              )}
              {item.review_request && <p>Преподаватель просит повторить тему — {item.review_request}</p>}
              {!locked &&
                item.assignments.map((a) => (
                  <p key={a.id}>
                    <b>
                      {a.assignment_type === 'material' ? 'Материал' : 'Задание'} · {a.title}
                    </b>
                    {a.source === 'teacher' ? ' — от преподавателя. ' + a.reason : ''}
                  </p>
                ))}
              {open && (
                <div className="expanded">
                  {student ? (
                    <Edit item={item} items={items} />
                  ) : (
                    <>
                      <Suspense fallback={<p>Загружаем…</p>}>
                        <Learning key={item.id} id={item.topic_id} teacher={false} editable={false} />
                      </Suspense>
                      <Start course={course} topic={item.topic_id} />
                    </>
                  )}
                </div>
              )}
            </article>
          )
        })}
        <button aria-expanded={history} onClick={() => setHistory(!history)}>
          История плана
        </button>
        {history && (
          <Changes filter={'course_id=' + course + (student ? '&student_id=' + student : '')} items={items} />
        )}
      </section>
      {!student && <History course={course} />}
    </div>
  )
}
