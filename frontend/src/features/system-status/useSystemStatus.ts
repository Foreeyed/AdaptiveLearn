import { useEffect, useState } from 'react'
import axios from 'axios'

import { apiClient } from '../../shared/api/client'
import type { ApiErrorBody } from '../../shared/types/api'
import { checkStatus, type CheckedStatus } from './checkStatus'

export type SystemStatus =
  | { state: 'loading' }
  | CheckedStatus
  | { state: 'offline'; message: string }

function describeError(error: unknown): string {
  if (axios.isAxiosError<ApiErrorBody>(error)) {
    if (error.response) {
      const apiMessage = error.response.data?.error?.message
      return apiMessage ?? `API ответил статусом ${error.response.status}`
    }
    return 'API недоступен. Проверьте, запущены ли сервисы Docker Compose.'
  }

  return 'Не удалось проверить состояние API.'
}

export function useSystemStatus(): SystemStatus {
  const [status, setStatus] = useState<SystemStatus>({ state: 'loading' })

  useEffect(() => {
    const controller = new AbortController()

    checkStatus(apiClient, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setStatus(result)
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) {
          return
        }
        setStatus({ state: 'offline', message: describeError(error) })
      })

    return () => controller.abort()
  }, [])

  return status
}
