import axios from 'axios'

/**
 * Single HTTP client for the whole frontend.
 * Requests go through the same origin: Nginx proxies /api to the backend.
 */
export const apiClient = axios.create({
  baseURL: '/api/v1',
  timeout: 10_000,
  withCredentials: true,
  headers: {
    Accept: 'application/json',
  },
})
