import { useState } from 'react'
import { authorized } from '../auth/session'
import { useAction } from './shared'

type Issue = { line: number; field: string; message: string }
type Preview = {
  preview_token: string
  expires_at: string
  rows: {
    line: number
    topic: string
    question_text: string
    options: { option_text: string; is_correct: boolean }[]
  }[]
  errors: Issue[]
  warnings: Issue[]
}

export function CsvPanel({ path, editable }: { path: string; editable: boolean }) {
  const { busy, run, error } = useAction()
  const [preview, setPreview] = useState<Preview>()
  const [message, setMessage] = useState('')
  function download() {
    void run(async () => {
      const csv = await authorized<string>(path + '/export')
      const link = document.createElement('a')
      link.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
      link.download = 'questions.csv'
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 1000)
    })
  }
  return (
    <section className="sheet">
      <div className="line">
        <h2>Банк дисциплины</h2>
        <button disabled={busy} onClick={download}>
          Скачать CSV
        </button>
      </div>
      {editable && (
        <>
          <p>
            До 5 МБ и 1000 вопросов. Кодировка UTF-8, разделитель — запятая. Скачайте файл банка для образца
            заголовков.
          </p>
          <small>
            Укажите точное название темы и тип single_choice или multiple_choice. Варианты и номера верных
            ответов запишите массивами, например ["Да", "Нет"] и [1]. Используйте прямые двойные кавычки.
          </small>
          <form
            onSubmit={(event) => {
              event.preventDefault()
              const form = new FormData(event.currentTarget)
              const file = form.get('file') as File
              setPreview(undefined)
              if (file.size > 5 * 1024 * 1024) {
                setMessage('Файл больше 5 МБ.')
                return
              }
              setMessage('')
              void run(async () =>
                setPreview(await authorized<Preview>(path + '/import/preview', 'post', form)),
              )
            }}
          >
            <label>
              Файл CSV
              <input
                type="file"
                name="file"
                accept=".csv,text/csv"
                required
                disabled={busy}
                onChange={() => {
                  setPreview(undefined)
                  setMessage('')
                }}
              />
            </label>
            <button disabled={busy}>Проверить файл</button>
          </form>
          {preview && (
            <>
              <h2>Предпросмотр · {preview.rows.length} вопросов</h2>
              <p>
                Ошибок — {preview.errors.length}. Предупреждений — {preview.warnings.length}. Действует до{' '}
                {new Date(preview.expires_at).toLocaleTimeString('ru')}.
              </p>
              <div className="csv-preview">
                {[...preview.errors, ...preview.warnings].map((e, i) => (
                  <p key={i}>
                    <b>
                      {i < preview.errors.length ? 'Ошибка' : 'Предупреждение'} · строка {e.line} · {e.field}
                    </b>{' '}
                    — {e.message}
                  </p>
                ))}
                {preview.rows.map((row) => (
                  <details key={row.line}>
                    <summary>
                      {row.line} · {row.topic} · {row.question_text}
                    </summary>
                    {row.options.map((o, i) => (
                      <p key={i}>
                        {i + 1}. {o.option_text}
                        {o.is_correct && ' ✓'}
                      </p>
                    ))}
                  </details>
                ))}
              </div>
              {preview.errors.length ? (
                <p>Исправьте ошибки и загрузите файл заново. Вопросы не добавлены.</p>
              ) : (
                <>
                  {!!preview.warnings.length && <p>При подтверждении дубликаты тоже попадут в банк.</p>}
                  <button
                    disabled={busy}
                    className="solid"
                    onClick={() =>
                      void run(async () => {
                        const result = await authorized<{ imported_count: number }>(
                          path + '/import/confirm',
                          'post',
                          { preview_token: preview.preview_token },
                        )
                        setMessage('Добавлено вопросов — ' + result.imported_count)
                        setPreview(undefined)
                      })
                    }
                  >
                    Подтвердить импорт
                  </button>
                </>
              )}
            </>
          )}
        </>
      )}
      {busy && <p role="status">Обрабатываем файл…</p>}
      {message && <p role="status">{message}</p>}
      {error}
    </section>
  )
}
