import Trajectory from './Trajectory'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { authorized } from '../auth/session'
import { collect, labels, type Course, type Invite, type Member } from './api'
import { Pending, useAction } from './shared'

export function Students({ path, writable, active }: { path: string; writable: boolean; active: boolean }) {
  const [selected, select] = useState('')
  const url = path + '/students'
  const list = useQuery({ queryKey: ['students', path], queryFn: () => collect<Member>(url) })
  const { busy, run, error } = useAction()
  if (list.isError || !list.data) return <Pending query={list} />
  return (
    <section className="sheet">
      <h2>Студенты</h2>
      {!list.data.length && <p>Никто ещё не подключился.</p>}
      {error}
      {list.data.map((student) => {
        const allow = student.status === 'revoked' && !student.self_left && !student.rejoin_allowed_at
        return (
          <div key={student.id} className="line">
            <div>
              <b>
                {student.first_name} {student.last_name}
              </b>
              <small>{student.email}</small>
              <small>
                {student.status === 'active'
                  ? 'Подключён'
                  : student.self_left
                    ? 'Вышел'
                    : allow
                      ? 'Доступ отозван'
                      : 'Возврат разрешён'}
              </small>
            </div>
            {active && student.status === 'active' && (
              <button onClick={() => select(selected === student.id ? '' : student.id)}>План студента</button>
            )}
            {writable && (
              <button
                disabled={busy}
                onClick={() => {
                  const endpoint = url + '/' + student.student_id
                  if (allow)
                    void run(() => authorized(endpoint + '/status', 'patch', { status: 'rejoin_allowed' }))
                  else if (confirm('Закрыть доступ для ' + student.email + '?'))
                    void run(() => authorized(endpoint, 'delete'))
                }}
              >
                {allow ? 'Разрешить возврат' : 'Отозвать доступ'}
              </button>
            )}
            {active && student.status === 'active' && selected === student.id && (
              <Trajectory path={path} student={student.student_id} />
            )}
          </div>
        )
      })}
    </section>
  )
}

export function Invitations({ path, active }: { path: string; active: boolean }) {
  const url = path + '/invitation-codes'
  const list = useQuery({ queryKey: ['codes', path], queryFn: () => collect<Invite>(url) })
  const [code, setCode] = useState('')
  const [replace, setReplace] = useState('')
  const { busy, run, error } = useAction()
  return (
    <>
      {active ? (
        <form
          className="sheet"
          onSubmit={(e) => {
            e.preventDefault()
            const fields = new FormData(e.currentTarget)
            const endpoint = replace ? url + '/' + replace + '/regenerate' : url
            void run(async () => {
              const issued = await authorized<{ code: string }>(endpoint, 'post', {
                expires_at: new Date(String(fields.get('expires_at'))).toISOString(),
                max_uses: Number(fields.get('max_uses')),
              })
              setCode(issued.code)
              setReplace('')
            })
          }}
        >
          <h2>{replace ? 'Замена кода' : 'Новый код'}</h2>
          <div className="pair">
            <label>
              Действует до
              <input name="expires_at" type="datetime-local" required />
            </label>
            <label>
              Число подключений
              <input name="max_uses" type="number" defaultValue={30} min={1} max={2147483647} required />
            </label>
          </div>
          <div className="actions">
            <button className="solid" disabled={busy}>
              {replace ? 'Заменить код' : 'Создать код'}
            </button>
            {replace && (
              <button type="button" onClick={() => setReplace('')}>
                Отмена
              </button>
            )}
          </div>
          {code && (
            <div className="issued" role="status">
              <b>{code}</b>
              <small>Сохраните код сейчас. Позже он будет недоступен.</small>
              <button type="button" onClick={() => setCode('')}>
                Скрыть
              </button>
            </div>
          )}
        </form>
      ) : (
        <p>Новые коды доступны в активной дисциплине.</p>
      )}
      {error}
      <section className="sheet">
        <h2>Выданные коды</h2>
        {list.isError || !list.data ? (
          <Pending query={list} />
        ) : !list.data.length ? (
          <p>Пока нет кодов.</p>
        ) : (
          list.data.map((row) => (
            <div className="line" key={row.id}>
              <div>
                <b>
                  {!row.is_active
                    ? 'Закрыт'
                    : new Date(row.expires_at).getTime() <= Date.now()
                      ? 'Истёк'
                      : row.max_uses === row.uses_count
                        ? 'Исчерпан'
                        : 'Действует'}
                </b>
                <small>
                  До {new Date(row.expires_at).toLocaleString('ru')} · {row.uses_count} из {row.max_uses}
                </small>
              </div>
              {active && row.is_active && (
                <div className="actions">
                  <button
                    disabled={busy}
                    onClick={() => {
                      setReplace(row.id)
                      setCode('')
                      window.scrollTo(0, 0)
                    }}
                  >
                    Заменить
                  </button>
                  <button
                    disabled={busy}
                    onClick={() =>
                      run(async () => {
                        await authorized(url + '/' + row.id, 'patch', { is_active: false })
                        setCode('')
                        setReplace('')
                      })
                    }
                  >
                    Закрыть
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </section>
    </>
  )
}

type Teacher = { id: string; first_name: string; last_name: string; email: string }

export function Transfers() {
  const catalog = useQuery({ queryKey: ['admin-courses'], queryFn: () => collect<Course>('/admin/courses') })
  const staff = useQuery({ queryKey: ['teachers'], queryFn: () => collect<Teacher>('/admin/teachers') })
  const { run, busy, error } = useAction()
  if (catalog.isError || !catalog.data) return <Pending query={catalog} />
  if (staff.isError || !staff.data) return <Pending query={staff} />
  const people = staff.data
  return (
    <>
      <header className="heading">
        <h1>Дисциплины</h1>
      </header>
      {error}
      {!catalog.data.length && <p>Преподаватели ещё не создали дисциплины.</p>}
      {catalog.data.map((course) => (
        <section key={course.id} className="sheet">
          <div className="line">
            <h2>{course.title}</h2>
            <span className={'chip ' + course.status}>{labels[course.status]}</span>
          </div>
          <p>Владелец · {people.find((t) => t.id === course.teacher_id)?.email ?? course.teacher_id}</p>
          {course.status !== 'archived' && (
            <form
              key={course.teacher_id}
              className="join"
              onSubmit={(e) => {
                e.preventDefault()
                const teacher_id = new FormData(e.currentTarget).get('teacher_id')
                if (confirm('Передать дисциплину? Прежние коды подключения будут закрыты.')) {
                  void run(() =>
                    authorized('/admin/courses/' + course.id + '/transfer', 'post', { teacher_id }),
                  )
                }
              }}
            >
              <label>
                Новый преподаватель
                <select name="teacher_id" required defaultValue="">
                  <option value="">Выберите преподавателя</option>
                  {people
                    .filter((t) => t.id !== course.teacher_id)
                    .map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.first_name} {t.last_name} · {t.email}
                      </option>
                    ))}
                </select>
              </label>
              <button disabled={busy} className="solid">
                Передать
              </button>
            </form>
          )}
        </section>
      ))}
    </>
  )
}
