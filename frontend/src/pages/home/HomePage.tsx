import { useSystemStatus } from '../../features/system-status/useSystemStatus'

const stack = [
  {
    title: 'Backend',
    value: 'Python 3.12 · FastAPI',
    note: 'REST API под /api/v1',
  },
  {
    title: 'Frontend',
    value: 'React · TypeScript · Vite',
    note: 'Единый origin через Nginx',
  },
  {
    title: 'Database',
    value: 'PostgreSQL 16',
    note: 'Внутренняя сеть Docker',
  },
  {
    title: 'Infrastructure',
    value: 'Docker Compose · Nginx',
    note: 'Healthchecks сервисов',
  },
]

function StatusPanel() {
  const status = useSystemStatus()
  const checked = status.state === 'online' || status.state === 'unavailable'

  return (
    <section className="status-card" aria-live="polite">
      <div className="status-card__header">
        <h2>Состояние системы</h2>
        {status.state === 'loading' && <span className="pill pill--pending">Проверка</span>}
        {status.state === 'online' && <span className="pill pill--ok">Онлайн</span>}
        {status.state === 'unavailable' && <span className="pill pill--pending">Не готово</span>}
        {status.state === 'offline' && <span className="pill pill--error">Недоступно</span>}
      </div>

      {status.state === 'loading' && (
        <p className="status-card__text">Проверяем соединение с API…</p>
      )}

      {checked && (
        <>
          <p className="status-card__text">
            API отвечает. {status.state === 'online' ? 'База данных доступна.' : 'База данных недоступна.'}
          </p>
          <dl className="status-list">
            <div>
              <dt>Сервис</dt>
              <dd>{status.data.service}</dd>
            </div>
            <div>
              <dt>Версия</dt>
              <dd>{status.data.version}</dd>
            </div>
            <div>
              <dt>Окружение</dt>
              <dd>{status.data.environment}</dd>
            </div>
            <div>
              <dt>Endpoint</dt>
              <dd>
                <code>GET /api/v1/ready</code>
              </dd>
            </div>
          </dl>
        </>
      )}

      {status.state === 'offline' && (
        <>
          <p className="status-card__text status-card__text--error">{status.message}</p>
          <p className="status-card__hint">
            Запустите <code>docker compose up --build -d</code> и обновите страницу.
          </p>
        </>
      )}

      {checked && status.showDocs && (
        <a className="status-card__link" href="/api/v1/docs">
          Открыть Swagger UI →
        </a>
      )}
    </section>
  )
}

export function HomePage() {
  return (
    <div className="page">
      <header className="site-header">
        <a className="brand" href="/" aria-label="AdaptiveLearn — на главную">
          <span className="brand__mark">AL</span>
          <span className="brand__name">AdaptiveLearn</span>
        </a>
        <span className="stage-badge">Состояние сервисов</span>
      </header>

      <main className="hero">
        <div className="hero__content">
          <p className="eyebrow">Система адаптивного обучения</p>
          <h1>
            Персональная траектория обучения,
            <br />
            которая подстраивается под студента
          </h1>
          <p className="lead">
            На главной странице доступны вход и регистрация. Учебные материалы,
            тестирование и аналитика появятся на следующих этапах.
          </p>

          <div className="stack-grid">
            {stack.map((item) => (
              <article className="stack-card" key={item.title}>
                <p className="stack-card__title">{item.title}</p>
                <p className="stack-card__value">{item.value}</p>
                <p className="stack-card__note">{item.note}</p>
              </article>
            ))}
          </div>
        </div>

        <StatusPanel />
      </main>

      <footer className="site-footer">
        <span>AdaptiveLearn · MVP</span>
        <span>Документация проекта — в каталоге adaptive_learning_claude_docs/</span>
      </footer>
    </div>
  )
}
