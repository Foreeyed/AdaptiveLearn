import { Link } from 'react-router-dom'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { authorized } from '../auth/session'
import { collect } from './api'
import { Pending, useAction } from './shared'

const statuses = { submitted: 'На проверке', revision_requested: 'На доработке', completed: 'Выполнено' }
type Version = {
  id: string
  student_id: string
  student_name: string
  task_title: string
  status: keyof typeof statuses
  submission_number: number
  text_answer: string | null
  submitted_at: string
  reviews: { score: string | null; comment: string }[]
}

function Answer({ row }: { row: Version }) {
  return (
    <div className="work-answer">
      <small>
        Версия {row.submission_number} · {new Date(row.submitted_at).toLocaleString('ru-RU')} ·{' '}
        {statuses[row.status]}
      </small>
      {row.text_answer && <p>{row.text_answer}</p>}
      {row.reviews.map((r, i) => (
        <blockquote key={i}>
          {r.score !== null && (
            <strong>
              Оценка {r.score} из 100
              <br />
            </strong>
          )}
          {r.comment}
        </blockquote>
      ))}
    </div>
  )
}

export function Submit({ id, self }: { id: string; self: boolean }) {
  const path = '/tasks/' + id + '/submissions'
  const query = useQuery({ queryKey: [path, 'me'], queryFn: () => collect<Version>(path + '/me') })
  const { busy, run, error } = useAction()
  if (!query.data) return <Pending query={query} />
  const [last, ...history] = query.data
  return (
    <>
      {last && <Answer row={last} />}
      {history.length > 0 && (
        <details>
          <summary>Предыдущие версии</summary>
          {history.map((row) => (
            <Answer row={row} key={row.id} />
          ))}
        </details>
      )}
      {self
        ? !last && (
            <button
              disabled={busy}
              onClick={() =>
                run(() => authorized(path, 'post', { submission_data: { v: 1, completed: true } }))
              }
            >
              Я выполнил задание
            </button>
          )
        : (!last || last.status === 'revision_requested') && (
            <form
              onSubmit={(e) => {
                e.preventDefault()
                const text_answer = new FormData(e.currentTarget).get('answer')
                void run(() =>
                  authorized(last ? '/submissions/' + last.id + '/resubmit' : path, 'post', { text_answer }),
                )
              }}
            >
              <label>
                {last ? 'Исправленный ответ' : 'Ваш ответ'}
                <textarea
                  key={last?.id}
                  name="answer"
                  required
                  rows={5}
                  maxLength={50000}
                  defaultValue={last?.text_answer ?? ''}
                />
              </label>
              <button className="solid" disabled={busy}>
                Отправить на проверку
              </button>
            </form>
          )}
      {error}
    </>
  )
}

function Decision({ id }: { id: string }) {
  const { busy, run, error } = useAction()
  const [accept, setAccept] = useState(false)
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        const f = new FormData(e.currentTarget)
        void run(() =>
          authorized('/submissions/' + id + '/review', 'post', {
            comment: f.get('comment'),
            ...(accept
              ? { review_status: 'accepted', score: f.get('score') }
              : { review_status: 'revision_requested' }),
          }),
        )
      }}
    >
      <label>
        Комментарий
        <textarea name="comment" rows={3} maxLength={5000} required />
      </label>
      <label>
        Решение
        <select value={accept ? 'yes' : 'no'} onChange={(e) => setAccept(e.target.value === 'yes')}>
          <option value="no">На доработку</option>
          <option value="yes">Принять</option>
        </select>
      </label>
      {accept && (
        <label>
          Оценка из 100
          <input type="number" step="0.01" min="0" max="100" required name="score" />
        </label>
      )}
      <button className="solid" disabled={busy}>
        Сохранить решение
      </button>
      {error}
    </form>
  )
}

export function Reviews({ path, active }: { path: string; active: boolean }) {
  const [all, setAll] = useState(false)
  const [page, setPage] = useState(1)
  const query = useQuery({
    queryKey: [path, 'reviews', page, all],
    queryFn: () =>
      authorized<{ data: Version[]; pagination: { total_pages: number } }>(
        path + '/submissions?page=' + page + '&page_size=20' + (all ? '' : '&status=submitted'),
      ),
  })
  const result = query.data
  return (
    <section className="sheet">
      <div className="line">
        <h2>Работы студентов</h2>
        <label className="tick">
          <input
            type="checkbox"
            checked={all}
            onChange={() => {
              setAll(!all)
              setPage(1)
            }}
          />
          Вся история
        </label>
      </div>
      {!result ? (
        <Pending query={query} />
      ) : (
        <>
          {!result.data.length && <p>{all ? 'Работ пока нет.' : 'Нет работ для проверки.'}</p>}
          {result.data.map((row) => (
            <details key={row.id}>
              <summary>
                {row.student_name} · {row.task_title} · {statuses[row.status]}
              </summary>
              <Answer row={row} />
              {active && <Link to={'/teacher' + path + '/students/' + row.student_id}>План студента →</Link>}
              {active && row.status === 'submitted' && <Decision id={row.id} />}
            </details>
          ))}
          <div className="actions">
            {page > 1 && <button onClick={() => setPage(page - 1)}>Назад</button>}
            {page < result.pagination.total_pages && <button onClick={() => setPage(page + 1)}>Далее</button>}
          </div>
        </>
      )}
    </section>
  )
}
