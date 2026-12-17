import { useEffect, useState } from 'react'
import axios from 'axios'

import { apiClient } from '../../shared/api/client'
import type { ApiErrorBody, HealthResponse } from '../../shared/types/api'

export type SystemStatus =
  | { state: 'loading' }
  | { state: 'online'; data: HealthResponse }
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

    apiClient
      .get<HealthResponse>('/health', { signal: controller.signal })
      .then((response) => {
        setStatus({ state: 'online', data: response.data })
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
