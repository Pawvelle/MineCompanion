'use strict'

const { Vec3 } = require('vec3')
const { goals } = require('mineflayer-pathfinder')

const BAD_FOODS = new Set([
  'rotten_flesh',
  'spider_eye',
  'pufferfish',
  'poisonous_potato',
  'suspicious_stew',
  'chorus_fruit'
])

const ALWAYS_EDIBLE = new Set([
  'golden_apple',
  'enchanted_golden_apple',
  'chorus_fruit'
])

const TOOL_TIERS = ['wooden', 'stone', 'copper', 'iron', 'golden', 'diamond', 'netherite']

const FUEL_BURN_ITEMS = {
  coal_block: 80,
  blaze_rod: 12,
  coal: 8,
  charcoal: 8,
  stick: 0.5,
  bamboo: 0.25
}

const REPLACEABLE_BLOCKS = new Set([
  'air',
  'cave_air',
  'void_air',
  'short_grass',
  'tall_grass',
  'fern',
  'snow'
])

const PASSABLE_NEIGHBORS = new Set(['air', 'cave_air', 'void_air', 'water', 'flowing_water'])

function validIdentifier(value) {
  return typeof value === 'string' && /^[a-z][a-z0-9_]{1,63}$/.test(value)
}

function validPlayerName(value) {
  return typeof value === 'string' && /^[A-Za-z0-9_]{1,16}$/.test(value)
}

function validCount(value) {
  return Number.isSafeInteger(value) && value >= 1 && value <= 64
}

function fuelScore(name) {
  if (typeof name !== 'string') return 0
  if (Object.hasOwn(FUEL_BURN_ITEMS, name)) return FUEL_BURN_ITEMS[name]
  if (name.endsWith('_planks') || name.endsWith('_log') || name.endsWith('_wood')) return 1.5
  return 0
}

function itemsPerFuel(name) {
  return fuelScore(name)
}

function inventoryItems(bot) {
  return bot.inventory?.items ? bot.inventory.items() : []
}

function countInventory(bot, itemName) {
  let total = 0
  for (const item of inventoryItems(bot)) {
    if (item && item.name === itemName) total += item.count || 0
  }
  return total
}

function countInventoryMatching(bot, namesSet) {
  let total = 0
  for (const item of inventoryItems(bot)) {
    if (item && namesSet.has(item.name)) total += item.count || 0
  }
  return total
}

function getExpectedDrops(bot, blockDef) {
  const names = new Set()
  if (!blockDef) return names
  // 26.1 block metadata omits berries and lists only seeds for some crops.
  const produce = new Map([
    ['sweet_berry_bush', 'sweet_berries'], ['wheat', 'wheat'],
    ['beetroots', 'beetroot'], ['carrots', 'carrot'], ['potatoes', 'potato']
  ])
  if (produce.has(blockDef.name)) return new Set([produce.get(blockDef.name)])
  if (blockDef.name) names.add(blockDef.name)
  const items = bot.registry?.items || {}
  for (const drop of blockDef.drops || []) {
    const id = typeof drop === 'number' ? drop : drop?.id
    if (Number.isInteger(id) && items[id]?.name) {
      names.add(items[id].name)
    }
  }
  return names
}

function toolTierRank(name) {
  if (typeof name !== 'string') return -1
  for (let i = 0; i < TOOL_TIERS.length; i++) {
    if (name.startsWith(TOOL_TIERS[i] + '_')) return i
  }
  return -1
}

function estimateDigTime(bot, block, item) {
  if (typeof block.digTime === 'function') {
    try {
      return block.digTime(
        item ? item.type : null,
        false,
        false,
        false,
        item?.enchants || [],
        bot.entity?.effects || {}
      )
    } catch {
      // Fall through to tier-based ranking when mock block.digTime differs.
    }
  }
  return null
}

function pickFastestItem(bot, block, items) {
  let best = null
  let bestDigTime = Infinity
  let bestTier = -2
  let bestDurability = -1
  for (const item of items) {
    const digTime = estimateDigTime(bot, block, item)
    const tier = toolTierRank(item.name)
    const durability = Number.isFinite(item.maxDurability) && Number.isFinite(item.durabilityUsed)
      ? item.maxDurability - item.durabilityUsed : Infinity
    if (durability <= 0) continue
    if (digTime !== null && Number.isFinite(digTime)) {
      if (digTime < bestDigTime || (digTime === bestDigTime &&
          (tier > bestTier || (tier === bestTier && durability > bestDurability)))) {
        best = item
        bestDigTime = digTime
        bestTier = tier
        bestDurability = durability
      }
    } else if (bestDigTime === Infinity &&
        (tier > bestTier || (tier === bestTier && durability > bestDurability))) {
      best = item
      bestTier = tier
      bestDurability = durability
    }
  }
  return best
}

function findBestTool(bot, block) {
  const items = inventoryItems(bot)
  const harvestTools = block?.harvestTools
  const hasHarvestConstraint = harvestTools && Object.values(harvestTools).some(Boolean)

  if (hasHarvestConstraint) {
    const validTools = items.filter(item => Boolean(harvestTools[String(item.type)]))
    if (validTools.length === 0) {
      return { tool: null, canHarvest: false }
    }
    const tool = pickFastestItem(bot, block, validTools)
    return { tool, canHarvest: tool !== null }
  }

  const baseTime = estimateDigTime(bot, block, null)
  const toolCandidates = items.filter(item => toolTierRank(item.name) >= 0)
  if (toolCandidates.length === 0) return { tool: null, canHarvest: true }

  const fastest = pickFastestItem(bot, block, toolCandidates)
  if (fastest && baseTime !== null) {
    const fastTime = estimateDigTime(bot, block, fastest)
    if (fastTime !== null && fastTime < baseTime) {
      return { tool: fastest, canHarvest: true }
    }
  }

  if (block?.name && (block.name.endsWith('_log') || block.name.endsWith('_planks'))) {
    const axes = toolCandidates.filter(item => item.name.endsWith('_axe'))
    if (axes.length > 0) return { tool: pickFastestItem(bot, block, axes), canHarvest: true }
  }
  if (block?.name && (block.name === 'sand' || block.name === 'dirt' || block.name === 'gravel')) {
    const shovels = toolCandidates.filter(item => item.name.endsWith('_shovel'))
    if (shovels.length > 0) return { tool: pickFastestItem(bot, block, shovels), canHarvest: true }
  }
  return { tool: null, canHarvest: true }
}

function hasExposedFace(bot, pos) {
  const offsets = [
    [1, 0, 0],
    [-1, 0, 0],
    [0, 1, 0],
    [0, -1, 0],
    [0, 0, 1],
    [0, 0, -1]
  ]
  for (const [dx, dy, dz] of offsets) {
    const neighborPos = new Vec3(pos.x + dx, pos.y + dy, pos.z + dz)
    const neighbor = bot.blockAt?.(neighborPos)
    if (!neighbor || neighbor.boundingBox === 'empty' || PASSABLE_NEIGHBORS.has(neighbor.name)) {
      return true
    }
  }
  return false
}

function delay(ms, signal) {
  if (signal?.aborted) return Promise.resolve()
  return new Promise(resolve => {
    const onAbort = () => {
      clearTimeout(timer)
      resolve()
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort)
      resolve()
    }, ms)
    signal?.addEventListener('abort', onAbort, { once: true })
  })
}

function isAirLike(block) {
  if (!block) return false
  if (REPLACEABLE_BLOCKS.has(block.name)) return true
  return block.boundingBox === 'empty' && !block.name.includes('water') && !block.name.includes('lava')
}

function stopMovement(bot) {
  try {
    bot.pathfinder?.setGoal?.(null)
  } catch {}
  try {
    bot.clearControlStates?.()
  } catch {}
}

async function safeGoto(bot, goal, signal, timeoutMs = 10000) {
  if (signal?.aborted) {
    throw new Error('动作已取消。')
  }
  let timedOut = false
  const onAbort = () => stopMovement(bot)
  signal?.addEventListener('abort', onAbort, { once: true })
  const timer = timeoutMs > 0 ? setTimeout(() => {
    timedOut = true
    stopMovement(bot)
  }, timeoutMs) : null
  try {
    await bot.pathfinder.goto(goal)
    signal?.throwIfAborted()
    if (timedOut && !signal?.aborted) {
      throw new Error('寻路超时。')
    }
    if (!signal?.aborted && typeof goal?.isEnd === 'function' && bot.entity?.position) {
      const pos = bot.entity.position
      const floored = pos.floored
        ? pos.floored()
        : new Vec3(Math.floor(pos.x), Math.floor(pos.y), Math.floor(pos.z))
      if (!goal.isEnd(floored)) {
        throw new Error('未能到达目标位置。')
      }
    }
  } finally {
    if (timer) clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
    stopMovement(bot)
  }
}

async function collectNearbyDrops(bot, originPos, expectedNames, signal, initialCount) {
  await delay(300, signal)
  if (signal?.aborted) return
  if (countInventoryMatching(bot, expectedNames) > initialCount) return

  const origin = new Vec3(originPos.x + 0.5, originPos.y + 0.5, originPos.z + 0.5)
  const drops = Object.values(bot.entities || {})
    .filter(entity => {
      if (!entity || entity === bot.entity || !entity.position) return false
      const isItem = entity.name === 'item' || entity.displayName === 'Item'
      if (!isItem) return false
      const dist = Math.hypot(
        entity.position.x - origin.x,
        entity.position.y - origin.y,
        entity.position.z - origin.z
      )
      return dist <= 6
    })
    .sort((a, b) => {
      const da = Math.hypot(a.position.x - origin.x, a.position.y - origin.y, a.position.z - origin.z)
      const db = Math.hypot(b.position.x - origin.x, b.position.y - origin.y, b.position.z - origin.z)
      return da - db
    })
    .slice(0, 3)

  for (const drop of drops) {
    if (signal?.aborted) return
    if (countInventoryMatching(bot, expectedNames) > initialCount) return
    const dy = bot.entity.position.y - drop.position.y
    const radius = dy > 1.5 ? 1 : 0
    const goal = new goals.GoalNear(
      Math.floor(drop.position.x),
      Math.floor(drop.position.y),
      Math.floor(drop.position.z),
      radius
    )
    const dropAbort = new AbortController()
    const relayAbort = () => dropAbort.abort()
    signal?.addEventListener('abort', relayAbort, { once: true })
    const timer = setTimeout(() => {
      dropAbort.abort()
      stopMovement(bot)
    }, 3000)
    try {
      await safeGoto(bot, goal, dropAbort.signal)
    } catch {
      // Drop may despawn or be unreachable; continue to remaining drops.
    } finally {
      clearTimeout(timer)
      signal?.removeEventListener('abort', relayAbort)
    }
    await delay(150, signal)
  }
}

function findPlaceableSpot(bot, maxRadius = 3) {
  const feet = bot.entity?.position?.floored ? bot.entity.position.floored() : new Vec3(
    Math.floor(bot.entity.position.x),
    Math.floor(bot.entity.position.y),
    Math.floor(bot.entity.position.z)
  )
  const candidates = []
  for (let dx = -maxRadius; dx <= maxRadius; dx++) {
    for (let dz = -maxRadius; dz <= maxRadius; dz++) {
      for (let dy = -1; dy <= 1; dy++) {
        if (dx === 0 && dz === 0 && (dy === 0 || dy === 1)) continue
        const dest = new Vec3(feet.x + dx, feet.y + dy, feet.z + dz)
        const dist = Math.hypot(dx, dy, dz)
        if (dist < 1 || dist > maxRadius + 0.5) continue
        const destBlock = bot.blockAt?.(dest)
        const supportPos = new Vec3(dest.x, dest.y - 1, dest.z)
        const supportBlock = bot.blockAt?.(supportPos)
        if (!destBlock || !supportBlock) continue
        if (!isAirLike(destBlock)) continue
        if (supportBlock.boundingBox !== 'block') continue
        candidates.push({ supportBlock, faceVector: new Vec3(0, 1, 0), dest, dist })
      }
    }
  }
  candidates.sort((a, b) => a.dist - b.dist)
  return candidates[0] || null
}

async function findOrPlaceUtilityBlock(bot, blockName, signal, maxDistance = 16) {
  const blockDef = bot.registry?.blocksByName?.[blockName]
  if (!blockDef) {
    return { block: null, placed: false, reason: `未知方块 ${blockName}。` }
  }

  const origin = bot.entity.position
  const foundPositions = bot.findBlocks?.({
    matching: blockDef.id,
    point: origin,
    maxDistance,
    count: 8,
    ...(bot.canSeeBlock ? { useExtraInfo: block => bot.canSeeBlock(block) } : {})
  }) || []

  const sorted = [...foundPositions].sort((a, b) => {
    const da = Math.hypot(a.x - origin.x, a.y - origin.y, a.z - origin.z)
    const db = Math.hypot(b.x - origin.x, b.y - origin.y, b.z - origin.z)
    return da - db
  })

  for (const pos of sorted) {
    if (signal?.aborted) return { block: null, placed: false, reason: '动作已取消。' }
    const dist = Math.hypot(pos.x + 0.5 - origin.x, pos.y + 0.5 - origin.y, pos.z + 0.5 - origin.z)
    if (dist > 3.8) {
      try {
        await safeGoto(bot, new goals.GoalNear(pos.x, pos.y, pos.z, 2), signal)
      } catch {
        continue
      }
    }
    const block = bot.blockAt?.(pos)
    if (block && block.name === blockName && bot.canSeeBlock?.(block) !== false) {
      return { block, placed: false }
    }
  }

  const item = inventoryItems(bot).find(entry => entry.name === blockName)
  if (!item) {
    return { block: null, placed: false, reason: `附近和背包均无可用的 ${blockName}。` }
  }

  const spot = findPlaceableSpot(bot, 3)
  if (!spot) {
    return { block: null, placed: false, reason: `周围没有适合放置 ${blockName} 的空地。` }
  }

  await bot.equip(item, 'hand')
  if (signal?.aborted) return { block: null, placed: false, reason: '动作已取消。' }
  await bot.placeBlock(spot.supportBlock, spot.faceVector)
  await delay(100, signal)
  const placedBlock = bot.blockAt?.(spot.dest)
  if (!placedBlock || placedBlock.name !== blockName) {
    return { block: null, placed: false, reason: `放置 ${blockName} 后未确认方块生效。` }
  }
  return { block: placedBlock, placed: true }
}

module.exports = {
  ALWAYS_EDIBLE,
  BAD_FOODS,
  FUEL_BURN_ITEMS,
  collectNearbyDrops,
  countInventory,
  countInventoryMatching,
  delay,
  findBestTool,
  findOrPlaceUtilityBlock,
  findPlaceableSpot,
  fuelScore,
  getExpectedDrops,
  hasExposedFace,
  inventoryItems,
  isAirLike,
  itemsPerFuel,
  safeGoto,
  stopMovement,
  toolTierRank,
  validCount,
  validIdentifier,
  validPlayerName
}
