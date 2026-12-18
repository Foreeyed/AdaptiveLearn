import assert from 'node:assert/strict'
import test from 'node:test'
import { AxiosError } from 'axios'
import { failure, moved } from '../src/features/courses/api.ts'

test('topic order is a full permutation and preserves cached rows', () => {
  const topics = ['a', 'b', 'c'].map((id) => ({ id }))
  assert.deepEqual(moved(topics, 1, -1), ['b', 'a', 'c'])
  assert.deepEqual(moved(topics, 1, 1), ['a', 'c', 'b'])
  assert.deepEqual(moved(topics, 0, -1), ['a', 'b', 'c'])
  assert.deepEqual(
    topics.map((t) => t.id),
    ['a', 'b', 'c'],
  )
})

test('all publication problems remain visible to the teacher', () => {
  const details = ['Вопросы', 'Темы'].map((message) => ({ field: 'activation', message }))
  const error = new AxiosError('conflict', undefined, undefined, undefined, {
    status: 409,
    data: { error: { details } },
  })
  assert.equal(failure(error), 'Вопросы\nТемы')
})
