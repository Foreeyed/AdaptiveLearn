import assert from 'node:assert/strict'
import test from 'node:test'

import { checkStatus } from '../src/features/system-status/checkStatus.ts'

function probe(environment, status, body = { status: 'ready', database: 'ok' }) {
  const signal = new AbortController().signal
  const client = {
    async get(path, options) {
      assert.equal(options.signal, signal)
      if (path === '/health') return { data: { status: 'ok', environment } }
      assert.equal(path, '/ready')
      if (!options.validateStatus(status)) throw new Error('HTTP ' + status)
      return { status, data: body }
    },
  }
  return checkStatus(client, signal)
}

test('healthy API and database expose development docs', async () => {
  const result = await probe('development', 200)
  assert.equal(result.state, 'online')
  assert.equal(result.showDocs, true)
})

test('production never links to Swagger', async () => {
  const result = await probe('production', 200)
  assert.equal(result.state, 'online')
  assert.equal(result.showDocs, false)
})

test('health alone does not establish database readiness', async () => {
  const result = await probe('production', 503, { error: { code: 'SERVICE_UNAVAILABLE' } })
  assert.equal(result.state, 'unavailable')
  assert.equal(result.showDocs, false)
})

test('unexpected responses do not establish readiness', async () => {
  await assert.rejects(probe('test', 502), /HTTP 502/)
  await assert.rejects(probe('test', 200, '<html>'), /Unexpected API/)
})
