import { Start } from './Tests'
import { lazy, Suspense, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { authorized } from '../auth/session'
import { collect, moved, type Topic } from './api'
import { Pending, TitleFields, useAction } from './shared'

const Learning = lazy(() => import('./Learning'))

function TopicForm({ path, topic, close }: { path: string; topic?: Topic; close: () => void }) {
  const { busy, run, error } = useAction()
  return (
    <form
      className="sheet"
      onSubmit={(e) => {
        e.preventDefault()
        const values = new FormData(e.currentTarget)
        void run(async () => {
          await authorized(topic ? '/topics/' + topic.id : path + '/topics', topic ? 'patch' : 'post', {
            ...Object.fromEntries(values),
            is_required: values.has('is_required'),
          })
          close()
        })
      }}
    >
      <TitleFields value={topic} />
      <label className="tick">
        <input name="is_required" type="checkbox" defaultChecked={topic?.is_required ?? true} />
        Обязательная тема
      </label>
      {error}
      <div className="actions">
        <button className="solid" disabled={busy}>
          Сохранить
        </button>
        <button type="button" onClick={close}>
          Отмена
        </button>
      </div>
    </form>
  )
}

function Dependencies({ topic, topics, editable }: { topic: Topic; topics: Topic[]; editable: boolean }) {
  const path = '/topics/' + topic.id + '/prerequisites'
  const deps = useQuery({
    queryKey: ['requires', topic.id],
    queryFn: () => authorized<{ topic_ids: string[] }>(path),
  })
  const { busy, run, error } = useAction()
  const [saved, setSaved] = useState(false)
  if (deps.isError || !deps.data) return <Pending query={deps} />
  const current = deps.data.topic_ids
  const choices = topics.filter((row) => row.id !== topic.id)
  return editable && choices.length ? (
    <form
      onChange={() => setSaved(false)}
      key={current.join()}
      onSubmit={(e) => {
        e.preventDefault()
        const topic_ids = new FormData(e.currentTarget).getAll('topic')
        void run(async () => {
          await authorized(path, 'put', { topic_ids })
          setSaved(true)
        })
      }}
    >
      <strong>Что нужно освоить до этой темы</strong>
      {choices.map((row) => (
        <label className="tick" key={row.id}>
          <input type="checkbox" value={row.id} name="topic" defaultChecked={current.includes(row.id)} />
          {row.title}
        </label>
      ))}
      {error}
      <button disabled={busy}>Сохранить зависимости</button>
      {saved && <small role="status">Зависимости сохранены</small>}
    </form>
  ) : (
    <p>
      {current.length
        ? 'Сначала освойте ' +
          choices
            .filter((t) => current.includes(t.id))
            .map((t) => t.title)
            .join(', ')
        : 'Нет предварительных условий'}
    </p>
  )
}

export function Curriculum({
  path,
  editable,
  teacher,
  initialTopic,
}: {
  initialTopic?: string
  teacher: boolean
  path: string
  editable: boolean
}) {
  const list = useQuery({ queryKey: ['topics', path], queryFn: () => collect<Topic>(path + '/topics') })
  const [editing, edit] = useState('')
  const [expanded, expand] = useState(initialTopic ?? '')
  const { busy, run, error } = useAction()
  if (list.isError || !list.data) return <Pending query={list} />
  const items = list.data
  if (initialTopic && !items.some((t) => t.id === initialTopic))
    return <p role="alert">404 · Тема не найдена в программе.</p>
  function move(index: number, step: number) {
    void run(() => authorized(path + '/topics/reorder', 'patch', { topic_ids: moved(items, index, step) }))
  }
  return (
    <section className="sheet">
      <div className="line">
        <h2>Темы</h2>
        {editable && (
          <button className="solid" onClick={() => edit('new')}>
            + Добавить тему
          </button>
        )}
      </div>
      {editing === 'new' && editable && <TopicForm path={path} close={() => edit('')} />}
      {error}
      {!items.length && !editing && <p>Пока нет тем.</p>}
      {items.map((item, i) => (
        <article key={item.id} className="topic">
          <div className="line">
            <button
              className="topic-label"
              aria-expanded={expanded === item.id}
              onClick={() => expand(expanded === item.id ? '' : item.id)}
            >
              <span>{i + 1}</span>
              <b>
                {item.title}
                <small>{item.is_required ? 'Обязательная' : 'По выбору'}</small>
              </b>
            </button>
            {editable && (
              <div className="actions">
                <button
                  aria-label={'Выше · ' + item.title}
                  disabled={busy || i === 0}
                  onClick={() => move(i, -1)}
                >
                  ↑
                </button>
                <button
                  aria-label={'Ниже · ' + item.title}
                  disabled={busy || i === items.length - 1}
                  onClick={() => move(i, 1)}
                >
                  ↓
                </button>
              </div>
            )}
          </div>
          {expanded === item.id && (
            <div className="expanded">
              {item.description && <p>{item.description}</p>}
              {editable && (
                <div className="actions">
                  <button onClick={() => edit(item.id)}>Изменить</button>
                  <button
                    disabled={busy}
                    className="danger"
                    onClick={() => {
                      if (confirm('Перенести тему в архив?'))
                        void run(() => authorized('/topics/' + item.id + '/archive', 'post'))
                    }}
                  >
                    В архив
                  </button>
                </div>
              )}
              {editable && editing === item.id && (
                <TopicForm path={path} topic={item} close={() => edit('')} />
              )}
              {!teacher && <Start topic={item.id} course={path.split('/').pop()} />}
              <Dependencies topic={item} topics={items} editable={editable} />
              <Suspense fallback={<p role="status">Загружаем…</p>}>
                <Learning key={item.id} id={item.id} teacher={teacher} editable={editable} />
              </Suspense>
            </div>
          )}
        </article>
      ))}
    </section>
  )
}
