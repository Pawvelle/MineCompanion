'use strict'

const assert = require('node:assert/strict')
const { test } = require('node:test')
const { setImmediate: tick } = require('node:timers/promises')
const { Vec3 } = require('../../bridge/node_modules/vec3')
const { observe } = require('../../bridge/perception')
const { operations } = require('../../bridge/actions')
const explore = require('../../bridge/actions/explore')
const hunt = require('../../bridge/actions/hunt')

test('perception includes food crops, berry bushes, and edible animals', () => {
  const berryPos = new Vec3(3, 64, 1)
  const bot = {
    entity: { position: new Vec3(0, 64, 0) },
    entities: {
      1: { name: 'cow', position: new Vec3(5, 64, 0) },
      2: { name: 'zombie', position: new Vec3(10, 64, 0) }
    },
    registry: {
      blocksByName: {
        sweet_berry_bush: { id: 901 }
      }
    },
    findBlocks: ({ matching }) => (matching.includes(901) ? [berryPos] : []),
    blockAt: pos => (pos.equals(berryPos) ? { name: 'sweet_berry_bush', position: pos } : null),
    canSeeBlock: () => true
  }
  const snap = observe(bot)
  assert.equal(snap.entities.find(e => e.name === 'cow').edible_source, true)
  assert.equal(snap.entities.find(e => e.name === 'zombie').threat, true)
  assert.equal(snap.resources.some(r => r.name === 'sweet_berry_bush'), true)
})

test('explore_area category=food discovers passive animals and food blocks', async () => {
  assert.equal(explore.validate({ category: 'food', distance: 16 }), true)
  assert.equal(explore.validate({ category: 'invalid_cat' }), false)

  const bot = {
    entity: { position: new Vec3(0, 64, 0) },
    registry: { blocksByName: {} },
    entities: {
      10: { name: 'pig', position: new Vec3(4, 64, 2) }
    },
    findBlocks: () => [],
    clearControlStates() {}
  }
  const res = []
  explore.start(
    bot,
    { category: 'food', distance: 16 },
    new AbortController().signal,
    (...r) => res.push(r),
    () => {}
  )
  await tick()
  assert.equal(res[0][0], 'succeeded')
  assert.equal(res[0][2].found_target, true)
  assert.equal(res[0][2].discovered[0].name, 'pig')
})

test('hunt_food validates passive-only allowlist, hunts safely, and registers on Bridge', async () => {
  assert.equal(operations.has('hunt_food'), true)
  assert.equal(hunt.validate({ target: 'cow', count: 1 }), true)
  assert.equal(hunt.validate({ target: 'villager', count: 1 }), false)
  assert.equal(hunt.validate({ target: 'creeper', count: 1 }), false)

  const inv = [{ name: 'wooden_sword', slot: 0, count: 1 }]
  const pig = { id: 42, name: 'pig', isValid: true, position: new Vec3(2, 64, 0) }
  const bot = {
    health: 20,
    entity: { position: new Vec3(0, 64, 0) },
    entities: { 42: pig },
    inventory: { items: () => inv },
    heldItem: null,
    async equip(item) { bot.heldItem = item },
    pathfinder: {
      setGoal() {},
      async goto(goal) { bot.entity.position = new Vec3(goal.x, 64, goal.z) }
    },
    async attack(entity) {
      entity.isValid = false
      delete bot.entities[entity.id]
      inv.push({ name: 'porkchop', slot: 1, count: 2 })
    },
    clearControlStates() {}
  }
  const done = await new Promise(resolve => {
    hunt.start(
      bot,
      { target: 'pig', count: 1, max_distance: 16 },
      new AbortController().signal,
      (...r) => resolve(r),
      () => {}
    )
  })
  assert.equal(done[0], 'succeeded')
  assert.equal(done[2].collected, 2)
})

test('26.1 harvest counts produce, not seeds, and ore search stays on surface', () => {
  const data = require('../../bridge/node_modules/minecraft-data')('26.1')
  const { getExpectedDrops } = require('../../bridge/actions/helpers')
  for (const [block, item] of [['sweet_berry_bush', 'sweet_berries'], ['wheat', 'wheat'], ['beetroots', 'beetroot']]) {
    assert.deepEqual([...getExpectedDrops({ registry: data }, data.blocksByName[block])], [item])
  }
  assert.equal(explore.validate({ category: 'ore', strategy: 'stairs' }), false)
  assert.equal(hunt.validate({ count: 9 }), false)
})
