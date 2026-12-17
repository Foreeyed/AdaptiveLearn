export interface HealthResponse {
  status: 'ok'
  service: string
  version: string
  environment: string
}

export interface ReadinessResponse {
  status: 'ready'
  database: 'ok'
}

export interface ApiErrorBody {
  error: {
    code: string
    message: string
    details: unknown[]
  }
}
