'use strict'

const assert = require('node:assert/strict')
const { test } = require('node:test')
const { setImmediate: tick } = require('node:timers/promises')
const eat = require('../../bridge/actions/eat')

function createEatBot({
  food = 10,
  health = 16,
  inventory = []
} = {}) {
  const items = inventory.map((entry, idx) => ({ slot: 36 + idx, ...entry }))
  const bot = {
    food,
    health,
    registry: {
      foodsByName: {
        bread: { id: 955, name: 'bread', foodPoints: 5, effectiveQuality: 11 },
        rotten_flesh: { id: 990, name: 'rotten_flesh', foodPoints: 4, effectiveQuality: 4.8 },
        golden_apple: { id: 895, name: 'golden_apple', foodPoints: 4, effectiveQuality: 13.6 }
      }
    },
    inventory: { items: () => items },
    pathfinder: { setGoal() {} },
    clearControlStates() { bot.cleared = true },
    deactivateItem() { bot.deactivated = true },
    async equip(item) { bot.heldItem = item },
    async consume() {
      const held = bot.heldItem
      const spec = bot.registry.foodsByName[held.name]
      bot.food = Math.min(20, bot.food + spec.foodPoints)
      held.count -= 1
      if (held.count <= 0) items.splice(items.indexOf(held), 1)
    }
  }
  return { bot, items }
}

test('eat_food validates optional food parameter strictly', () => {
  assert.equal(eat.validate({}), true)
  assert.equal(eat.validate({ food: 'bread' }), true)
  assert.equal(eat.validate({ food: null }), true)
  assert.equal(eat.validate({ food: 'bread', extra: 1 }), false)
})

test('eat_food prefers safe nutritious food over rotten_flesh and updates state', async () => {
  const { bot, items } = createEatBot({
    food: 10,
    inventory: [
      { type: 990, name: 'rotten_flesh', count: 3 },
      { type: 955, name: 'bread', count: 2 }
    ]
  })
  const outcomes = []
  eat.start(
    bot,
    {},
    new AbortController().signal,
    (...res) => outcomes.push(res),
    () => {}
  )
  await new Promise(resolve => setTimeout(resolve, 150))
  assert.equal(outcomes[0][0], 'succeeded')
  assert.equal(outcomes[0][2].food, 'bread')
  assert.equal(outcomes[0][2].food_before, 10)
  assert.equal(outcomes[0][2].food_after, 15)
  assert.equal(outcomes[0][2].consumed, 1)
  assert.equal(items.find(i => i.name === 'bread').count, 1)
})

test('eat_food fails when full or missing food, and deactivates on abort', async () => {
  const { bot: fullBot } = createEatBot({
    food: 20,
    inventory: [{ type: 955, name: 'bread', count: 1 }]
  })
  const res1 = []
  eat.start(fullBot, {}, new AbortController().signal, (...r) => res1.push(r), () => {})
  await tick()
  assert.equal(res1[0][0], 'failed')

  const { bot: emptyBot } = createEatBot({ food: 8, inventory: [] })
  const res2 = []
  eat.start(emptyBot, {}, new AbortController().signal, (...r) => res2.push(r), () => {})
  await tick()
  assert.equal(res2[0][0], 'failed')

  const abort = new AbortController()
  const { bot: slowBot } = createEatBot({
    food: 8,
    inventory: [{ type: 955, name: 'bread', count: 1 }]
  })
  let resolveConsume
  slowBot.consume = () => new Promise(resolve => { resolveConsume = resolve })
  let drainFn
  eat.start(slowBot, {}, abort.signal, assert.fail, fn => { drainFn = fn })
  await tick()
  abort.abort()
  await drainFn()
  resolveConsume()
  await tick()
  assert.equal(slowBot.deactivated, true)
  assert.equal(slowBot.cleared, true)
})
