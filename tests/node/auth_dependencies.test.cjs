'use strict'

const { test } = require('node:test')
const assert = require('node:assert/strict')
const { createRequire } = require('node:module')
const bridge = createRequire(require.resolve('../../bridge/package.json'))
const v4 = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i

test('MSAL can still create a correlation ID with the shared UUID dependency', () => {
  const { CryptoProvider } = bridge('@azure/msal-node')
  const crypto = new CryptoProvider()
  assert.match(crypto.createNewGuid(), v4)
})

test('Yggdrasil creates a v4 client ID before sending a request (mock transport)', async t => {
  const yggdrasil = bridge('yggdrasil')
  const local = createRequire(bridge.resolve('yggdrasil'))
  const transport = t.mock.method(local('./utils'), 'call', async () => ({}))
  await yggdrasil({ host: 'mock://offline' }).auth({})
  assert.equal(transport.mock.callCount(), 1)
  assert.match(transport.mock.calls[0].arguments[2].clientToken, v4)
})
