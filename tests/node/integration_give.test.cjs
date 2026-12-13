'use strict'

const assert = require('node:assert/strict')
const { test } = require('node:test')
const { EventEmitter } = require('node:events')
const { setImmediate: tick } = require('node:timers/promises')
const { Vec3 } = require('../../bridge/node_modules/vec3')
const give = require('../../bridge/actions/give')

function createGiveBot({
  inventory = [],
  playerEntity = { id: 42, username: 'Steve', position: new Vec3(6, 64, 0) },
  tossBehavior = null
} = {}) {
  const bot = new EventEmitter()
  const items = inventory.map((entry, idx) => ({ slot: 36 + idx, ...entry }))
  bot.username = 'MineCompanion'
  bot.entity = { position: new Vec3(0, 64, 0) }
  bot.players = playerEntity ? { Steve: { entity: playerEntity } } : {}
  bot.registry = {
    itemsByName: {
      stone_pickaxe: { id: 924, name: 'stone_pickaxe' },
      cobblestone: { id: 9, name: 'cobblestone' }
    }
  }
  bot.inventory = { items: () => items }
  bot.pathfinder = {
    setGoal(g) { bot.lastGoal = g },
    async goto(goal) { bot.entity.position = new Vec3(goal.x, goal.y, goal.z) }
  }
  bot.clearControlStates = () => { bot.cleared = true }
  bot.lookAt = async () => {}
  bot.toss = async (itemId, _m, count) => {
    if (tossBehavior) return tossBehavior(bot, items, itemId, count)
    const entry = items.find(i => i.type === itemId)
    if (!entry || entry.count < count) throw new Error('missing item')
    entry.count -= count
    if (entry.count === 0) items.splice(items.indexOf(entry), 1)
  }
  return { bot, items }
}

test('give_item validates strict arguments', () => {
  assert.equal(give.validate({ item: 'stone_pickaxe', player: 'Steve', count: 1 }), true)
  assert.equal(give.validate({ item: 'stone_pickaxe', player: 'Bad Player!', count: 1 }), false)
  assert.equal(give.validate({ item: 'stone_pickaxe', player: 'Steve', count: 0 }), false)
})

test('give_item reports confirmed_picked_up when playerCollect fires for recipient', async () => {
  const target = { id: 42, username: 'Steve', position: new Vec3(5, 64, 0) }
  const { bot } = createGiveBot({
    inventory: [{ type: 924, name: 'stone_pickaxe', count: 1 }],
    playerEntity: target,
    async tossBehavior(b, items) {
      items.length = 0
      setTimeout(() => b.emit('playerCollect', target, {
        name: 'item', getDroppedItem: () => ({ name: 'stone_pickaxe', count: 1 })
      }), 40)
    }
  })
  const outcomes = []
  give.start(
    bot,
    { item: 'stone_pickaxe', player: 'Steve', count: 1 },
    new AbortController().signal,
    (...res) => outcomes.push(res),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 350))
  assert.equal(outcomes[0][0], 'succeeded')
  assert.equal(outcomes[0][2].dropped_count, 1)
  assert.equal(outcomes[0][2].confirmed_received, true)
  assert.equal(outcomes[0][2].delivery_status, 'confirmed_picked_up')
})

test('give_item distinguishes dropped_unconfirmed and rejects self-pickup', async () => {
  const { bot: unconfirmedBot } = createGiveBot({
    inventory: [{ type: 9, name: 'cobblestone', count: 4 }],
    async tossBehavior(b, items) {
      items.length = 0
      b.emit('playerCollect', b.players.Steve.entity, {
        name: 'item', getDroppedItem: () => ({ name: 'oak_log', count: 4 })
      })
    }
  })
  const res1 = []
  give.start(
    unconfirmedBot,
    { item: 'cobblestone', player: 'Steve', count: 4 },
    new AbortController().signal,
    (...r) => res1.push(r),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 3600))
  assert.equal(res1[0][0], 'succeeded')
  assert.equal(res1[0][2].dropped_count, 4)
  assert.equal(res1[0][2].confirmed_received, false)
  assert.equal(res1[0][2].delivery_status, 'dropped_unconfirmed')

  const { bot: selfPickupBot } = createGiveBot({
    inventory: [{ type: 924, name: 'stone_pickaxe', count: 1 }],
    async tossBehavior(_b, items) {
      // Bot drops and accidentally picks it back up before confirmation window closes.
      items[0].count = 0
      setTimeout(() => { items[0].count = 1 }, 60)
    }
  })
  const res2 = []
  give.start(
    selfPickupBot,
    { item: 'stone_pickaxe', player: 'Steve', count: 1 },
    new AbortController().signal,
    (...r) => res2.push(r),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 3600))
  assert.equal(res2[0][0], 'failed')
  assert.equal(res2[0][2].delivery_status, 'failed')
})

test('give_item fails immediately when player missing or inventory insufficient', async () => {
  const { bot } = createGiveBot({ inventory: [], playerEntity: null })
  const res = []
  give.start(
    bot,
    { item: 'stone_pickaxe', player: 'Steve', count: 1 },
    new AbortController().signal,
    (...r) => res.push(r),
    () => {}
  )
  await tick()
  assert.equal(res[0][0], 'failed')
  assert.equal(res[0][2].dropped_count, 0)
})

test('give_item uses aimed block_dig drop when _client.write and equip are available', async () => {
  const packets = []
  const equipped = []
  const target = { id: 42, username: 'Steve', position: new Vec3(5, 64, 0) }
  const { bot, items } = createGiveBot({
    inventory: [{ type: 924, name: 'stone_pickaxe', count: 1 }],
    playerEntity: target
  })
  bot.equip = async entry => {
    equipped.push(entry.name)
    bot.heldItem = entry
  }
  bot._client = {
    write(name, body) {
      packets.push({ name, body })
      if (name === 'block_dig' && body.status === 4) {
        items.length = 0
        setTimeout(() => bot.emit('playerCollect', target, {
        name: 'item', getDroppedItem: () => ({ name: 'stone_pickaxe', count: 1 })
      }), 50)
      }
    }
  }
  const outcomes = []
  give.start(
    bot,
    { item: 'stone_pickaxe', player: 'Steve', count: 1 },
    new AbortController().signal,
    (...r) => outcomes.push(r),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 700))
  assert.deepEqual(equipped, ['stone_pickaxe'])
  assert.equal(packets.length, 1)
  assert.equal(packets[0].name, 'block_dig')
  assert.equal(packets[0].body.status, 4)
  assert.equal(outcomes[0][0], 'succeeded')
  assert.equal(outcomes[0][2].confirmed_received, true)
  assert.equal(outcomes[0][2].delivery_status, 'confirmed_picked_up')
})

test('stack transfer submits once even when the server delays the slot update', async () => {
  const calls = []
  const { bot, items } = createGiveBot({
    inventory: [{ type: 9, name: 'cobblestone', count: 6 }],
    async tossBehavior(b, stacks, id, count) {
      calls.push([id, count])
      setTimeout(() => {
        stacks[0].count -= count
        b.emit('playerCollect', b.players.Steve.entity, {
          getDroppedItem: () => ({ name: 'cobblestone', count })
        })
      }, 420)
    }
  })
  bot.registry.itemsByName.cobblestone.stackSize = 64
  bot._client = { write: () => calls.push('packet') }
  bot.equip = async () => {}
  const [status, , data] = await new Promise(resolve => {
    give.start(bot, { item: 'cobblestone', player: 'Steve', count: 2 },
      new AbortController().signal, (...result) => resolve(result), () => {})
  })
  assert.deepEqual(calls, [[9, 2]])
  assert.equal(status, 'succeeded')
  assert.equal(items[0].count, 4)
  assert.equal(data.confirmed_received, true)
  assert.equal(data.dropped_count, 2)
})

test('a worn unstackable tool is dropped once from its exact inventory slot', async () => {
  const { bot, items } = createGiveBot({
    inventory: [{ type: 924, name: 'stone_pickaxe', count: 1, durabilityUsed: 11 }]
  })
  bot.registry.itemsByName.stone_pickaxe.stackSize = 1
  bot.toss = assert.fail
  bot.equip = assert.fail
  bot._client = { write: assert.fail }
  const slots = []
  bot.tossStack = async item => {
    slots.push(item.slot)
    assert.equal(item.durabilityUsed, 11)
    items.splice(items.indexOf(item), 1)
    bot.emit('playerCollect', bot.players.Steve.entity, { getDroppedItem: () => item })
  }
  const [status, , data] = await new Promise(resolve => {
    give.start(bot, { item: 'stone_pickaxe', player: 'Steve', count: 1 },
      new AbortController().signal, (...result) => resolve(result), () => {})
  })
  assert.deepEqual(slots, [36])
  assert.equal(status, 'succeeded')
  assert.equal(data.confirmed_received, true)
  assert.equal(data.dropped_count, 1)
})
