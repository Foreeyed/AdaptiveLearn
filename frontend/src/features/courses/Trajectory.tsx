import { layers } from './navigation'
import { Missing } from './Shell'
import { Link, useNavigate } from 'react-router-dom'
import { useEffect, useState, lazy, Suspense } from 'react'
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
  prerequisite_ids: string[]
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

function MapView({ items, open, busy }: { items: Item[]; open: (item: Item) => void; busy: boolean }) {
  const rows = layers(items)
  if (!rows.length) return <p>Карта недоступна. Выберите список.</p>
  const width = Math.max(...rows.map((row) => row.length)) * 218
  const positions = new Map(
    rows.flatMap((row, i) =>
      row.map(
        (item, j) =>
          [item.topic_id, { x: width / 2 + (j - (row.length - 1) / 2) * 218, y: i * 156 + 8 }] as const,
      ),
    ),
  )
  return (
    <div className="map" role="region" aria-label="Карта зависимостей" tabIndex={0}>
      <div style={{ width, height: rows.length * 156, position: 'relative', margin: 'auto' }}>
        <svg aria-hidden="true" width={width} height={rows.length * 156}>
          {items.flatMap((t) =>
            t.prerequisite_ids.map((id) => {
              const from = positions.get(id)!,
                to = positions.get(t.topic_id)!
              return (
                <path
                  key={id + t.topic_id}
                  d={`M${from.x} ${from.y + 106} V${from.y + 125} H${to.x} V${to.y} m-5 -7 l5 7 5 -7`}
                  stroke="#54837d"
                  fill="none"
                  strokeWidth="2"
                />
              )
            }),
          )}
        </svg>
        {rows.flat().map((t) => {
          const p = positions.get(t.topic_id)!
          const locked = !!t.blocked_by.length
          const hint = locked
            ? 'Сначала освойте ' +
              items
                .filter((i) => t.blocked_by.includes(i.topic_id))
                .map((i) => i.title)
                .join(', ')
            : mastery[t.mastery_status]
          return (
            <button
              key={t.id}
              style={{ left: p.x - 100, top: p.y }}
              disabled={busy}
              className={locked ? 'locked' : t.mastery_status}
              title={t.title + ' · ' + hint}
              onClick={() => open(t)}
            >
              <b>
                {t.position}. {t.title}
              </b>
              <small>
                {locked ? 'Закрыто' : hint}
                {!t.is_required ? ' · По выбору' : ''}
              </small>
            </button>
          )
        })}
      </div>
    </div>
  )
}

export default function Trajectory({
  path,
  student,
  topic,
  overview,
}: {
  path: string
  student?: string
  topic?: string
  overview?: boolean
}) {
  const navigate = useNavigate()
  const base = '/student' + path
  const [map, setMap] = useState(true)
  const [wide, setWide] = useState(() => matchMedia('(min-width: 700px)').matches)
  useEffect(() => {
    const media = matchMedia('(min-width: 700px)')
    const change = () => setWide(media.matches)
    media.addEventListener('change', change)
    return () => media.removeEventListener('change', change)
  }, [])
  const url = path + '/learning-plan' + (student ? '?student_id=' + student : '')
  const course = path.split('/').pop()!
  const query = useQuery({ queryKey: ['plan', url], gcTime: 0, queryFn: () => authorized<Plan>(url) })
  const [expanded, setExpanded] = useState('')
  const [history, setHistory] = useState(false)
  const { busy, run, error } = useAction()
  if (query.isError || !query.data) return <Pending query={query} />
  const { items, diagnostic_required, progress_percent, average_score, recommendations } = query.data
  if (topic && diagnostic_required)
    return <Curriculum teacher={false} path={path} editable={false} initialTopic={topic} />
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
  const openTopic = (item: Item) => {
    const target = base + '/topics/' + item.topic_id
    if (item.blocked_by.length) {
      navigate(target)
      return
    }
    void run(async () => {
      await authorized(
        '/learning/topics/' + item.topic_id + (item.mastery_status === 'mastered' ? '/review' : '/start'),
        'post',
      )
      navigate(target)
    })
  }
  if (topic) {
    const row = items.find((i) => i.topic_id === topic)
    if (!row) return <Missing />
    return (
      <section className="sheet">
        <Link to={base + '/trajectory'}>← К траектории</Link>
        <h2>{row.title}</h2>
        {row.blocked_by.length ? (
          <>
            <p role="alert">403 · Тема закрыта. Сначала освойте предыдущие темы.</p>
            {row.blocked_by.map((id) => (
              <Link key={id} to={base + '/topics/' + id}>
                {title(id)} →
              </Link>
            ))}
          </>
        ) : (
          <>
            <p>
              {mastery[row.mastery_status]}
              {row.latest_score !== null ? ' · ' + row.latest_score + '%' : ''}
            </p>
            {row.review_request && <p>Преподаватель просит повторить тему — {row.review_request}</p>}
            {row.assignments.map((a) => (
              <p key={a.id}>
                Назначено · {a.title} — {a.reason}
              </p>
            ))}
            <Suspense fallback={<p role="status">Загружаем…</p>}>
              <Learning key={topic} id={topic} teacher={false} editable={false} />
            </Suspense>
            <Start course={course} topic={topic} />
          </>
        )}
      </section>
    )
  }
  const compact = !student && wide && map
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
        {student && <Link to={'/teacher' + path + '/analytics/' + student}>Результаты и история →</Link>}
        {overview ? (
          <div className="actions">
            <Link className="solid" to={base + '/trajectory'}>
              Открыть траекторию
            </Link>
            {recommendations.length > 0 && (
              <button
                disabled={busy}
                onClick={() => openTopic(items.find((i) => i.topic_id === recommendations[0])!)}
              >
                К следующей теме
              </button>
            )}
          </div>
        ) : (
          <>
            {!student && wide && (
              <div className="actions">
                <button aria-pressed={map} onClick={() => setMap(true)}>
                  Карта
                </button>
                <button aria-pressed={!map} onClick={() => setMap(false)}>
                  Список
                </button>
              </div>
            )}
            {compact ? (
              <MapView items={items} busy={busy} open={openTopic} />
            ) : (
              items.map((item) => {
                const locked = item.blocked_by.length > 0
                const open = expanded === item.id && !locked
                return (
                  <article className="topic" key={item.id}>
                    <button
                      className="topic-label"
                      disabled={locked || busy}
                      aria-expanded={student ? open : undefined}
                      onClick={() => {
                        if (open) {
                          setExpanded('')
                          return
                        }
                        if (student) {
                          setExpanded(item.id)
                          return
                        }
                        openTopic(item)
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
                    {item.review_request && (
                      <p>Преподаватель просит повторить тему — {item.review_request}</p>
                    )}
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
                        <Edit item={item} items={items} />
                      </div>
                    )}
                  </article>
                )
              })
            )}
          </>
        )}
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
