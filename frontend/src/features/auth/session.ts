import { isAxiosError } from 'axios'
import { apiClient } from '../../shared/api/client.ts'

export type Role = 'student' | 'teacher' | 'admin'
export interface Account {
  id: string
  first_name: string
  last_name: string
  email: string
  role: Role
  status: 'active' | 'blocked'
  email_verified: boolean
}
interface Tokens { access_token: string; user: Account }
type Method = 'get' | 'post' | 'delete' | 'patch' | 'put'
let session: Tokens | undefined
let pending: Promise<Account> | undefined
let generation = 0

export function clearSession() {
  generation++
  session = undefined
  pending = undefined
}

function csrf() {
  return document.cookie.split('; ').find(s => s.startsWith('csrf_token='))?.slice(11)
}

export async function publicPost<T>(url: string, data?: unknown): Promise<T> {
  if (!csrf()) await apiClient.get('/auth/csrf')
  return (await apiClient.post<T>(url, data, { headers: { 'X-CSRF-Token': csrf() } })).data
}

export async function login(data: unknown) {
  const tokens = await publicPost<Tokens>('/auth/login', data)
  clearSession()
  session = tokens
  return tokens.user
}

export function refresh(): Promise<Account> {
  if (pending) return pending
  const started = generation
  async function rotate() {
    try {
      return await publicPost<Tokens>('/auth/refresh')
    } catch (error) {
      if (!isAxiosError(error) || error.response?.status !== 409) throw error
      await new Promise(resolve => setTimeout(resolve, 300))
      if (started !== generation) throw new Error('Сессия изменена')
      return publicPost<Tokens>('/auth/refresh')
    }
  }
  pending = (navigator.locks ? navigator.locks.request('adaptive-refresh', rotate) : rotate())
    .then(tokens => {
      if (started !== generation || (session && session.user.id !== tokens.user.id)) {
        throw new Error('Сессия изменена')
      }
      session = tokens
      return tokens.user
    }).catch(error => {
      if (started === generation && isAxiosError(error) && error.response?.status === 401) clearSession()
      throw error
    }).finally(() => { if (started === generation) pending = undefined })
  return pending
}

export async function restore() {
  await apiClient.get('/auth/csrf')
  return refresh()
}

export async function authorized<T>(url: string, method: Method = 'get', data?: unknown): Promise<T> {
  if (!session) throw new Error('Нет сессии')
  const original = session
  const started = generation
  async function request() {
    const headers = { Authorization: 'Bearer ' + session!.access_token, 'X-CSRF-Token': csrf() }
    return (await apiClient.request<T>({ url, method, data, headers })).data
  }
  try {
    return await request()
  } catch (error) {
    if (!isAxiosError(error) || error.response?.status !== 401 || generation !== started) throw error
    if (session === original) await refresh()
    if (generation !== started) throw error
    try {
      return await request()
    } catch (retryError) {
      if (isAxiosError(retryError) && retryError.response?.status === 401) clearSession()
      throw retryError
    }
  }
}

export function message(error: unknown) {
  if (!isAxiosError(error)) return 'Обновите страницу и повторите действие.'
  const status = error.response?.status
  if (!status) return 'Нет соединения с сервером. Проверьте подключение.'
  if (status === 429) return 'Слишком много попыток. Повторите через ' + (error.response?.headers['retry-after'] ?? 60) + ' с.'
  if (status === 422) return 'Проверьте поля. Для нового пароля выберите редкую фразу из 15–128 символов.'
  if (status === 403) return 'Нет доступа. Обновите страницу для проверки сессии.'
  if (status === 409) return 'Операцию нельзя выполнить в текущем состоянии аккаунта.'
  if (status === 400) return 'Проверьте введённые данные. Ссылка или код могли устареть.'
  if (status >= 500) return 'Сервис временно недоступен. Попробуйте позже.'
  return error.response?.data?.error?.message ?? 'Не удалось выполнить действие.'
}
