import test from 'node:test'
import assert from 'node:assert/strict'
import { layers, routeError, validId } from '../src/features/courses/navigation.ts'

test('foreign role and missing routes are distinct', () => {
  assert.equal(routeError('/admin/users', 'student'), 403)
  assert.equal(routeError('/student/tests/unknown', 'teacher'), 403)
  assert.equal(routeError('/admin/backup', 'admin'), 404)
  assert.equal(routeError('/other', 'student'), 404)
  assert.equal(validId('not-a-uuid'), false)
  assert.equal(validId('b22d3f61-87a2-4c33-9f31-022811a2da24'), true)
})
test('dependency map respects indirect and shared prerequisites without reordering siblings', () => {
  const node = (topic_id, ...prerequisite_ids) => ({ topic_id, prerequisite_ids })
  const a = node('a'),
    b = node('b', 'a'),
    c = node('c', 'a'),
    d = node('d', 'b', 'c', 'a')
  assert.deepEqual(layers([d, c, a, b]), [[a], [c, b], [d]])
  assert.deepEqual(layers([d]), [])
  assert.deepEqual(layers([node('a', 'b'), node('b', 'a')]), [])
})
