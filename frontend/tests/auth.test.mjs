import assert from 'node:assert/strict'
import test from 'node:test'
import { AxiosError } from 'axios'
import { apiClient } from '../src/shared/api/client.ts'
import { authorized, login, clearSession, publicPost, refresh } from '../src/features/auth/session.ts'

globalThis.document = { cookie: 'csrf_token=unit' }
function failure(status) {
  return new AxiosError('error', undefined, undefined, undefined, { status, headers: {} })
}
function reply(token) {
  return { data: { access_token: token, user: { id: 'one' } }, status: 200, headers: {} }
}

test('simultaneous protected requests refresh once, then retry with fresh credentials', async () => {
  let rotations = 0
  let reads = 0
  apiClient.defaults.adapter = async config => {
    assert.equal(config.headers.get('X-CSRF-Token'), 'unit')
    if (config.url === '/auth/login') return reply('initial')
    if (config.url === '/auth/refresh') {
      rotations++
      return reply('second')
    }
    reads++
    if (config.headers.get('Authorization') === 'Bearer initial') throw failure(401)
    assert.equal(config.headers.get('Authorization'), 'Bearer second')
    return reply('done')
  }
  await login({})
  await Promise.all([authorized('/users/me'), authorized('/users/me')])
  assert.equal(rotations, 1)
  assert.equal(reads, 4)
})

test('public 401 and protected 403 do not refresh', async () => {
  let calls = 0
  apiClient.defaults.adapter = async ({ url }) => {
    if (url === '/auth/login') return reply('one')
    calls++
    throw failure(url === '/users/me' ? 403 : 401)
  }
  await login({})
  await assert.rejects(authorized('/users/me'))
  await assert.rejects(publicPost('/auth/password/verify'))
  assert.equal(calls, 2)
})

test('409 retries refresh exactly once', async () => {
  let attempts = 0
  apiClient.defaults.adapter = async () => { attempts++; throw failure(409) }
  await assert.rejects(refresh())
  assert.equal(attempts, 2)
})

test('pending refresh cannot restore session after exit', async () => {
  let release
  apiClient.defaults.adapter = () => new Promise(resolve => { release = resolve })
  const pending = refresh()
  clearSession()
  release(reply('late'))
  await assert.rejects(pending)
  await assert.rejects(authorized('/users/me'))
})
