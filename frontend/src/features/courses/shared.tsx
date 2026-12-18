import { useState } from 'react'
import { useQueryClient, type UseQueryResult } from '@tanstack/react-query'
import { failure } from './api'

export function useAction() {
  const client = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run(task: () => Promise<unknown>) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await task()
      await client.invalidateQueries()
    } catch (e) {
      setError(failure(e))
    } finally {
      setBusy(false)
    }
  }
  return { busy, run, error: error && <p role="alert">{error}</p> }
}

export function Pending({ query }: { query: UseQueryResult<unknown> }) {
  return query.isError ? (
    <div role="alert">
      {failure(query.error)} <button onClick={() => query.refetch()}>Повторить</button>
    </div>
  ) : (
    <p role="status">Загружаем…</p>
  )
}

export function TitleFields({ value }: { value?: { title: string; description: string | null } }) {
  return (
    <>
      <label>
        Название
        <input name="title" defaultValue={value?.title} maxLength={200} required pattern=".*\S.*" />
      </label>
      <label>
        Описание
        <textarea name="description" rows={3} maxLength={5000} defaultValue={value?.description ?? ''} />
      </label>
    </>
  )
}
