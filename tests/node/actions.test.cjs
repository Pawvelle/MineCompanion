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
  bot.entity = { position: { x: 0, y: 64, z: 0 }, onGround: true }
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

test('follow keeps a distance band and resumes after briefly losing the player', () => {
  const bot = new EventEmitter()
  bot.entity = { position: { x: 0, y: 70, z: 0 }, onGround: true }
  const old = { position: { x: 2, y: 70, z: 0 } }
  bot.players = { Steve: { entity: old } }
  const calls = []
  bot.pathfinder = { setGoal: goal => calls.push(goal) }
  bot.clearControlStates = () => {}
  const abort = new AbortController()
  operations.get('follow').start(bot, { player: 'Steve' }, abort.signal, assert.fail)
  assert.equal(calls.length, 0)
  old.position.x = 5
  bot.emit('physicsTick')
  assert.equal(calls.at(-1).entity, old)
  old.position.x = 2
  bot.emit('physicsTick')
  assert.equal(calls.at(-1), null)
  old.position.x = 3
  bot.emit('physicsTick')
  assert.equal(calls.at(-1), null)
  bot.players.Steve.entity = null
  bot.emit('entityGone', old)
  for (let i = 0; i < 100; i++) bot.emit('physicsTick')
  const current = { position: { x: 5, y: 71, z: 0 } }
  bot.players.Steve.entity = current
  bot.emit('physicsTick')
  assert.equal(calls.at(-1).entity, current)
  abort.abort()
  assert.equal(bot.listenerCount('physicsTick'), 0)
})

test('follow stops after bounded retries when the route never opens', async () => {
  const bot = new EventEmitter()
  bot.entity = { position: { x: 0, y: 70, z: 0 }, onGround: true }
  bot.players = { Steve: { entity: { position: { x: 10, y: 70, z: 0 } } } }
  let starts = 0
  bot.pathfinder = { setGoal: goal => {
    if (goal) {
      starts++
      bot.emit('path_update', { status: 'noPath' })
    }
  }}
  bot.clearControlStates = () => {}
  const abort = new AbortController()
  const outcomes = []
  operations.get('follow').start(bot, { player: 'Steve' }, abort.signal, (...result) => {
    outcomes.push(result)
    abort.abort()
  })
  for (let i = 0; i < 100; i++) {
    bot.emit('physicsTick')
    await tick()
  }
  assert.equal(starts, 2)
  assert.equal(outcomes.length, 1)
  assert.equal(outcomes[0][2].code, 'no_safe_route')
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
  assert.deepEqual(outcomes, [['succeeded', null, { position: { x: 8, y: 64, z: 0 }, movement: 'walk' }]])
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

test('perception samples real block ids and flags nearby threats in the snapshot shape', () => {
  const { observe } = require('../../bridge/perception')
  const point = (x, y, z) => ({
    x, y, z,
    distanceTo(other) { return Math.hypot(x - other.x, y - other.y, z - other.z) }
  })
  const origin = { position: point(0, 64, 0) }
  const ore = point(1, 63, 0)
  const bot = {
    entity: origin,
    entities: {
      self: origin,
      nearby: { name: 'zombie', position: point(3, 64, 0) },
      distant: { name: 'creeper', position: point(40, 64, 0) }
    },
    registry: { blocksByName: { iron_ore: { id: 22 } } },
    canSeeBlock: () => true,
    findBlocks(options) {
      assert.deepEqual(options.matching, [22])
      assert.equal(options.maxDistance, 12)
      return [ore]
    },
    blockAt(position) {
      assert.equal(position, ore)
      return { name: 'iron_ore' }
    }
  }
  assert.deepEqual(observe(bot), {
    resources: [{ name: 'iron_ore', position: { x: 1, y: 63, z: 0 } }],
    entities: [{
      name: 'zombie', position: { x: 3, y: 64, z: 0 }, distance: 3, threat: true
    }]
  })
})

test('water recovery aims for a clear diagonal bank and releases controls on cancellation', async () => {
  const { Vec3 } = require('../../bridge/node_modules/vec3')
  const { recoverInWater } = require('../../bridge/actions/terrain')
  const bot = new EventEmitter()
  bot.entity = { position: new Vec3(0.5, 61.5, 0.5), isInWater: true }
  bot.blockAt = p => {
    if (p.x === 2 && p.z === 2 && p.y === 62) return { name: 'dirt', boundingBox: 'block' }
    return { name: p.y < 63 ? 'water' : 'air', boundingBox: 'empty' }
  }
  const keys = new Set()
  bot.setControlState = key => keys.add(key)
  bot.clearControlStates = () => keys.clear()
  bot.pathfinder = { setGoal() {} }
  bot.lookAt = async pos => { bot.aim = pos }
  const abort = new AbortController()
  const attempt = recoverInWater(bot, abort.signal)
  await tick()
  assert.deepEqual(bot.aim, new Vec3(2.5, 64.6, 2.5))
  assert.ok(keys.has('jump') && keys.has('forward'))
  abort.abort()
  assert.equal(await attempt, false)
  assert.equal(keys.size, 0)
  assert.equal(bot.listenerCount('physicsTick'), 0)
})
