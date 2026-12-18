import { Start } from './Tests'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import Markdown from 'react-markdown'
import { isAxiosError } from 'axios'
import { authorized } from '../auth/session'
import { collect, moved } from './api'
import { Pending, useAction } from './shared'
import { Submit } from './Work'
import './learning.css'

const kinds = { self_assessment: 'Самопроверка', text_answer: 'Текстовый ответ', auto_test: 'Автотест' }
const tiers = { core: 'Основной', basic: 'Базовый', practice: 'Практика', extended: 'Расширенный' }
type Base = { id: string; title: string; tier: keyof typeof tiers }
type Material = Base & { content: string; links: { id: string; title: string; url: string }[] }
type Task = Base & {
  description: string
  task_type: keyof typeof kinds
  config: null | {
    single_choice_count: number
    multiple_choice_count: number
    time_limit_minutes: number | null
  }
}
type Entry = Task | Material

function Editor({ base, task, row, close }: { base: string; task: boolean; row?: Entry; close: () => void }) {
  const { busy, run, error } = useAction()
  const current = row && 'task_type' in row ? row : undefined
  const [kind, setKind] = useState(current?.task_type ?? 'self_assessment')
  const config = current?.config
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        const f = new FormData(e.currentTarget)
        const payload = {
          title: f.get('title'),
          tier: f.get('tier'),
          ...(task
            ? {
                task_type: kind,
                description: f.get('body'),
                ...(kind === 'auto_test'
                  ? {
                      config: {
                        single_choice_count: Number(f.get('single')),
                        multiple_choice_count: Number(f.get('multi')),
                        time_limit_minutes: f.get('minutes') ? Number(f.get('minutes')) : null,
                      },
                    }
                  : {}),
              }
            : { content: f.get('body') }),
        }
        void run(async () => {
          await authorized(base, row ? 'patch' : 'post', payload)
          close()
        })
      }}
    >
      <div className="pair">
        <label>
          Название
          <input name="title" defaultValue={row?.title} maxLength={200} required />
        </label>
        <label>
          Уровень
          <select name="tier" defaultValue={row?.tier}>
            {Object.entries(tiers).map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        {task ? 'Условие задания' : 'Текст материала'}
        <textarea
          rows={7}
          name="body"
          defaultValue={row && ('content' in row ? row.content : row.description)}
          required
          maxLength={50000}
        />
        <small>Markdown без HTML и изображений. Ссылки только по HTTP или HTTPS.</small>
      </label>
      {task && (
        <label>
          Вид задания
          <select
            value={kind}
            disabled={!!config}
            onChange={(e) => setKind(e.target.value as Task['task_type'])}
          >
            {Object.entries(kinds).map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
        </label>
      )}
      {task && kind === 'auto_test' && (
        <>
          <div className="pair">
            <label>
              Вопросов с одним ответом
              <input
                type="number"
                min={0}
                required
                name="single"
                defaultValue={config?.single_choice_count ?? 1}
              />
            </label>
            <label>
              С несколькими ответами
              <input
                type="number"
                min={0}
                required
                name="multi"
                defaultValue={config?.multiple_choice_count ?? 0}
              />
            </label>
          </div>
          <label>
            Лимит минут (необязательно)
            <input name="minutes" type="number" min={1} defaultValue={config?.time_limit_minutes ?? ''} />
          </label>
        </>
      )}
      <div className="actions">
        <button className="solid" disabled={busy}>
          Сохранить
        </button>
        <button type="button" onClick={close}>
          Отмена
        </button>
      </div>
      {error}
    </form>
  )
}

function Reading({ base }: { base: string }) {
  const path = base + '/progress'
  const query = useQuery({ queryKey: [path], queryFn: () => authorized<{ is_completed: boolean }>(path) })
  const { busy, run, error } = useAction()
  if (!query.data) return <Pending query={query} />
  return (
    <>
      <label className="tick">
        <input
          type="checkbox"
          checked={query.data.is_completed}
          disabled={busy}
          onChange={(e) => {
            const is_completed = e.target.checked
            void run(() => authorized(path, 'put', { is_completed }))
          }}
        />
        Прочитано
      </label>
      {error}
    </>
  )
}

function Links({ row, editable, base }: { row: Material; editable: boolean; base: string }) {
  const { busy, run, error } = useAction()
  return (
    <>
      {row.links.map((link) => (
        <div key={link.id} className="actions">
          <a href={link.url} target="_blank" rel="noopener noreferrer">
            {link.title} ↗
          </a>
          {editable && (
            <button
              disabled={busy}
              onClick={() => run(() => authorized(base + '/links/' + link.id, 'delete'))}
            >
              Убрать ссылку
            </button>
          )}
        </div>
      ))}
      {editable && (
        <details>
          <summary>Добавить ссылку</summary>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              const form = e.currentTarget
              void run(async () => {
                await authorized(base + '/links', 'post', Object.fromEntries(new FormData(form)))
                form.reset()
              })
            }}
          >
            <label>
              Подпись
              <input required name="title" maxLength={200} />
            </label>
            <label>
              Адрес
              <input type="url" required name="url" placeholder="https://" maxLength={2083} />
            </label>
            <button disabled={busy}>Сохранить ссылку</button>
            {error}
          </form>
        </details>
      )}
    </>
  )
}

type Access = { teacher: boolean; editable: boolean }
function Collection({ path, task, teacher, editable }: Access & { path: string; task: boolean }) {
  const query = useQuery({ queryKey: [path], queryFn: () => collect<Entry>(path) })
  const [edit, setEdit] = useState('')
  const [open, setOpen] = useState('')
  const { busy, run, error } = useAction()
  if (!query.data) {
    if (isAxiosError(query.error) && query.error.response?.status === 403)
      return <p>Сначала освойте предыдущие темы.</p>
    return <Pending query={query} />
  }
  const rows = query.data
  function move(i: number, step: number) {
    void run(() => authorized(path + '/reorder', 'patch', { material_ids: moved(rows, i, step) }))
  }
  return (
    <div className="learning">
      {!rows.length && !edit && <p>{task ? 'Заданий пока нет.' : 'Материалов пока нет.'}</p>}
      {rows.map((row, i) => {
        const base = (task ? '/tasks/' : '/materials/') + row.id
        const expanded = open === row.id
        return (
          <article key={row.id}>
            <div className="line">
              <button
                className="topic-label"
                aria-expanded={expanded}
                onClick={() => setOpen(expanded ? '' : row.id)}
              >
                {row.title}
              </button>
              {editable && !task && rows.length > 1 && (
                <div className="actions">
                  <button
                    disabled={busy || !i}
                    aria-label={'Выше · ' + row.title}
                    onClick={() => move(i, -1)}
                  >
                    ↑
                  </button>
                  <button
                    disabled={busy || i === rows.length - 1}
                    aria-label={'Ниже · ' + row.title}
                    onClick={() => move(i, 1)}
                  >
                    ↓
                  </button>
                </div>
              )}
            </div>
            {expanded && (
              <div className="lesson">
                {editable && edit === row.id ? (
                  <Editor base={base} task={task} row={row} close={() => setEdit('')} />
                ) : (
                  <>
                    <small>
                      {tiers[row.tier]}
                      {'task_type' in row && ' · ' + kinds[row.task_type]}
                    </small>
                    <div className="markdown">
                      <Markdown
                        skipHtml
                        disallowedElements={['img']}
                        urlTransform={(url) => (/^https?:\/\//i.test(url) ? url : '')}
                        components={{
                          a: ({ href, children }) =>
                            href ? (
                              <a href={href} target="_blank" rel="noopener noreferrer">
                                {children}
                              </a>
                            ) : (
                              <>{children}</>
                            ),
                        }}
                      >
                        {'content' in row ? row.content : row.description}
                      </Markdown>
                    </div>
                    {'links' in row ? (
                      <>
                        <Links row={row} editable={editable} base={base} />
                        {!teacher && <Reading base={base} />}
                      </>
                    ) : row.config ? (
                      <p>
                        Вопросов с одним ответом — {row.config.single_choice_count}, с несколькими —{' '}
                        {row.config.multiple_choice_count}.{' '}
                        {row.config.time_limit_minutes
                          ? row.config.time_limit_minutes + ' мин.'
                          : 'Без ограничения времени.'}{' '}
                        {!teacher && <Start task={row.id} />}
                      </p>
                    ) : (
                      !teacher && <Submit id={row.id} self={row.task_type === 'self_assessment'} />
                    )}
                    {editable && (
                      <div className="actions">
                        <button onClick={() => setEdit(row.id)}>Изменить</button>
                        <button
                          className="danger"
                          disabled={busy}
                          onClick={() => {
                            if (window.confirm('Архивировать «' + row.title + '»?'))
                              void run(() => authorized(base + '/archive', 'post'))
                          }}
                        >
                          В архив
                        </button>
                      </div>
                    )}
                  </>
                )}
              </div>
            )}
          </article>
        )
      })}
      {editable &&
        (edit === 'new' ? (
          <Editor base={path} task={task} close={() => setEdit('')} />
        ) : (
          <button onClick={() => setEdit('new')}>{task ? 'Добавить задание' : 'Добавить материал'}</button>
        ))}
      {error}
    </div>
  )
}

export default function Learning({ id, ...access }: Access & { id: string }) {
  const [tab, setTab] = useState('')
  return (
    <>
      <div className="actions">
        {['materials', 'tasks'].map((t, i) => (
          <button
            key={t}
            aria-expanded={tab === t}
            className={tab === t ? 'solid' : ''}
            onClick={() => setTab(tab === t ? '' : t)}
          >
            {i ? 'Задания' : 'Материалы'}
          </button>
        ))}
      </div>
      {tab && <Collection {...access} key={tab} path={'/topics/' + id + '/' + tab} task={tab === 'tasks'} />}
    </>
  )
}
