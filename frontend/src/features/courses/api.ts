import { isAxiosError } from 'axios'
import { authorized, message } from '../auth/session.ts'

export type Course = {
  id: string
  teacher_id: string
  title: string
  description: string | null
  status: 'draft' | 'active' | 'suspended' | 'archived'
  mastery_threshold: string
  exam_threshold: string
}
export type Topic = { id: string; title: string; description: string | null; is_required: boolean }
export type Member = {
  course_id: string
  completed_at: string | null
  id: string
  course_title: string
  course_status: Course['status']
  student_id: string
  self_left: boolean
  first_name: string
  last_name: string
  email: string
  status: 'revoked' | 'active'
  rejoin_allowed_at: string | null
}
export type Invite = {
  id: string
  expires_at: string
  is_active: boolean
  uses_count: number
  max_uses: number
}
export const labels = {
  draft: 'Черновик',
  active: 'Активна',
  suspended: 'Приостановлена',
  archived: 'В архиве',
}

type Page<T> = { data: T[]; pagination: { total_pages: number } }
export async function collect<T>(path: string) {
  const rows: T[] = []
  for (let page = 1; ; page++) {
    const result = await authorized<Page<T>>(path + '?page_size=100&page=' + page)
    rows.push(...result.data)
    if (page >= result.pagination.total_pages) return rows
  }
}

export function failure(e: unknown): string {
  if (!isAxiosError(e)) return message(e)
  const error = e.response?.data?.error
  if (error?.details?.[0]?.field === 'activation') {
    return error.details.map((d: { message: string }) => d.message).join('\n')
  }
  if (e.response?.status === 403) return '403 · Нет доступа к этому разделу.'
  if (e.response?.status === 404) return '404 · Страница не найдена или больше недоступна.'
  if (e.response?.status === 413) return 'Файл слишком большой. Лимит CSV — 5 МБ.'
  if (e.response?.status === 422) {
    if (error?.message && !error.details?.length) return error.message
    return 'Проверьте обязательные поля, дату и допустимые значения.'
  }
  if (e.response?.status === 409 && error?.message === 'Конфликт данных')
    return 'Состояние изменилось. Обновите страницу.'
  if ([400, 409].includes(e.response?.status ?? 0) && error?.message) return error.message
  return message(e)
}

export function moved(items: { id: string }[], index: number, step: number) {
  const ids = items.map((t) => t.id)
  const target = index + step
  if (target >= 0 && target < ids.length && index >= 0 && index < ids.length) {
    ids.splice(target, 0, ...ids.splice(index, 1))
  }
  return ids
}
