'use strict'

const {
  ALWAYS_EDIBLE,
  BAD_FOODS,
  countInventory,
  delay,
  inventoryItems,
  stopMovement,
  validIdentifier
} = require('./helpers')

function chooseBestFood(bot, requestedFood) {
  const foodsByName = bot.registry?.foodsByName || {}
  const items = inventoryItems(bot)

  if (requestedFood) {
    if (!Object.hasOwn(foodsByName, requestedFood)) {
      return { item: null, reason: `${requestedFood} 不是可食用物品。` }
    }
    const found = items.find(item => item.name === requestedFood && (item.count || 0) > 0)
    if (!found) {
      return { item: null, reason: `背包中没有 ${requestedFood}。` }
    }
    return { item: found, reason: null }
  }

  const edible = items.filter(item => {
    const spec = foodsByName[item.name]
    return Boolean(spec && (item.count || 0) > 0 && (spec.foodPoints > 0 || ALWAYS_EDIBLE.has(item.name)))
  })
  if (edible.length === 0) {
    return { item: null, reason: '背包中没有可食用的食物。' }
  }

  const safe = edible.filter(item => !BAD_FOODS.has(item.name))
  const pool = safe.length > 0 ? safe : edible
  pool.sort((a, b) => {
    const fa = foodsByName[a.name]
    const fb = foodsByName[b.name]
    const qa = fa.effectiveQuality ?? fa.foodPoints ?? 0
    const qb = fb.effectiveQuality ?? fb.foodPoints ?? 0
    if (qb !== qa) return qb - qa
    return (fb.foodPoints ?? 0) - (fa.foodPoints ?? 0)
  })
  return { item: pool[0], reason: null }
}

module.exports = {
  name: 'eat_food',
  continuous: false,
  validate(args) {
    const keys = Object.keys(args)
    if (keys.length === 0) return true
    if (keys.length === 1 && keys[0] === 'food') {
      return args.food === null || validIdentifier(args.food)
    }
    return false
  },
  start(bot, args, signal, complete, registerDrain) {
    const cleanup = () => {
      try {
        bot.deactivateItem?.()
      } catch {}
      stopMovement(bot)
    }
    signal.addEventListener('abort', cleanup, { once: true })
    registerDrain(async () => cleanup())

    ;(async () => {
      const requestedFood = args?.food || null
      const { item: foodItem, reason } = chooseBestFood(bot, requestedFood)
      if (!foodItem) {
        complete('failed', reason, { consumed: 0 })
        return
      }

      if ((bot.food ?? 20) >= 20 && !ALWAYS_EDIBLE.has(foodItem.name)) {
        complete('failed', '当前饥饿值已满，无需进食。', {
          food: foodItem.name,
          food_before: bot.food ?? 20,
          food_after: bot.food ?? 20,
          consumed: 0
        })
        return
      }

      const foodBefore = bot.food ?? null
      const healthBefore = bot.health ?? null
      const countBefore = countInventory(bot, foodItem.name)

      await bot.equip(foodItem, 'hand')
      if (signal.aborted) return

      await bot.consume()
      await delay(100, signal)
      if (signal.aborted) return

      const foodAfter = bot.food ?? null
      const healthAfter = bot.health ?? null
      const countAfter = countInventory(bot, foodItem.name)
      const consumed = Math.max(0, countBefore - countAfter)
      const foodGained = foodBefore !== null && foodAfter !== null && foodAfter > foodBefore

      if (!foodGained && consumed <= 0) {
        complete('failed', `尝试进食 ${foodItem.name} 未生效。`, {
          food: foodItem.name,
          food_before: foodBefore,
          food_after: foodAfter,
          consumed: 0
        })
        return
      }

      complete('succeeded', null, {
        food: foodItem.name,
        food_before: foodBefore,
        food_after: foodAfter,
        health_before: healthBefore,
        health_after: healthAfter,
        consumed
      })
    })().catch(error => {
      if (!signal.aborted) {
        complete('failed', error?.message || '进食失败。', { consumed: 0 })
      }
    })
  }
}
