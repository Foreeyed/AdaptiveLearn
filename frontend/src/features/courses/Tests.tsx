import { StudyText } from './StudyText'
import { useState, useEffect } from 'react'
import { useMutation, useQueryClient, useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { failure } from './api'
import { authorized } from '../auth/session'
import { Pending, useAction } from './shared'

const kinds = {
  diagnostic: 'Диагностика',
  intermediate: 'Промежуточный тест',
  auto_test: 'Автотест',
  final: 'Экзамен',
}
const states = {
  in_progress: 'Продолжить',
  cancelled: 'Отменена',
  submitted: 'Результат',
  expired: 'Время истекло',
}
type Summary = {
  id: string
  course_id: string
  topic_id: string | null
  test_type: keyof typeof kinds
  status: keyof typeof states
  attempt_number: number
  started_at: string
  deadline_at: string | null
  server_time: string
}
type Question = {
  id: string
  question_type: string
  question_text: string
  options: { id: string; option_text: string }[]
  selected_option_ids: string[]
  correct_option_ids?: string[]
  explanation?: string
  is_correct?: boolean
}
type Detail = Summary & {
  questions: Question[]
  score_percent?: number
  correct_count?: number
  task_completed?: boolean
  passed?: boolean
  exam_threshold?: string
  topics?: { topic_id: string; title: string; correct_count: number; total_questions: number }[]
}
const route = '/student/tests/'
const api = '/tests/attempts'

export function Start({
  course,
  topic,
  task,
  final,
}: {
  final?: boolean
  course?: string
  topic?: string
  task?: string
}) {
  const navigate = useNavigate()
  const { busy, run, error } = useAction()
  const kind = final ? 'final' : task ? 'auto_test' : topic ? 'intermediate' : 'diagnostic'
  return (
    <>
      <button
        disabled={busy}
        onClick={() =>
          void run(async () => {
            const row = task
              ? await authorized<Summary>('/tasks/' + task + '/auto-attempts/start', 'post')
              : await authorized<Summary>('/tests/start', 'post', {
                  course_id: course,
                  topic_id: topic,
                  test_type: kind,
                })
            navigate(route + row.id)
          })
        }
      >
        {kinds[kind]} · начать
      </button>
      {error}
    </>
  )
}

export function History({ course, diagnostic }: { course: string; diagnostic?: boolean }) {
  const [page, setPage] = useState(1)
  const query = useQuery({
    queryKey: ['history', course, page],
    queryFn: () =>
      authorized<{ data: Summary[]; pagination: { total_pages: number } }>(
        api + '?course_id=' + course + '&page_size=5&page=' + page,
      ),
  })
  return (
    <section className="sheet">
      <div className="line">
        <h2>Тестирование</h2>
        {diagnostic && <Start course={course} />}
      </div>
      {!query.data ? (
        <Pending query={query} />
      ) : (
        <>
          {!query.data.data.length && <p>Попыток пока нет.</p>}
          {query.data.data.map((a) => (
            <div className="line" key={a.id}>
              <div>
                {kinds[a.test_type]} № {a.attempt_number}
                <small>{new Date(a.started_at).toLocaleString('ru')}</small>
              </div>
              <Link to={route + a.id}>{states[a.status]} →</Link>
            </div>
          ))}
          {query.data.pagination.total_pages > 1 && (
            <div className="actions">
              <button disabled={page === 1} onClick={() => setPage(page - 1)}>
                Назад
              </button>
              <button disabled={page >= query.data.pagination.total_pages} onClick={() => setPage(page + 1)}>
                Далее
              </button>
            </div>
          )}
        </>
      )}
    </section>
  )
}

function Timer({ deadline, refresh }: { deadline: number; refresh: () => unknown }) {
  const [now, tick] = useState(Date.now)
  useEffect(() => {
    const timer = setInterval(() => tick(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  useEffect(() => {
    if (now > deadline) refresh()
  }, [now > deadline, deadline, refresh])
  const seconds = Math.max(0, Math.ceil((deadline - now) / 1000))
  return (
    <b>
      Осталось {Math.floor(seconds / 60)} мин {seconds % 60} с
    </b>
  )
}

export function TestPage() {
  const { attemptId } = useParams()
  const [index, show] = useState(0)
  const path = api + '/' + attemptId
  const client = useQueryClient()
  const queryKey = ['attempt', attemptId]
  const query = useQuery({
    queryKey,
    queryFn: async () => {
      const status = await authorized<Summary>(path + '/status')
      const deadline = status.deadline_at
        ? Date.now() + Date.parse(status.deadline_at) - Date.parse(status.server_time)
        : null
      const row =
        status.status === 'in_progress'
          ? await authorized<Detail>(path + '/resume', 'post')
          : await authorized<Detail>(path + (status.status === 'cancelled' ? '' : '/result'))
      return { row, deadline }
    },
  })
  const mutation = useMutation({
    mutationFn: async ({ url, ids }: { url: string; ids?: string[] }) => {
      if (ids) {
        await authorized(path + url, 'put', { selected_option_ids: ids })
        return
      }
      return authorized<Detail>(path + url, 'post')
    },
    onSuccess: (result, { url, ids }) => {
      client.setQueryData<typeof query.data>(queryKey, (old) => {
        if (!old || old.row.status !== 'in_progress') return old
        if (result)
          return { ...old, row: result.status === 'cancelled' ? { ...old.row, status: 'cancelled' } : result }
        return {
          ...old,
          row: {
            ...old.row,
            questions: old.row.questions.map((q) =>
              ids && url === '/answers/' + q.id ? { ...q, selected_option_ids: ids } : q,
            ),
          },
        }
      })
    },
    onError: async () => {
      await query.refetch()
    },
  })
  if (!query.data || query.isError) return <Pending query={query} />
  const { row, deadline } = query.data
  const open = row.status === 'in_progress'
  const exam = row.test_type === 'final'
  const answered = row.questions.filter((q) => q.selected_option_ids.length).length
  const busy = mutation.isPending
  const error = mutation.isError && <p role="alert">{failure(mutation.error)}</p>
  function update(url: string, ids?: string[]) {
    if (!busy) mutation.mutate({ url, ids })
  }
  return (
    <div>
      <div className="line">
        <Link to={'/student/courses/' + row.course_id + '/history'}>← К тестированию</Link>
        {row.topic_id && (
          <Link to={'/student/courses/' + row.course_id + '/topics/' + row.topic_id}>К теме →</Link>
        )}
      </div>
      <header className="heading">
        <h1>
          {kinds[row.test_type]} № {row.attempt_number}
        </h1>
        {open && deadline && <Timer deadline={deadline} refresh={query.refetch} />}
      </header>
      <section className="sheet" role="status">
        {open ? (
          busy ? (
            'Сохраняем…'
          ) : mutation.isSuccess ? (
            'Ответ сохранён'
          ) : (
            'Ответы сохраняются автоматически.'
          )
        ) : (
          <>
            <h2>
              {states[row.status]} {row.score_percent !== undefined && '· ' + row.score_percent + '%'}
            </h2>
            {row.correct_count !== undefined && (
              <p>
                Верных ответов {row.correct_count} из {row.questions.length}
              </p>
            )}
            {row.passed !== undefined && (
              <>
                <strong>{row.passed ? 'Экзамен сдан. Дисциплина завершена.' : 'Экзамен не сдан.'}</strong>
                <p>
                  Порог сдачи — {row.exam_threshold}%.{' '}
                  {row.passed
                    ? 'В дисциплине доступен режим повторения.'
                    : 'Вернитесь в дисциплину, чтобы проверить допуск к новой попытке.'}
                </p>
                <h2>Результаты по темам</h2>
                {row.topics?.map((t) => (
                  <div className="line" key={t.topic_id}>
                    <span>{t.title}</span>
                    <b>
                      {t.correct_count} из {t.total_questions}
                    </b>
                  </div>
                ))}
              </>
            )}
            {row.task_completed !== undefined && (
              <p>
                {row.task_completed
                  ? 'Задание зачтено'
                  : 'В этой попытке нет ответов. Прежний зачёт сохраняется.'}
              </p>
            )}
          </>
        )}
      </section>
      {error}
      {open && row.test_type === 'auto_test' && (
        <p>Для зачёта нужен хотя бы один ответ. Балл и выполнение задания учитываются отдельно.</p>
      )}
      {open && (
        <section className="sheet">
          <strong>
            Отвечено {answered} из {row.questions.length}
          </strong>
          <div className="actions">
            {row.questions.map((q, i) => (
              <button
                key={q.id}
                aria-current={index === i ? 'step' : undefined}
                className={index === i ? 'solid' : ''}
                onClick={() => show(i)}
              >
                {i + 1}
                {q.selected_option_ids.length ? ' ✓' : ''}
              </button>
            ))}
          </div>
        </section>
      )}
      {row.questions.map((q, i) => {
        if (open && i !== index) return null
        const ids = q.selected_option_ids
        const single = q.question_type === 'single_choice'
        return (
          <section className="sheet" key={q.id}>
            <small>
              Вопрос {i + 1} из {row.questions.length} · {single ? 'Один ответ' : 'Несколько ответов'}
            </small>
            <StudyText>{q.question_text}</StudyText>
            {q.options.map((o) => (
              <label className="tick" key={o.id}>
                <input
                  type={single ? 'radio' : 'checkbox'}
                  name={q.id}
                  checked={
                    busy && mutation.variables?.url === '/answers/' + q.id && mutation.variables.ids
                      ? mutation.variables.ids.includes(o.id)
                      : ids.includes(o.id)
                  }
                  disabled={!open || busy}
                  onChange={(e) =>
                    update(
                      '/answers/' + q.id,
                      e.target.checked ? (single ? [o.id] : [...ids, o.id]) : ids.filter((id) => id !== o.id),
                    )
                  }
                />
                <StudyText>{o.option_text}</StudyText>
                {q.correct_option_ids?.includes(o.id) && ' ✓ Верный вариант'}
              </label>
            ))}
            {open && ids.length > 0 && (
              <div>
                <button disabled={busy} onClick={() => update('/answers/' + q.id, [])}>
                  Снять выбор
                </button>
              </div>
            )}
            {q.is_correct !== undefined && (
              <div>
                <b>{q.is_correct ? 'Верно.' : 'Неверно.'}</b>
                {q.explanation && <StudyText>{q.explanation}</StudyText>}
              </div>
            )}
          </section>
        )
      })}
      {open && (
        <div className="actions">
          <button disabled={index === 0} onClick={() => show(index - 1)}>
            Назад
          </button>
          <button disabled={index === row.questions.length - 1} onClick={() => show(index + 1)}>
            Далее
          </button>
          <button
            className="solid"
            disabled={busy}
            onClick={() => {
              if (
                (!exam && answered === row.questions.length) ||
                window.confirm(
                  'Отвечено ' +
                    answered +
                    ' из ' +
                    row.questions.length +
                    '. Отправить ответы? Изменить ответы после отправки нельзя.',
                )
              )
                update('/submit')
            }}
          >
            Отправить ответы
          </button>
          {row.test_type !== 'diagnostic' && (
            <button
              className="danger"
              disabled={busy}
              onClick={() => {
                if (window.confirm('Отменить попытку без оценки?')) update('/cancel')
              }}
            >
              Отменить попытку
            </button>
          )}
        </div>
      )}
    </div>
  )
}
