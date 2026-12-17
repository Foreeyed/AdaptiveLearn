export interface HealthResponse {
  status: 'ok'
  service: string
  version: string
  environment: string
}

export interface ApiErrorBody {
  error: {
    code: string
    message: string
    details: unknown[]
  }
}
