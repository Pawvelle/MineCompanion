'use strict'

const assert = require('node:assert/strict')
const { test } = require('node:test')
const { setImmediate: tick } = require('node:timers/promises')
const { Vec3 } = require('../../bridge/node_modules/vec3')
const smelt = require('../../bridge/actions/smelt')

function createSmeltBot({
  inventory = [],
  hasNearbyFurnace = true,
  furnaceTicks = 1
} = {}) {
  const items = inventory.map((entry, idx) => ({ slot: 36 + idx, ...entry }))
  const blocks = new Map()
  if (hasNearbyFurnace) {
    blocks.set('1,64,0', { id: 209, name: 'furnace', position: new Vec3(1, 64, 0), boundingBox: 'block' })
  }
  const addItem = (name, type, count) => {
    const existing = items.find(i => i.name === name)
    if (existing) existing.count += count
    else items.push({ slot: 36 + items.length, name, type, count })
  }
  const consumeItem = (name, count) => {
    const existing = items.find(i => i.name === name)
    if (!existing || existing.count < count) return false
    existing.count -= count
    if (existing.count === 0) items.splice(items.indexOf(existing), 1)
    return true
  }

  let inputSlot = null
  let fuelSlot = null
  let outputSlot = null
  let polls = 0

  const bot = {
    entity: { position: new Vec3(0, 64, 0) },
    registry: {
      blocksByName: { furnace: { id: 209, name: 'furnace' } },
      itemsByName: {
        raw_iron: { id: 817, name: 'raw_iron' },
        iron_ingot: { id: 819, name: 'iron_ingot' },
        coal: { id: 897, name: 'coal' },
        oak_planks: { id: 36, name: 'oak_planks' }
      }
    },
    inventory: { items: () => items },
    pathfinder: {
      setGoal(g) { bot.lastGoal = g },
      async goto(goal) { bot.entity.position = new Vec3(goal.x, goal.y, goal.z) }
    },
    clearControlStates() { bot.cleared = true },
    findBlocks({ matching }) {
      const out = []
      for (const b of blocks.values()) {
        if (b.id === matching) out.push(b.position)
      }
      return out
    },
    blockAt(pos) {
      const key = `${pos.x},${pos.y},${pos.z}`
      if (blocks.has(key)) return blocks.get(key)
      if (pos.y === 63) return { name: 'stone', boundingBox: 'block', position: pos }
      return { name: 'air', boundingBox: 'empty', position: pos }
    },
    async equip(item) { bot.heldItem = item },
    async placeBlock(support, face) {
      const dest = support.position.plus(face)
      consumeItem('furnace', 1)
      blocks.set(`${dest.x},${dest.y},${dest.z}`, {
        id: 209,
        name: 'furnace',
        position: dest,
        boundingBox: 'block'
      })
    },
    async openFurnace() {
      const furnace = {
        fuel: 0,
        progress: 0,
        inputItem() { return inputSlot },
        fuelItem() { return fuelSlot },
        outputItem() {
          polls += 1
          if (inputSlot && fuelSlot && polls >= furnaceTicks) {
            const count = inputSlot.count
            inputSlot = null
            outputSlot = { type: 819, name: 'iron_ingot', count }
          }
          return outputSlot
        },
        async putInput(id, _m, count) {
          consumeItem('raw_iron', count)
          inputSlot = { type: id, name: 'raw_iron', count }
        },
        async putFuel(id, _m, count) {
          const fuelName = id === 897 ? 'coal' : 'oak_planks'
          consumeItem(fuelName, count)
          fuelSlot = { type: id, name: fuelName, count }
          furnace.fuel = 1
        },
        async takeOutput() {
          if (!outputSlot) throw new Error('empty output')
          addItem('iron_ingot', 819, outputSlot.count)
          outputSlot = null
        },
        close() { bot.furnaceClosed = true }
      }
      return furnace
    }
  }
  return { bot, items }
}

test('smelt_item validates arguments strictly', () => {
  assert.equal(smelt.validate({ input: 'raw_iron', output: 'iron_ingot', count: 3 }), true)
  assert.equal(smelt.validate({ input: 'raw_iron', output: 'iron_ingot', count: 3, fuel: 'coal' }), true)
  assert.equal(smelt.validate({ input: 'raw_iron', output: 'iron_ingot', count: 0 }), false)
  assert.equal(smelt.validate({ input: 'raw_iron', count: 1 }), false)
})

test('smelt_item loads input and fuel, waits for output, and collects ingots', async () => {
  const { bot, items } = createSmeltBot({
    inventory: [
      { type: 817, name: 'raw_iron', count: 3 },
      { type: 897, name: 'coal', count: 2 }
    ]
  })
  const outcomes = []
  smelt.start(
    bot,
    { input: 'raw_iron', output: 'iron_ingot', count: 3 },
    new AbortController().signal,
    (...res) => outcomes.push(res),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 800))
  assert.equal(outcomes[0][0], 'succeeded')
  assert.equal(outcomes[0][2].smelted, 3)
  assert.equal(items.find(i => i.name === 'iron_ingot').count, 3)
  assert.equal(bot.furnaceClosed, true)
})

test('smelt_item fails clearly when fuel or furnace is missing', async () => {
  const { bot: noFuelBot } = createSmeltBot({
    inventory: [{ type: 817, name: 'raw_iron', count: 2 }]
  })
  const res1 = []
  smelt.start(noFuelBot, { input: 'raw_iron', output: 'iron_ingot', count: 2 }, new AbortController().signal, (...r) => res1.push(r), () => {})
  await tick()
  assert.equal(res1[0][0], 'failed')
  assert.equal(res1[0][2].missing_fuel, true)

  const { bot: noFurnaceBot } = createSmeltBot({
    inventory: [
      { type: 817, name: 'raw_iron', count: 2 },
      { type: 897, name: 'coal', count: 1 }
    ],
    hasNearbyFurnace: false
  })
  const res2 = []
  smelt.start(noFurnaceBot, { input: 'raw_iron', output: 'iron_ingot', count: 2 }, new AbortController().signal, (...r) => res2.push(r), () => {})
  await tick()
  assert.equal(res2[0][0], 'failed')
  assert.equal(res2[0][2].requires_furnace, true)
})

test('smelt_item counts smelted output synced after furnace close', async () => {
  const { bot, items } = createSmeltBot({
    inventory: [
      { type: 817, name: 'raw_iron', count: 2 },
      { type: 897, name: 'coal', count: 1 }
    ]
  })
  const origOpenFurnace = bot.openFurnace.bind(bot)
  bot.openFurnace = async () => {
    const f = await origOpenFurnace()
    let pendingCount = 0
    f.takeOutput = async () => {
      const slot = f.outputItem()
      pendingCount += slot?.count || 0
      // Simulate Mineflayer 26.1 deferring bot.inventory sync until furnace window closes.
      const itemsIdx = items.findIndex(i => i.name === 'iron_ingot')
      if (itemsIdx >= 0) items.splice(itemsIdx, 1)
      f.inputItem = () => null
      const savedClose = f.close
      f.close = () => {
        savedClose()
        if (pendingCount > 0) {
          items.push({ slot: 45, name: 'iron_ingot', type: 819, count: pendingCount })
          pendingCount = 0
        }
      }
      f.outputItem = () => null
    }
    return f
  }
  const outcomes = []
  smelt.start(
    bot,
    { input: 'raw_iron', output: 'iron_ingot', count: 2 },
    new AbortController().signal,
    (...res) => outcomes.push(res),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 850))
  assert.equal(outcomes[0][0], 'succeeded')
  assert.equal(outcomes[0][2].smelted, 2)
  assert.equal(bot.furnaceClosed, true)
})
