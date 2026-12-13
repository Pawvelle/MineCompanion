'use strict'

const {
  countInventory,
  delay,
  findOrPlaceUtilityBlock,
  stopMovement,
  validCount,
  validIdentifier
} = require('./helpers')

module.exports = {
  name: 'craft_item',
  continuous: false,
  validate(args) {
    const keys = Object.keys(args)
    return keys.length === 2 && keys.includes('item') && keys.includes('count') &&
      validIdentifier(args.item) && validCount(args.count)
  },
  start(bot, { item: itemName, count }, signal, complete, registerDrain) {
    const cleanup = () => {
      stopMovement(bot)
      try {
        if (bot.currentWindow) bot.closeWindow?.(bot.currentWindow)
      } catch {}
    }
    signal.addEventListener('abort', cleanup, { once: true })
    const resetInventoryGrid = async () => {
      if (!Array.isArray(bot.inventory?.slots) || bot.currentWindow) return
      await bot.closeWindow(bot.inventory)
      await delay(120, signal)
    }
    const work = (async () => {
      const itemDef = bot.registry?.itemsByName?.[itemName]
      if (!itemDef) {
        complete('failed', `未知物品 ${itemName}。`, { crafted: 0 })
        return
      }

      const invAll = bot.recipesAll?.(itemDef.id, null, null) || []
      const tableAll = bot.recipesAll?.(itemDef.id, null, true) || []
      if (invAll.length === 0 && tableAll.length === 0) {
        complete('failed', `物品 ${itemName} 不存在配方。`, { crafted: 0 })
        return
      }

      if (bot.inventory?.selectedItem || bot.inventory?.slots?.slice(1, 5).some(Boolean)) {
        await resetInventoryGrid()
      }
      if (signal.aborted) return
      let tableBlock = null
      let placedTable = false
      const invReady = bot.recipesFor?.(itemDef.id, null, 1, null) || []

      if (invReady.length === 0) {
        const anyRequiresTable = tableAll.some(recipe => recipe.requiresTable)
        if (!anyRequiresTable) {
          complete('failed', `合成 ${itemName} 材料不足。`, {
            crafted: 0,
            missing_ingredients: true
          })
          return
        }
        const tableOutcome = await findOrPlaceUtilityBlock(bot, 'crafting_table', signal, 16)
        if (signal.aborted) return
        if (!tableOutcome.block) {
          complete('failed', `合成 ${itemName} 需要工作台，附近和背包均无 crafting_table。`, {
            crafted: 0,
            requires_table: true
          })
          return
        }
        tableBlock = tableOutcome.block
        placedTable = tableOutcome.placed

        const tableReady = bot.recipesFor?.(itemDef.id, null, 1, tableBlock) || []
        if (tableReady.length === 0) {
          complete('failed', `合成 ${itemName} 材料不足。`, {
            crafted: 0,
            missing_ingredients: true
          })
          return
        }
      }

      const initialCount = countInventory(bot, itemName)
      let gained = 0

      for (let iter = 0; iter < 64 && !signal.aborted && gained < count; iter++) {
        const available = bot.recipesFor?.(itemDef.id, null, 1, tableBlock) || []
        if (available.length === 0) break
        try {
          await bot.craft(available[0], 1, tableBlock)
          if (!signal.aborted && !tableBlock) await resetInventoryGrid()
        } catch (error) {
          if (signal.aborted) return
          if (!tableBlock) await resetInventoryGrid()
          gained = Math.max(0, countInventory(bot, itemName) - initialCount)
          if (gained > 0) break
          complete('failed', error?.message || `合成 ${itemName} 失败。`, {
            crafted: 0,
            missing_ingredients: true
          })
          return
        }
        await delay(50, signal)
        gained = Math.max(0, countInventory(bot, itemName) - initialCount)
      }

      if (signal.aborted) return
      if (gained > 0) {
        complete('succeeded', null, {
          item: itemName,
          crafted: gained,
          requested: count,
          used_table: Boolean(tableBlock),
          placed_table: placedTable
        })
      } else {
        complete('failed', `合成 ${itemName} 未产生预期产物。`, {
          crafted: 0,
          missing_ingredients: true
        })
      }
    })().catch(error => {
      if (!signal.aborted) {
        complete('failed', error?.message || `合成 ${itemName} 失败。`, { crafted: 0 })
      }
    })
    registerDrain(() => work)
  }
}
