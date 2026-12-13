'use strict'

const assert = require('node:assert/strict')
const { test } = require('node:test')
const { setImmediate: tick } = require('node:timers/promises')
const { Vec3 } = require('../../bridge/node_modules/vec3')
const craft = require('../../bridge/actions/craft')

function createCraftBot({
  inventory = [],
  hasNearbyTable = false,
  tableSpots = true,
  recipes = {}
} = {}) {
  const items = inventory.map((entry, idx) => ({ slot: 36 + idx, ...entry }))
  const blocks = new Map()
  if (hasNearbyTable) {
    blocks.set('2,64,0', { id: 206, name: 'crafting_table', position: new Vec3(2, 64, 0), boundingBox: 'block' })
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

  const bot = {
    entity: { position: new Vec3(0, 64, 0) },
    currentWindow: null,
    registry: {
      blocksByName: {
        crafting_table: { id: 206, name: 'crafting_table' }
      },
      itemsByName: {
        oak_planks: { id: 36, name: 'oak_planks' },
        stick: { id: 947, name: 'stick' },
        crafting_table: { id: 333, name: 'crafting_table' },
        stone_pickaxe: { id: 924, name: 'stone_pickaxe' },
        diamond_sword: { id: 999, name: 'diamond_sword' }
      }
    },
    inventory: { items: () => items },
    pathfinder: {
      setGoal(g) { bot.lastGoal = g },
      async goto(goal) { bot.entity.position = new Vec3(goal.x, goal.y, goal.z) }
    },
    clearControlStates() { bot.cleared = true },
    closeWindow() { bot.closedWindow = true; bot.currentWindow = null },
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
      if (tableSpots && pos.y === 63) return { name: 'grass_block', boundingBox: 'block', position: pos }
      return { name: 'air', boundingBox: 'empty', position: pos }
    },
    async equip(item) { bot.heldItem = item },
    async placeBlock(support, face) {
      const dest = support.position.plus(face)
      consumeItem('crafting_table', 1)
      blocks.set(`${dest.x},${dest.y},${dest.z}`, {
        id: 206,
        name: 'crafting_table',
        position: dest,
        boundingBox: 'block'
      })
    },
    recipesAll(itemId, _meta, table) {
      return (recipes[itemId] || []).filter(r => !r.requiresTable || Boolean(table))
    },
    recipesFor(itemId, _meta, _min, table) {
      return (recipes[itemId] || []).filter(r => {
        if (r.requiresTable && !table) return false
        return Object.entries(r.inputs).every(([n, c]) => {
          const held = items.find(i => i.name === n)?.count || 0
          return held >= c
        })
      })
    },
    async craft(recipe) {
      for (const [n, c] of Object.entries(recipe.inputs)) {
        if (!consumeItem(n, c)) throw new Error('missing ingredient')
      }
      addItem(recipe.outputName, recipe.outputId, recipe.outputCount)
    }
  }
  return { bot, items }
}

test('craft_item validates strict arguments', () => {
  assert.equal(craft.validate({ item: 'oak_planks', count: 4 }), true)
  assert.equal(craft.validate({ item: 'oak_planks', count: 65 }), false)
  assert.equal(craft.validate({ item: 'oak_planks' }), false)
})

test('craft_item crafts 2x2 inventory recipe and counts output delta', async () => {
  const { bot, items } = createCraftBot({
    inventory: [{ type: 134, name: 'oak_log', count: 2 }],
    recipes: {
      36: [{ requiresTable: false, inputs: { oak_log: 1 }, outputName: 'oak_planks', outputId: 36, outputCount: 4 }]
    }
  })
  const outcomes = []
  craft.start(
    bot,
    { item: 'oak_planks', count: 8 },
    new AbortController().signal,
    (...res) => outcomes.push(res),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 180))
  assert.equal(outcomes[0][0], 'succeeded')
  assert.equal(outcomes[0][2].crafted, 8)
  assert.equal(outcomes[0][2].used_table, false)
  assert.equal(items.find(i => i.name === 'oak_planks').count, 8)
})

test('craft_item auto-places crafting_table from inventory for 3x3 recipes', async () => {
  const { bot, items } = createCraftBot({
    inventory: [
      { type: 333, name: 'crafting_table', count: 1 },
      { type: 9, name: 'cobblestone', count: 3 },
      { type: 947, name: 'stick', count: 2 }
    ],
    recipes: {
      924: [{
        requiresTable: true,
        inputs: { cobblestone: 3, stick: 2 },
        outputName: 'stone_pickaxe',
        outputId: 924,
        outputCount: 1
      }]
    }
  })
  const outcomes = []
  craft.start(
    bot,
    { item: 'stone_pickaxe', count: 1 },
    new AbortController().signal,
    (...res) => outcomes.push(res),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 250))
  assert.equal(outcomes[0][0], 'succeeded')
  assert.equal(outcomes[0][2].used_table, true)
  assert.equal(outcomes[0][2].placed_table, true)
  assert.equal(items.find(i => i.name === 'stone_pickaxe').count, 1)
})

test('craft_item reports requires_table and missing_ingredients distinctly', async () => {
  const { bot: noTableBot } = createCraftBot({
    inventory: [
      { type: 9, name: 'cobblestone', count: 3 },
      { type: 947, name: 'stick', count: 2 }
    ],
    recipes: {
      924: [{
        requiresTable: true,
        inputs: { cobblestone: 3, stick: 2 },
        outputName: 'stone_pickaxe',
        outputId: 924,
        outputCount: 1
      }]
    }
  })
  const res1 = []
  craft.start(noTableBot, { item: 'stone_pickaxe', count: 1 }, new AbortController().signal, (...r) => res1.push(r), () => {})
  await tick()
  assert.equal(res1[0][0], 'failed')
  assert.equal(res1[0][2].requires_table, true)

  const { bot: missingIngBot } = createCraftBot({
    inventory: [{ type: 9, name: 'cobblestone', count: 1 }],
    hasNearbyTable: true,
    recipes: {
      924: [{
        requiresTable: true,
        inputs: { cobblestone: 3, stick: 2 },
        outputName: 'stone_pickaxe',
        outputId: 924,
        outputCount: 1
      }]
    }
  })
  const res2 = []
  craft.start(missingIngBot, { item: 'stone_pickaxe', count: 1 }, new AbortController().signal, (...r) => res2.push(r), () => {})
  await tick()
  assert.equal(res2[0][0], 'failed')
  assert.equal(res2[0][2].missing_ingredients, true)
})
