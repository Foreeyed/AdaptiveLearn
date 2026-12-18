import { StudyText } from './StudyText'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { authorized } from '../auth/session'
import { collect, type Topic } from './api'
import { Pending, useAction } from './shared'
import { CsvPanel } from './CsvPanel'

type Option = { option_text: string; is_correct: boolean }
type Question = {
  id: string
  question_type: 'single_choice' | 'multiple_choice'
  question_text: string
  explanation: string | null
  difficulty: keyof typeof difficulty | null
  options: Option[]
}
type Section = { topic_id: string; single_choice_count: number; multiple_choice_count: number }
type Config = { test_type: string; is_active: boolean; time_limit_minutes: number | null; topics: Section[] }
type Access = { path: string; editable: boolean }
const types = { diagnostic: 'Диагностика', intermediate: 'Промежуточный тест', final: 'Итоговый экзамен' }
const difficulty = { easy: 'Лёгкий', medium: 'Средний', hard: 'Сложный' }
const blank = () => ({ option_text: '', is_correct: false })

function Editor({ path, row, close }: { path: string; row?: Question; close: () => void }) {
  const { busy, run, error } = useAction()
  const [multi, setMulti] = useState(row?.question_type === 'multiple_choice')
  const [options, setOptions] = useState<Option[]>(
    row?.options.map(({ option_text, is_correct }) => ({ option_text, is_correct })) ?? [blank(), blank()],
  )
  const count = options.filter((o) => o.is_correct).length
  const valid = multi ? count >= 2 : count === 1
  return (
    <form
      className="sheet"
      onSubmit={(event) => {
        event.preventDefault()
        const values = new FormData(event.currentTarget)
        if (!valid) return
        void run(async () => {
          await authorized(row ? '/questions/' + row.id : path, row ? 'patch' : 'post', {
            question_text: values.get('question_text'),
            question_type: multi ? 'multiple_choice' : 'single_choice',
            difficulty: values.get('difficulty') || null,
            explanation: values.get('explanation') || null,
            options,
          })
          close()
        })
      }}
    >
      <h2>{row ? 'Изменить вопрос' : 'Новый вопрос'}</h2>
      <label>
        Текст вопроса
        <textarea
          name="question_text"
          required
          maxLength={50000}
          rows={3}
          defaultValue={row?.question_text}
        />
      </label>
      <div className="pair">
        <label>
          Тип вопроса
          <select
            value={multi ? 'multiple_choice' : 'single_choice'}
            onChange={(e) => {
              setMulti(e.target.value === 'multiple_choice')
              if (count > 1) setOptions(options.map((o) => ({ ...o, is_correct: false })))
            }}
          >
            <option value="single_choice">Один ответ</option>
            <option value="multiple_choice">Несколько ответов</option>
          </select>
        </label>
        <label>
          Сложность
          <select name="difficulty" defaultValue={row?.difficulty ?? ''}>
            <option value="">Не указана</option>
            {Object.entries(difficulty).map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p>{multi ? 'Отметьте минимум два верных варианта.' : 'Отметьте один верный вариант.'}</p>
      {options.map((option, i) => (
        <div className="bank-option" key={i}>
          <label className="tick">
            <input
              type={multi ? 'checkbox' : 'radio'}
              name="correct"
              checked={option.is_correct}
              aria-label={'Верный вариант ' + (i + 1)}
              onChange={(e) =>
                setOptions(
                  options.map((o, j) => ({
                    ...o,
                    is_correct: i === j ? e.target.checked : multi && o.is_correct,
                  })),
                )
              }
            />
            {i + 1}
          </label>
          <textarea
            rows={2}
            required
            maxLength={50000}
            aria-label={'Вариант ' + (i + 1)}
            value={option.option_text}
            onChange={(e) =>
              setOptions(options.map((o, j) => (i === j ? { ...o, option_text: e.target.value } : o)))
            }
          />
          <button
            type="button"
            disabled={options.length <= 2}
            aria-label={'Удалить вариант ' + (i + 1)}
            onClick={() => setOptions(options.filter((_, j) => i !== j))}
          >
            ×
          </button>
        </div>
      ))}
      <button
        type="button"
        disabled={options.length === 50}
        onClick={() => setOptions([...options, blank()])}
      >
        Добавить вариант
      </button>
      <label>
        Объяснение
        <textarea name="explanation" rows={2} maxLength={50000} defaultValue={row?.explanation ?? ''} />
        <small>Markdown без HTML и изображений. Ссылки только по HTTP или HTTPS.</small>
      </label>
      {error}
      <div className="actions">
        <button className="solid" disabled={!valid || busy}>
          Сохранить вопрос
        </button>
        <button type="button" disabled={busy} onClick={close}>
          Отмена
        </button>
      </div>
    </form>
  )
}

function Questions({ path, editable }: Access) {
  const query = useQuery({ queryKey: ['questions', path], queryFn: () => collect<Question>(path) })
  const [edit, setEdit] = useState('')
  const [page, setPage] = useState(0)
  const { busy, run, error } = useAction()
  if (!query.data || query.isError) return <Pending query={query} />
  const rows = query.data
  const last = Math.max(0, Math.ceil(rows.length / 20) - 1)
  const current = Math.min(page, last)
  return (
    <>
      <div className="sheet">
        <div className="line">
          <h2>Вопросы · {rows.length}</h2>
          {editable && !edit && (
            <button
              className="solid"
              onClick={() => {
                setPage(0)
                setEdit('new')
              }}
            >
              Добавить вопрос
            </button>
          )}
        </div>
        <p>
          С одним ответом — {rows.filter((r) => r.question_type === 'single_choice').length}, с несколькими —{' '}
          {rows.filter((r) => r.question_type === 'multiple_choice').length}
        </p>
        {!rows.length && <p>В этой теме пока нет вопросов.</p>}
        {error}
      </div>
      {editable && edit === 'new' && <Editor path={path} close={() => setEdit('')} />}
      {last > 0 && !edit && (
        <div className="actions">
          <button disabled={!current} onClick={() => setPage(current - 1)}>
            Назад
          </button>
          <span>
            {current + 1} / {last + 1}
          </span>
          <button disabled={current === last} onClick={() => setPage(current + 1)}>
            Далее
          </button>
        </div>
      )}
      {rows.slice(current * 20, current * 20 + 20).map((row) =>
        editable && edit === row.id ? (
          <Editor key={row.id} path={path} row={row} close={() => setEdit('')} />
        ) : (
          <article key={row.id} className="sheet">
            <small>
              {row.question_type === 'single_choice' ? 'Один ответ' : 'Несколько ответов'}{' '}
              {row.difficulty && '· ' + difficulty[row.difficulty]}
            </small>
            <StudyText>{row.question_text}</StudyText>
            {row.options.map((o, i) => (
              <div className="tick" key={i}>
                {i + 1}. <StudyText>{o.option_text}</StudyText> {o.is_correct && <b>✓ Верно</b>}
              </div>
            ))}
            {row.explanation && (
              <div>
                <small>Объяснение</small>
                <StudyText>{row.explanation}</StudyText>
              </div>
            )}
            {editable && !edit && (
              <div className="actions">
                <button disabled={busy} onClick={() => setEdit(row.id)}>
                  Изменить вопрос
                </button>
                <button
                  className="danger"
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm('Архивировать этот вопрос?'))
                      void run(() => authorized('/questions/' + row.id + '/archive', 'post'))
                  }}
                >
                  В архив
                </button>
              </div>
            )}
          </article>
        ),
      )}
    </>
  )
}

function Settings({ path, editable, topics }: Access & { topics: Topic[] }) {
  const url = path + '/tests/configs'
  const query = useQuery({ queryKey: [url], queryFn: () => authorized<Config[]>(url) })
  const [kind, setKind] = useState('diagnostic')
  const [notice, setNotice] = useState('')
  const { run, error, busy } = useAction()
  if (!query.data || query.isError) return <Pending query={query} />
  const current = query.data.find((c) => c.test_type === kind)
  return (
    <section className="sheet">
      <label>
        Вид теста
        <select
          disabled={busy}
          value={kind}
          onChange={(e) => {
            setKind(e.target.value)
            setNotice('')
          }}
        >
          {Object.entries(types).map(([v, name]) => (
            <option key={v} value={v}>
              {name} · {query.data.find((c) => c.test_type === v)?.is_active ? 'включён' : 'выключен'}
            </option>
          ))}
        </select>
      </label>
      <form
        key={kind}
        onChange={() => setNotice('')}
        onSubmit={(e) => {
          e.preventDefault()
          const f = new FormData(e.currentTarget)
          const sections = topics
            .map((t) => ({
              topic_id: t.id,
              single_choice_count: Number(f.get('single' + t.id)),
              multiple_choice_count: Number(f.get('multi' + t.id)),
            }))
            .filter((s) => s.single_choice_count + s.multiple_choice_count > 0)
          if (f.has('active') && !sections.length) {
            setNotice('Для включения укажите число вопросов.')
            return
          }
          void run(async () => {
            await authorized(url + '/' + kind, 'put', {
              is_active: f.has('active'),
              time_limit_minutes: Number(f.get('minutes')) || null,
              topics: sections,
            })
            setNotice('Настройки теста сохранены')
          })
        }}
      >
        <label className="tick">
          <input disabled={!editable} type="checkbox" name="active" defaultChecked={current?.is_active} />
          Включить тест
        </label>
        <label>
          Лимит минут
          <input
            disabled={!editable}
            type="number"
            min={1}
            max={2147483647}
            name="minutes"
            placeholder="Без ограничения"
            defaultValue={current?.time_limit_minutes ?? ''}
          />
        </label>
        <p>
          {kind === 'intermediate'
            ? 'Для публикации настройте каждую тему. Тест проходит по одной теме.'
            : 'Укажите число вопросов каждого типа. Два нуля исключают тему из теста.'}
        </p>
        {topics.map((t) => {
          const section = current?.topics.find((s) => s.topic_id === t.id)
          return (
            <section className="topic" key={t.id}>
              <h3>{t.title}</h3>
              <div className="pair">
                <label>
                  Один ответ
                  <input
                    disabled={!editable}
                    type="number"
                    required
                    min={0}
                    max={2147483647}
                    name={'single' + t.id}
                    defaultValue={section?.single_choice_count ?? 0}
                  />
                </label>
                <label>
                  Несколько ответов
                  <input
                    disabled={!editable}
                    type="number"
                    required
                    min={0}
                    max={2147483647}
                    name={'multi' + t.id}
                    defaultValue={section?.multiple_choice_count ?? 0}
                  />
                </label>
              </div>
            </section>
          )
        })}
        {error}
        {notice && <p role="status">{notice}</p>}
        {editable && (
          <button disabled={busy} className="solid">
            Сохранить настройки
          </button>
        )}
      </form>
    </section>
  )
}

export default function Bank({ path, editable }: Access) {
  const query = useQuery({ queryKey: ['topics', path], queryFn: () => collect<Topic>(path + '/topics') })
  const [topic, setTopic] = useState('')
  const [tab, setTab] = useState('bank')
  if (!query.data || query.isError) return <Pending query={query} />
  const topics = query.data
  const selected = topics.find((t) => t.id === topic) ?? topics[0]
  return (
    <>
      <section className="sheet">
        <div className="actions">
          {Object.entries({ bank: 'Вопросы', settings: 'Настройки тестов', csv: 'Обмен CSV' }).map(
            ([v, name]) => (
              <button
                key={v}
                className={tab === v ? 'solid' : ''}
                aria-pressed={tab === v}
                onClick={() => setTab(v)}
              >
                {name}
              </button>
            ),
          )}
        </div>
        {!editable && (
          <p>Доступен только просмотр. Изменения разрешены в черновике и приостановленной дисциплине.</p>
        )}
        {tab === 'bank' && selected && (
          <label>
            Тема
            <select value={selected.id} onChange={(e) => setTopic(e.target.value)}>
              {topics.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title}
                </option>
              ))}
            </select>
          </label>
        )}
      </section>
      {tab === 'csv' ? (
        <CsvPanel path={path + '/questions'} editable={editable} />
      ) : !selected ? (
        <p>Сначала добавьте тему в программу.</p>
      ) : tab === 'settings' ? (
        <Settings path={path} topics={topics} editable={editable} />
      ) : (
        <Questions key={selected.id} path={'/topics/' + selected.id + '/questions'} editable={editable} />
      )}
    </>
  )
}
