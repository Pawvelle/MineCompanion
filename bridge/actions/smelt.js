'use strict'

const {
  countInventory,
  delay,
  findOrPlaceUtilityBlock,
  fuelScore,
  inventoryItems,
  itemsPerFuel,
  stopMovement,
  validCount,
  validIdentifier
} = require('./helpers')

const ALLOWED_KEYS = new Set(['input', 'output', 'count', 'fuel'])

function selectFuelItem(bot, preferredFuel) {
  const items = inventoryItems(bot)
  if (preferredFuel) {
    return items.find(item => item.name === preferredFuel && fuelScore(item.name) > 0) || null
  }
  const candidates = items.filter(item => fuelScore(item.name) > 0)
  if (candidates.length === 0) return null
  const rank = name => {
    if (name === 'coal' || name === 'charcoal') return 0
    if (name === 'blaze_rod' || name === 'coal_block') return 1
    if (name === 'stick') return 2
    if (name.endsWith('_planks')) return 3
    if (name.endsWith('_log') || name.endsWith('_wood')) return 4
    return 5
  }
  candidates.sort((a, b) => rank(a.name) - rank(b.name))
  return candidates[0]
}

module.exports = {
  name: 'smelt_item',
  continuous: false,
  validate(args) {
    const keys = Object.keys(args)
    if (keys.length < 3 || keys.length > 4) return false
    if (!keys.every(key => ALLOWED_KEYS.has(key))) return false
    if (!validIdentifier(args.input) || !validIdentifier(args.output) || !validCount(args.count)) {
      return false
    }
    if (Object.hasOwn(args, 'fuel') && args.fuel !== null && !validIdentifier(args.fuel)) {
      return false
    }
    return true
  },
  start(bot, { input, output, count, fuel = null }, signal, complete, registerDrain) {
    let furnace = null
    const closeFurnace = () => {
      try {
        furnace?.close?.()
      } catch {}
      furnace = null
    }
    const cleanup = () => {
      stopMovement(bot)
      closeFurnace()
    }
    signal.addEventListener('abort', cleanup, { once: true })
    registerDrain(async () => cleanup())

    ;(async () => {
      const inputDef = bot.registry?.itemsByName?.[input]
      const outputDef = bot.registry?.itemsByName?.[output]
      if (!inputDef || !outputDef) {
        complete('failed', `未知烧炼物品 ${input} -> ${output}。`, { smelted: 0 })
        return
      }

      const availableInput = countInventory(bot, input)
      if (availableInput <= 0) {
        complete('failed', `背包中缺少待烧炼物品 ${input}。`, {
          smelted: 0,
          missing_ingredients: true
        })
        return
      }

      const furnaceOutcome = await findOrPlaceUtilityBlock(bot, 'furnace', signal, 16)
      if (signal.aborted) return
      if (!furnaceOutcome.block) {
        complete('failed', '附近和背包均未找到可用熔炉 furnace。', {
          smelted: 0,
          requires_furnace: true
        })
        return
      }

      const initialOutput = countInventory(bot, output)
      furnace = await bot.openFurnace(furnaceOutcome.block)
      if (signal.aborted) return

      const hasActiveFuel = () => Boolean(furnace.fuel > 0 || furnace.fuelItem())
      if (!hasActiveFuel() && !selectFuelItem(bot, fuel)) {
        closeFurnace()
        complete('failed', '缺少熔炉燃料（如煤炭、木炭或木板）。', {
          smelted: 0,
          missing_fuel: true
        })
        return
      }

      if (furnace.outputItem() && furnace.outputItem().type !== outputDef.id) {
        await furnace.takeOutput()
      }
      if (furnace.inputItem() && furnace.inputItem().type !== inputDef.id) {
        await furnace.takeInput()
      }

      const existingInput = furnace.inputItem()?.type === inputDef.id ? furnace.inputItem().count : 0
      const toLoad = Math.max(0, Math.min(count - existingInput, availableInput))
      const toSmelt = Math.min(count, existingInput + availableInput)
      if (toLoad > 0) {
        await furnace.putInput(inputDef.id, null, toLoad)
      }

      if (!hasActiveFuel()) {
        const fuelItem = selectFuelItem(bot, fuel)
        if (fuelItem) {
          const perUnit = Math.max(0.25, itemsPerFuel(fuelItem.name))
          const needed = Math.max(1, Math.min(fuelItem.count, Math.ceil(toSmelt / perUnit)))
          await furnace.putFuel(fuelItem.type, null, needed)
        }
      }

      let takenOutput = 0
      let gained = Math.max(0, countInventory(bot, output) - initialOutput)
      let lastError = null
      let lastProgressAt = Date.now()
      let lastFuelLoadAt = Date.now()
      let lastSignature = ''

      while (!signal.aborted && gained < toSmelt) {
        await delay(400, signal)
        if (signal.aborted) return

        const outItem = furnace.outputItem()
        if (outItem && outItem.type === outputDef.id) {
          const remaining = toSmelt - gained
          if (outItem.count >= remaining || !furnace.inputItem() || outItem.count >= 1) {
            const taken = await furnace.takeOutput()
            takenOutput += taken?.count || outItem.count || 1
            await delay(50, signal)
            gained = Math.max(takenOutput, countInventory(bot, output) - initialOutput)
            lastProgressAt = Date.now()
            if (gained >= toSmelt) break
          }
        }

        const inItem = furnace.inputItem()
        const fuelItemNow = furnace.fuelItem()
        const sig = `${inItem?.count ?? 0}:${furnace.outputItem()?.count ?? 0}:${furnace.progress ?? 0}:${furnace.fuel ?? 0}:${gained}`
        if (sig !== lastSignature) {
          lastSignature = sig
          lastProgressAt = Date.now()
        }

        if (!inItem && !furnace.outputItem()) {
          break
        }

        if (
          !fuelItemNow &&
          !(furnace.fuel > 0) &&
          !(furnace.progress > 0) &&
          Date.now() - lastFuelLoadAt > 2500
        ) {
          const refill = selectFuelItem(bot, fuel)
          if (refill) {
            const perUnit = Math.max(0.25, itemsPerFuel(refill.name))
            const remainingItems = Math.max(1, toSmelt - gained)
            const needed = Math.max(1, Math.min(refill.count, Math.ceil(remainingItems / perUnit)))
            await furnace.putFuel(refill.type, null, needed)
            lastFuelLoadAt = Date.now()
            lastProgressAt = Date.now()
          } else {
            const out = furnace.outputItem()
            if (out && out.type === outputDef.id) {
              const taken = await furnace.takeOutput()
              takenOutput += taken?.count || out.count || 1
              gained = Math.max(takenOutput, countInventory(bot, output) - initialOutput)
            }
            lastError = '缺少熔炉燃料（如煤炭、木炭或木板）。'
            break
          }
        }

        if (Date.now() - lastProgressAt > 16000) {
          lastError = `烧炼 ${output} 超时未见进度。`
          break
        }
      }

      const finalOut = furnace?.outputItem()
      if (!signal.aborted && finalOut?.type === outputDef.id && gained < toSmelt) {
        try {
          const taken = await furnace.takeOutput()
          takenOutput += taken?.count || finalOut.count || 1
        } catch {}
      }

      closeFurnace()
      await delay(150, signal)
      if (signal.aborted) return

      const verifiedGained = Math.max(0, countInventory(bot, output) - initialOutput)
      if (verifiedGained > 0) {
        complete('succeeded', null, {
          input,
          output,
          smelted: verifiedGained,
          requested: count,
          placed_furnace: furnaceOutcome.placed
        })
      } else {
        complete('failed', lastError || `烧炼 ${output} 未获得产物。`, {
          smelted: 0,
          ...(lastError && lastError.includes('燃料') ? { missing_fuel: true } : {})
        })
      }
    })().catch(error => {
      closeFurnace()
      if (!signal.aborted) {
        complete('failed', error?.message || `烧炼 ${output} 失败。`, { smelted: 0 })
      }
    })
  }
}
