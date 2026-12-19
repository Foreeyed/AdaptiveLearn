import { useState, type FormEvent } from 'react'
import { isAxiosError } from 'axios'
import { authorized, message, publicPost, type Account } from './session'
import { Names, Password } from './Access'

const roles = { student: 'Студент', teacher: 'Преподаватель', admin: 'Администратор' }
interface Device { id: string; created_at: string; user_agent: string | null; is_current: boolean }
interface Devices { data: Device[]; pagination: { page: number; total_pages: number } }

export function Profile({ user, leave, manage }: { manage?: boolean; user: Account; leave: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [sessions, setSessions] = useState<Devices>()
  const [id, setId] = useState(() => new URLSearchParams(location.search).get('id') ?? '')
  const [action, setAction] = useState('resend-invitation')

  async function run(task: () => Promise<void>) {
    if (busy) return
    setBusy(true)
    setError('')
    setNotice('')
    try { await task() }
    catch (e) {
      if (isAxiosError(e) && e.response?.status === 401) leave()
      else setError(message(e))
    } finally { setBusy(false) }
  }
  async function load(page = 1) {
    setSessions(await authorized<Devices>('/users/me/sessions?page=' + page))
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = e.currentTarget
    const values = Object.fromEntries(new FormData(form))
    void run(async () => {
      if (form.name === 'password') {
        await authorized('/users/me/password', 'patch', values)
        leave()
      } else if (form.name === 'invite') {
        const account = await authorized<Account>('/admin/users', 'post', { ...values, role: 'teacher' })
        setId(account.id)
        setNotice('Преподаватель добавлен. ID ' + account.id)
        form.reset()
      } else {
        const url = '/admin/users/' + encodeURIComponent(id.trim()) + '/' + action
        if (action !== 'resend-invitation' && !confirm('Применить изменение к аккаунту ' + id + '?')) return
        const result = await authorized<Account | undefined>(url, action === 'role' ? 'patch' : 'post', action === 'role' ? values : undefined)
        setNotice(result ? [result.email, roles[result.role], result.status === 'blocked' ? 'Заблокирован' : 'Активен'].join(' · ') : 'Запрос на приглашение принят.')
      }
    })
  }
  return <section className="access-panel profile">
    {manage ? <h1>Пользователи</h1> : <><p>{roles[user.role]}</p>
    <h1>{user.first_name} {user.last_name}</h1>
    <p>{user.email}</p></>}
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <fieldset disabled={busy}>
      {!manage && <><details onToggle={e => { if (e.currentTarget.open) void run(() => load()) }}>
        <summary>Активные сессии</summary>
        {sessions?.data.map(row => <div key={row.id} className="device">
          <strong>{row.is_current ? 'Текущая сессия' : 'Другое устройство'}</strong>
          <small>{row.user_agent || 'Неизвестный браузер'} · {new Date(row.created_at).toLocaleString('ru')}</small>
          <button onClick={() => run(async () => {
            await authorized('/users/me/sessions/' + row.id, 'delete')
            if (row.is_current) leave()
            else await load()
          })}>Завершить</button>
        </div>)}
        {sessions && sessions.pagination.page > 1 && <button onClick={() => run(() => load(sessions.pagination.page - 1))}>Назад</button>}
        {sessions && sessions.pagination.page < sessions.pagination.total_pages && <button onClick={() => run(() => load(sessions.pagination.page + 1))}>Далее</button>}
        <button onClick={() => run(async () => { await authorized('/auth/logout-all', 'post'); leave() })}>Выйти на всех устройствах</button>
      </details>
      <details>
        <summary>Сменить пароль</summary>
        <form name="password" onSubmit={submit}>
          <Password name="current_password" label="Текущий пароль" />
          <Password name="new_password" label="Новый пароль" />
          <button className="primary">Сменить пароль и выйти</button>
        </form>
      </details>
      </>}
      {manage && user.role === 'admin' && <>
        <details>
          <summary>Пригласить преподавателя</summary>
          <form name="invite" onSubmit={submit}>
            <Names />
            <label>Электронная почта<input type="email" name="email" required /></label>
            <button className="primary">Пригласить</button>
          </form>
        </details>
        <details open={!!id}>
          <summary>Управление доступом</summary>
          <form name="manage" onSubmit={submit}>
            <label>ID пользователя<input required value={id} onChange={e => setId(e.target.value)} pattern="[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}" /></label>
            <label>Действие<select value={action} onChange={e => setAction(e.target.value)}>
              <option value="resend-invitation">Повторить приглашение</option>
              <option value="block">Заблокировать</option><option value="unblock">Разблокировать</option>
              <option value="role">Изменить роль</option>
            </select></label>
            {action === 'role' && <label>Новая роль<select name="role">{Object.entries(roles).map(([v, r]) => <option key={v} value={v}>{r}</option>)}</select></label>}
            <button className="primary">Применить</button>
          </form>
        </details>
      </>}
      {!manage && <button className="primary" onClick={() => run(async () => { await publicPost('/auth/logout'); leave() })}>{busy ? 'Подождите…' : 'Выйти'}</button>}
    </fieldset>
  </section>
}
