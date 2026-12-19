export const roleNames = { teacher: 'Преподаватель', student: 'Студент', admin: 'Администратор' }
export const teacherTabs = {
  curriculum: 'Программа',
  bank: 'Банк и тесты',
  students: 'Студенты',
  codes: 'Коды',
  reviews: 'Работы',
  analytics: 'Аналитика',
  settings: 'Настройки',
}
export const studentTabs = {
  overview: 'Обзор',
  trajectory: 'Траектория',
  history: 'Тестирование',
  analytics: 'Аналитика',
}
export const validId = (id: string) => /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(id)
export function routeError(path: string, role: keyof typeof roleNames) {
  const part = path.split('/')[1]
  return path === '/403' || (Object.hasOwn(roleNames, part) && part !== role) ? 403 : 404
}

type Node = { topic_id: string; prerequisite_ids: string[] }
// Rank by longest prerequisite chain, retaining plan order within a level.
export function layers<T extends Node>(items: T[]) {
  const ranks = new Map<string, number>()
  const pending = new Set(items)
  while (pending.size) {
    const previous = pending.size
    for (const item of pending) {
      if (item.prerequisite_ids.every((id) => ranks.has(id))) {
        ranks.set(
          item.topic_id,
          item.prerequisite_ids.reduce((n, id) => Math.max(n, 1 + ranks.get(id)!), 0),
        )
        pending.delete(item)
      }
    }
    if (previous === pending.size) return []
  }
  const rows: T[][] = []
  for (const item of items) (rows[ranks.get(item.topic_id)!] ??= []).push(item)
  return rows
}
