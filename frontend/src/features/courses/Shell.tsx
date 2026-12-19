import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { publicPost, type Account } from '../auth/session'
import { useAction } from './shared'
import { InboxLink } from './Reports'
import { roleNames, routeError } from './navigation'

export function Missing({ user }: { user?: Account }) {
  const { pathname } = useLocation()
  const status = user ? routeError(pathname, user.role) : 404
  return (
    <section className="sheet">
      <h1>{status === 403 ? '403 · Нет доступа' : '404 · Страница не найдена'}</h1>
      <p>
        {status === 403
          ? 'Этот раздел недоступен для вашей роли.'
          : 'Проверьте адрес или вернитесь к своим дисциплинам.'}
      </p>
      <Link to="/">В кабинет →</Link>
    </section>
  )
}

export function Shell({ user, leave, children }: { user: Account; leave: () => void; children: ReactNode }) {
  const { pathname, search } = useLocation()
  const dialog = useRef<HTMLDialogElement>(null)
  const main = useRef<HTMLElement>(null)
  const [offline, setOffline] = useState(!navigator.onLine)
  const { busy, run, error } = useAction()
  const base = '/' + user.role
  const home = base + '/dashboard'
  useEffect(() => {
    dialog.current?.close()
    main.current?.focus({ preventScroll: true })
    window.scrollTo(0, 0)
  }, [pathname, search])
  useEffect(() => {
    const change = () => setOffline(!navigator.onLine)
    const wide = matchMedia('(min-width: 961px)')
    const close = () => dialog.current?.close()
    wide.addEventListener('change', close)
    window.addEventListener('online', change)
    window.addEventListener('offline', change)
    return () => {
      wide.removeEventListener('change', close)
      window.removeEventListener('online', change)
      window.removeEventListener('offline', change)
    }
  }, [])
  const menu = (
    <>
      <Link to={home} className="wordmark">
        <span>AL</span>AdaptiveLearn
      </Link>
      <nav aria-label="Основная навигация">
        <NavLink to={home}>Главная</NavLink>
        <NavLink to={base + '/courses'}>Дисциплины</NavLink>
        {user.role === 'student' && <NavLink to="/student/analytics">Аналитика</NavLink>}
        {user.role === 'admin' && (
          <>
            <NavLink to="/admin/users">Пользователи</NavLink>
            <NavLink to="/admin/teachers">Преподаватели</NavLink>
          </>
        )}
      </nav>
      <div className="who">
        <b>
          {user.first_name} {user.last_name}
        </b>
        <small>{roleNames[user.role]}</small>
      </div>
      {error}
      <button
        className="exit"
        disabled={busy}
        onClick={() =>
          run(async () => {
            await publicPost('/auth/logout')
            leave()
          })
        }
      >
        Выйти
      </button>
    </>
  )
  return (
    <div className="campus">
      <a className="skip" href="#workspace">
        К содержанию
      </a>
      <aside className="rail">{menu}</aside>
      <dialog
        id="drawer"
        aria-label="Навигация"
        ref={dialog}
        onClick={(e) => {
          if ((e.target as Element).closest('a')) dialog.current?.close()
        }}
      >
        <div className="rail">
          <button onClick={() => dialog.current?.close()}>Закрыть меню</button>
          {menu}
        </div>
      </dialog>
      <main id="workspace" ref={main} tabIndex={-1} className="workspace">
        <nav className="topline" aria-label="Кабинет">
          <button aria-controls="drawer" aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}>
            Меню
          </button>
          <Link className="crumb" to={home}>
            {roleNames[user.role]} / Главная
          </Link>
          <InboxLink />
          <NavLink to="/profile">Профиль</NavLink>
        </nav>
        {offline && <p role="alert">Нет подключения. Проверьте сеть перед сохранением.</p>}
        {children}
      </main>
    </div>
  )
}
