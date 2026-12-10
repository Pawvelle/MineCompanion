'use strict'

const assert = require('node:assert/strict')
const { test } = require('node:test')
const { setImmediate: tick } = require('node:timers/promises')
const { Vec3 } = require('../../bridge/node_modules/vec3')
const collect = require('../../bridge/actions/collect')

function createCollectBot({
  blocks = [],
  exposedKeys = new Set(),
  inventory = [],
  harvestTools = {},
  drops = [134],
  digBehavior = null,
  gotoBehavior = null
} = {}) {
  const blockMap = new Map(blocks.map(b => [`${b.x},${b.y},${b.z}`, { ...b }]))
  const items = inventory.map((entry, idx) => ({ slot: 36 + idx, ...entry }))
  const equipped = []
  const bot = {
    entity: { position: new Vec3(0, 64, 0), effects: {} },
    entities: {},
    heldItem: null,
    targetDigBlock: null,
    registry: {
      blocksByName: {
        oak_log: { id: 49, name: 'oak_log', diggable: true, drops: [134], harvestTools: {} },
        stone: { id: 1, name: 'stone', diggable: true, drops: [9], harvestTools }
      },
      items: {
        134: { id: 134, name: 'oak_log' },
        9: { id: 9, name: 'cobblestone' }
      }
    },
    inventory: {
      items: () => items
    },
    findBlocks({ matching }) {
      const out = []
      for (const b of blockMap.values()) {
        if (b.id === matching) out.push(new Vec3(b.x, b.y, b.z))
      }
      return out
    },
    blockAt(pos) {
      const key = `${pos.x},${pos.y},${pos.z}`
      if (blockMap.has(key)) return blockMap.get(key)
      if (exposedKeys.has(key)) return { name: 'air', boundingBox: 'empty' }
      return { name: 'dirt', boundingBox: 'block' }
    },
    canSeeBlock(block) {
      const p = block.position
      return exposedKeys.has(`${p.x},${p.y + 1},${p.z}`)
    },
    pathfinder: {
      setGoal(goal) { bot.lastGoal = goal },
      async goto(goal) {
        if (gotoBehavior) return gotoBehavior(bot, goal)
        bot.entity.position = new Vec3(goal.x, goal.y, goal.z)
      }
    },
    clearControlStates() { bot.cleared = true },
    async equip(item) {
      equipped.push(item.name)
      bot.heldItem = item
    },
    async dig(block) {
      if (digBehavior) return digBehavior(bot, block, blockMap, items)
      blockMap.delete(`${block.position.x},${block.position.y},${block.position.z}`)
      const dropName = block.name === 'stone' ? 'cobblestone' : block.name
      const existing = items.find(i => i.name === dropName)
      if (existing) existing.count += 1
      else items.push({ slot: 36 + items.length, name: dropName, type: drops[0], count: 1 })
    },
    stopDigging() { bot.stoppedDigging = true },
    equipped
  }
  return { bot, blockMap, items }
}

test('collect_block validates strict arguments', () => {
  assert.equal(collect.validate({ block: 'oak_log', count: 4 }), true)
  assert.equal(collect.validate({ block: 'oak_log', count: 0 }), false)
  assert.equal(collect.validate({ block: 'OakLog', count: 1 }), false)
  assert.equal(collect.validate({ block: 'oak_log', count: 1, extra: true }), false)
})

test('collect_block prioritizes exposed blocks, equips best tool, and collects drops', async () => {
  const blocks = [
    { id: 1, name: 'stone', position: new Vec3(1, 64, 0), x: 1, y: 64, z: 0, harvestTools: { 914: true, 924: true } },
    { id: 1, name: 'stone', position: new Vec3(2, 64, 0), x: 2, y: 64, z: 0, harvestTools: { 914: true, 924: true } }
  ]
  const { bot } = createCollectBot({
    blocks,
    exposedKeys: new Set(['2,65,0']),
    inventory: [
      { type: 914, name: 'wooden_pickaxe', count: 1 },
      { type: 924, name: 'stone_pickaxe', count: 1 }
    ],
    harvestTools: { 914: true, 924: true }
  })
  const outcomes = []
  let drainFn = null
  collect.start(
    bot,
    { block: 'stone', count: 1 },
    new AbortController().signal,
    (...res) => outcomes.push(res),
    fn => { drainFn = fn }
  )
  await new Promise(resolve => setTimeout(resolve, 420))
  assert.equal(typeof drainFn, 'function')
  assert.deepEqual(bot.equipped, ['stone_pickaxe'])
  assert.equal(outcomes.length, 1)
  assert.equal(outcomes[0][0], 'succeeded')
  assert.equal(outcomes[0][2].collected, 1)
  assert.equal(bot.blockAt(new Vec3(1, 64, 0)).name, 'stone')
})

test('collect_block fails with missing_tool when required tool is absent', async () => {
  const blocks = [
    { id: 1, name: 'stone', position: new Vec3(1, 64, 0), x: 1, y: 64, z: 0, harvestTools: { 914: true } }
  ]
  const { bot } = createCollectBot({
    blocks,
    exposedKeys: new Set(['1,65,0']),
    inventory: [],
    harvestTools: { 914: true }
  })
  const outcomes = []
  collect.start(
    bot,
    { block: 'stone', count: 2 },
    new AbortController().signal,
    (...res) => outcomes.push(res),
    () => {}
  )
  await tick()
  assert.equal(outcomes[0][0], 'failed')
  assert.equal(outcomes[0][2].missing_tool, true)
})

test('collect_block returns partial success if tool breaks mid-harvest', async () => {
  const blocks = [
    { id: 1, name: 'stone', position: new Vec3(1, 64, 0), x: 1, y: 64, z: 0, harvestTools: { 914: true } },
    { id: 1, name: 'stone', position: new Vec3(2, 64, 0), x: 2, y: 64, z: 0, harvestTools: { 914: true } }
  ]
  const { bot } = createCollectBot({
    blocks,
    exposedKeys: new Set(['1,65,0', '2,65,0']),
    inventory: [{ type: 914, name: 'wooden_pickaxe', count: 1 }],
    harvestTools: { 914: true },
    async digBehavior(b, block, blockMap, items) {
      blockMap.delete(`${block.position.x},${block.position.y},${block.position.z}`)
      items.push({ slot: 40, name: 'cobblestone', type: 9, count: 1 })
      // Simulate pickaxe breaking on first stone block.
      const idx = items.findIndex(i => i.name === 'wooden_pickaxe')
      if (idx >= 0) items.splice(idx, 1)
    }
  })
  const outcomes = []
  collect.start(
    bot,
    { block: 'stone', count: 3 },
    new AbortController().signal,
    (...res) => outcomes.push(res),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 420))
  assert.equal(outcomes[0][0], 'succeeded')
  assert.equal(outcomes[0][2].collected, 1)
  assert.equal(outcomes[0][2].tool_broken, true)
})

test('collect_block skips unreachable blocks and aborts cleanly via drain', async () => {
  const blocks = [
    { id: 49, name: 'oak_log', position: new Vec3(10, 64, 0), x: 10, y: 64, z: 0 }
  ]
  const { bot } = createCollectBot({
    blocks,
    exposedKeys: new Set(['10,65,0']),
    async gotoBehavior() { throw new Error('noPath') }
  })
  const outcomes = []
  collect.start(
    bot,
    { block: 'oak_log', count: 1 },
    new AbortController().signal,
    (...res) => outcomes.push(res),
    () => {}
  )
  await tick()
  assert.equal(outcomes[0][0], 'failed')
  assert.match(outcomes[0][1], /不可达/)

  const abort = new AbortController()
  let resolveDig
  const { bot: slowBot } = createCollectBot({
    blocks: [{ id: 49, name: 'oak_log', position: new Vec3(1, 64, 0), x: 1, y: 64, z: 0 }],
    exposedKeys: new Set(['1,65,0']),
    digBehavior(b) {
      b.targetDigBlock = blocks[0]
      return new Promise(resolve => { resolveDig = resolve })
    }
  })
  let drainFn
  const abortOutcomes = []
  collect.start(
    slowBot,
    { block: 'oak_log', count: 1 },
    abort.signal,
    (...res) => abortOutcomes.push(res),
    fn => { drainFn = fn }
  )
  await tick()
  abort.abort()
  await drainFn()
  resolveDig()
  await tick()
  assert.equal(slowBot.stoppedDigging, true)
  assert.equal(slowBot.cleared, true)
  assert.equal(abortOutcomes.length, 0)
})

test('collect_block never digs toward an unobserved target', async () => {
  const blocks = [
    { id: 1, name: 'stone', position: new Vec3(2, 62, 0), x: 2, y: 62, z: 0, harvestTools: { 914: true } },
    { id: 3, name: 'dirt', position: new Vec3(2, 63, 0), x: 2, y: 63, z: 0, boundingBox: 'block' },
    { id: 2, name: 'grass_block', position: new Vec3(3, 63, 0), x: 3, y: 63, z: 0, boundingBox: 'block' }
  ]
  const { bot, items } = createCollectBot({
    blocks,
    exposedKeys: new Set(['2,64,0', '3,64,0', '2,65,0']),
    inventory: [{ type: 914, name: 'wooden_pickaxe', count: 1 }],
    harvestTools: { 914: true }
  })
  const dug = []
  const origDig = bot.dig
  bot.dig = async block => {
    dug.push(block.name)
    return origDig(block)
  }
  const outcomes = []
  collect.start(
    bot,
    { block: 'stone', count: 1 },
    new AbortController().signal,
    (...res) => outcomes.push(res),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 420))
  assert.equal(outcomes[0][0], 'failed')
  assert.equal(outcomes[0][2].code, 'resource_unseen')
  assert.deepEqual(dug, [])
  assert.equal(items.some(i => i.name === 'cobblestone'), false)
})
