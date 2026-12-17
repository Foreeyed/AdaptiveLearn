import { useState, type FormEvent } from 'react'
import { login, message, publicPost, type Account } from './session'

const titles = {
  login: 'Вход в систему', register: 'Регистрация студента', resend: 'Подтверждение почты',
  forgot: 'Восстановление пароля', code: 'Введите код', reset: 'Новый пароль',
  verify: 'Подтверждение адреса', setup: 'Пароль преподавателя',
}
type Screen = keyof typeof titles
const action = {
  login: 'Войти', register: 'Зарегистрироваться', resend: 'Отправить письмо',
  forgot: 'Получить код', code: 'Проверить код', reset: 'Сохранить пароль',
  verify: 'Подтвердить адрес', setup: 'Установить пароль',
}

export function Password({ name, label }: { name: string; label: string }) {
  const [visible, setVisible] = useState(false)
  const fresh = name === 'new_password'
  return <label>{label}
    <span className="secret">
      <input name={name} type={visible ? 'text' : 'password'} required autoComplete={fresh ? 'new-password' : 'current-password'} />
      <button type="button" aria-label={visible ? 'Скрыть пароль' : 'Показать пароль'} onClick={() => setVisible(!visible)}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
          <path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/><circle cx="12" cy="12" r="3.2"/>
          {visible && <path d="M3 3L21 21"/>}
        </svg>
      </button>
    </span>
    {fresh && <small>От 15 до 128 символов. Можно использовать пробелы.</small>}
  </label>
}

export function Names() {
  return <div className="two-fields">
    <label>Имя<input name="first_name" autoComplete="given-name" maxLength={100} required /></label>
    <label>Фамилия<input name="last_name" autoComplete="family-name" maxLength={100} required /></label>
  </div>
}

export function Access({ onLogin, link }: { onLogin: (user: Account) => void; link: string }) {
  const [screen, setScreen] = useState<Screen>(location.pathname === '/verify-email' ? 'verify' :
    location.pathname === '/set-password' ? 'setup' : location.pathname === '/register' ? 'register' : 'login')
  const [email, setEmail] = useState('')
  const [proof, setProof] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  function go(next: Screen, info = '') {
    setScreen(next)
    setError('')
    setNotice(info)
    if (next !== 'reset') setProof('')
    history.replaceState(null, '', next === 'register' ? '/register' : '/')
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const values = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    setNotice('')
    try {
      switch (screen) {
        case 'login': onLogin(await login(values)); break
        case 'register':
        case 'resend': {
          const path = screen === 'register' ? 'register' : 'resend-verification'
          const { new_password, ...fields } = values
          await publicPost('/auth/' + path, screen === 'register' ? { ...fields, password: new_password } : fields)
          go('login', 'Если подтверждение доступно, письмо придёт на вашу почту. Проверьте также папку «Спам».')
          break
        }
        case 'forgot':
          await publicPost('/auth/password/forgot', { email })
          go('code', 'Если адрес зарегистрирован, код придёт на почту. Он действует 10 минут.')
          break
        case 'code': {
          const result = await publicPost<{ reset_token: string }>('/auth/password/verify', { email, code: values.code })
          setProof(result.reset_token)
          go('reset')
          break
        }
        case 'reset':
          await publicPost('/auth/password/reset', { reset_token: proof, ...values })
          go('login', 'Пароль изменён. Войдите снова.')
          break
        case 'verify':
        case 'setup':
          await publicPost(screen === 'verify' ? '/auth/verify-email' : '/auth/set-password', { token: link, ...values })
          go('login', 'Адрес подтверждён. Теперь можно войти.')
      }
    } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  return <section className="access-panel">
    <h1>{titles[screen]}</h1>
    {screen === 'login' && <p>Введите данные своего аккаунта AdaptiveLearn.</p>}
    {screen === 'verify' && <p>Подтвердите адрес, чтобы открыть доступ к обучению.</p>}
    {notice && <p role="status">{notice}</p>}
    <form key={screen} onSubmit={submit}>
      {screen === 'register' && <Names />}
      {['login', 'register', 'resend', 'forgot'].includes(screen) &&
        <label>Электронная почта<input type="email" name="email" autoComplete="email" required placeholder="name@example.com" value={email} onChange={e => setEmail(e.target.value)} /></label>}
      {screen === 'login' && <>
        <Password name="password" label="Пароль" />
        <button type="button" className="forgot" disabled={busy} onClick={() => go('forgot')}>Забыли пароль?</button>
      </>}
      {['register', 'setup', 'reset'].includes(screen) && <Password name="new_password" label="Новый пароль" />}
      {screen === 'code' && <label>Код из письма<input name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required /></label>}
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? 'Подождите…' : action[screen]}</button>
    </form>
    {screen === 'login' ? <>
      <div className="alternative">Впервые здесь? <button disabled={busy} onClick={() => go('register')}>Создать аккаунт</button></div>
      {(error || notice) && <button disabled={busy} onClick={() => go('resend')}>Повторно отправить письмо</button>}
    </> : <div className="alternative">
      {screen === 'code' && <button disabled={busy} onClick={() => go('forgot')}>Запросить новый код</button>}
      <button disabled={busy} onClick={() => go('login')}>Вернуться ко входу</button>
    </div>}
  </section>
}
