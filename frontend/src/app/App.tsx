import { useEffect, useState } from 'react'
import { isAxiosError } from 'axios'
import { Access } from '../features/auth/Access'
import { Campus } from '../features/courses/Campus'
import { clearSession, message, restore, type Account } from '../features/auth/session'
import { apiClient } from '../shared/api/client'
import { HomePage } from '../pages/home/HomePage'
import '../features/auth/access.css'

const fromMail = ['/verify-email', '/set-password'].includes(location.pathname)
const link = fromMail ? new URLSearchParams(location.hash.slice(1)).get('token') || '' : ''
if (fromMail) history.replaceState(null, '', location.pathname)

let startup: Promise<Account | null> | undefined
function start() {
  startup ??= fromMail || location.pathname === '/register'
    ? apiClient.get('/auth/csrf').then(() => null)
    : restore().catch(e => {
      if (isAxiosError(e) && [401, 403].includes(e.response?.status ?? 0)) return null
      throw e
    })
  return startup
}

export function App() {
  const [user, setUser] = useState<Account | null>()
  const [failure, setFailure] = useState('')
  useEffect(() => {
    if (location.pathname === '/status') return
    let active = true
    start().then(u => { if (active) setUser(u) }).catch(e => { if (active) setFailure(message(e)) })
    return () => { active = false }
  }, [])

  if (location.pathname === '/status') return <HomePage />
  if (user) return <Campus user={user} leave={() => {
    clearSession()
    history.replaceState(null, '', '/')
    setUser(null)
  }} />
  if (user === null && !/^\/(student|teacher|admin)(\/|$)/.test(location.pathname) &&
    !['/', '/profile', '/notifications', '/login', '/register', '/verify-email', '/set-password'].includes(location.pathname))
    return <main className="access"><section className="access-panel"><h1>{location.pathname==='/403'?'403 · Нет доступа':'404 · Страница не найдена'}</h1><a href="/">Ко входу</a></section></main>
  return <main className="access">
    <div className="access-card">
      <aside className="identity">
        <a className="wordmark" href="/">
          <svg width="32" height="32" viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinejoin="round" aria-hidden="true">
            <path d="M3 6l13 6 13-6v18l-13 5-13-5zM16 12v17M9 3l7 3 7-3"/>
          </svg> AdaptiveLearn
        </a>
        <svg className="book" viewBox="0 0 400 320" fill="none" aria-hidden="true">
          <circle cx="200" cy="147" r="118" fill="#204b56" />
          <path d="M48 204L200 255L352 204V226L200 281L48 226Z" fill="#56c6aa" />
          <path d="M200 255L48 204V107L200 153L352 107V204Z" fill="#daf6ea" />
          <path d="M200 255Q148 196 70 185V67Q153 83 200 153Z" fill="white" />
          <path d="M200 255Q249 196 330 185V67Q247 83 200 153Z" fill="#a2e3cb" />
          <path d="M200 255Q215 190 290 147V42Q227 69 200 153Z" fill="#f3fffb" />
          <path d="M260 61v65l12-12 12 1V47Z" fill="#f4b864" />
          <path d="M132 45v30m-15-15h30m193-24v18m-9-9h18M29 151v18m-9-9h18" stroke="#90dbc6" strokeWidth="3" strokeLinecap="round" />
        </svg>
        <span>Система адаптивного обучения</span>
      </aside>
      {failure ? <section className="access-panel"><p role="alert">{failure}</p>
        <button onClick={() => { startup = undefined; setFailure(''); start().then(setUser).catch(e => setFailure(message(e))) }}>Повторить</button></section>
        : user === undefined ? <p className="access-panel" role="status">Проверяем сессию…</p>
        : <Access link={link} onLogin={setUser} />}
    </div>
  </main>
}
