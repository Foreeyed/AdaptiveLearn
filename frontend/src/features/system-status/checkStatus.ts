import type { AxiosInstance } from 'axios'

import type { HealthResponse, ReadinessResponse } from '../../shared/types/api'

export interface CheckedStatus {
  state: 'online' | 'unavailable'
  data: HealthResponse
  showDocs: boolean
}

export async function checkStatus(client: AxiosInstance, signal: AbortSignal): Promise<CheckedStatus> {
  const [{ data }, ready] = await Promise.all([
    client.get<HealthResponse>('/health', { signal }),
    client.get<ReadinessResponse>('/ready', {
      signal,
      timeout: 35_000,
      validateStatus: (code) => code === 200 || code === 503,
    }),
  ])

  if (data.status !== 'ok' || (ready.status === 200 &&
      (ready.data.status !== 'ready' || ready.data.database !== 'ok'))) {
    throw new Error('Unexpected API status response')
  }

  return {
    state: ready.status === 503 ? 'unavailable' : 'online',
    data,
    showDocs: data.environment === 'development' || data.environment === 'test',
  }
}
