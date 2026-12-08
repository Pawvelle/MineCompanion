'use strict'

const assert = require('node:assert/strict')
const { test } = require('node:test')
const { EventEmitter } = require('node:events')
const { setImmediate: tick } = require('node:timers/promises')
const { registerActions, operations } = require('../../bridge/actions')

test('registry rejects duplicate or malformed modules', () => {
  const follow = operations.get('follow')
  assert.throws(() => registerActions([follow, follow]), /duplicate/)
  assert.throws(() => registerActions([{ name: 'new_skill' }]), /Invalid/)
  assert.equal(operations.get('navigate_to').validate({ x: -4, y: 70, z: 0 }), true)
  assert.equal(operations.get('navigate_to').validate({ x: 4, y: '70', z: 0 }), false)
  assert.equal(follow.validate({ player: 'Steve', other: true }), false)
})

test('follow maintains dynamic goal and clears controls and listeners on abort', () => {
  const bot = new EventEmitter()
  const target = { position: { x: 4, y: 64, z: 4 } }
  const calls = []
  bot.players = { Steve: { entity: target } }
  bot.pathfinder = { setGoal: (...args) => calls.push(args) }
  bot.clearControlStates = () => calls.push('cleared')
  const abort = new AbortController()
  operations.get('follow').start(bot, { player: 'Steve' }, abort.signal, assert.fail)
  assert.equal(calls[0][0].entity, target)
  assert.equal(calls[0][1], true)
  abort.abort()
  assert.deepEqual(calls.slice(1), [[null], 'cleared'])
  assert.equal(bot.listenerCount('entityGone'), 0)
})

function navigationFixture() {
  const bot = {
    entity: { position: { x: 0, y: 64, z: 0, floored() { return this } } },
    clearControlStates() { this.cleared = true },
    pathfinder: { goto() {}, setGoal(goal) { this.goal = goal } }
  }
  return bot
}

test('navigation verifies arrival before returning the observed position', async () => {
  const bot = navigationFixture()
  bot.pathfinder.goto = async () => { bot.entity.position.x = 8 }
  const outcomes = []
  operations.get('navigate_to').start(bot, { x: 8, y: 64, z: 0 },
    new AbortController().signal, (...result) => outcomes.push(result))
  await tick()
  assert.deepEqual(outcomes, [['succeeded', null, { position: { x: 8, y: 64, z: 0 } }]])
})

test('navigation clears input and ignores a late result after cancellation', async () => {
  const bot = navigationFixture()
  let resolve
  bot.pathfinder.goto = () => new Promise(done => { resolve = done })
  const abort = new AbortController()
  operations.get('navigate_to').start(bot, { x: 8, y: 64, z: 0 }, abort.signal, assert.fail)
  abort.abort()
  resolve()
  await tick()
  assert.equal(bot.pathfinder.goal, null)
  assert.equal(bot.cleared, true)
})
