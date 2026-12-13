'use strict'

const { goals } = require('mineflayer-pathfinder')
const { stopMovement, validIdentifier } = require('./helpers')
const { directions, protectsFooting, staircaseStep, visibleBlock, walkWithRecovery } = require('./terrain')

const allowed = new Set(['target', 'category', 'distance', 'strategy', 'heading', 'relocate'])
const explorations = new WeakMap()
const point = ({ x, y, z }) => ({ x, y, z })

const CATEGORY_BLOCKS = {
  food: ['sweet_berry_bush', 'melon', 'pumpkin', 'wheat', 'carrots', 'potatoes', 'beetroots', 'hay_block', 'red_mushroom', 'brown_mushroom'],
  wood: ['pale_oak_log', 'oak_log', 'birch_log', 'spruce_log', 'dark_oak_log', 'jungle_log', 'acacia_log', 'mangrove_log', 'cherry_log'],
  ore: ['coal_ore', 'deepslate_coal_ore', 'iron_ore', 'deepslate_iron_ore', 'copper_ore', 'deepslate_copper_ore', 'gold_ore', 'deepslate_gold_ore', 'diamond_ore', 'deepslate_diamond_ore'],
  any: ['sweet_berry_bush', 'melon', 'pumpkin', 'wheat', 'carrots', 'oak_log', 'birch_log', 'spruce_log', 'coal_ore', 'iron_ore', 'crafting_table', 'chest']
}
const FOOD_ANIMALS = new Set(['cow', 'pig', 'sheep', 'chicken', 'rabbit'])

function isUsableBlock(bot, block, nearbyFace = false) {
  if (!visibleBlock(bot, block)) return false
  const feet = bot.entity.position.floored()
  const { x, y, z } = block.position
  if (protectsFooting(bot, block.position)) return false
  if (nearbyFace && (y < feet.y - 1 || y > feet.y + 3 ||
      Math.hypot(x - feet.x, z - feet.z) > 3)) return false
  return !(x === feet.x && z === feet.z && y < feet.y)
}

function inspect(bot, target, nearbyFace = false) {
  const id = target && bot.registry.blocksByName[target]?.id
  if (!Number.isInteger(id)) return null
  const [pos] = bot.findBlocks({ matching: id, maxDistance: 16, count: 1, useExtraInfo: b => isUsableBlock(bot, b, nearbyFace) })
  return pos && isUsableBlock(bot, bot.blockAt(pos), nearbyFace) ? point(pos) : null
}

function inspectCategory(bot, category) {
  const discovered = []
  let firstPos = null
  const blockNames = CATEGORY_BLOCKS[category] || []
  const ids = blockNames.map(n => bot.registry.blocksByName[n]?.id).filter(Number.isInteger)
  if (ids.length > 0) {
    const positions = bot.findBlocks({
      matching: ids,
      maxDistance: 16,
      count: 6,
      useExtraInfo: b => isUsableBlock(bot, b, false)
    })
    for (const pos of positions) {
      const block = bot.blockAt(pos)
      if (!block) continue
      const p = point(pos)
      if (!firstPos) firstPos = p
      discovered.push({ kind: 'block', name: block.name, position: p })
    }
  }
  if (category === 'food' || category === 'any') {
    const origin = bot.entity.position
    const animals = Object.values(bot.entities || {})
      .filter(e => e && e !== bot.entity && e.position && FOOD_ANIMALS.has(e.name) && e.position.distanceTo(origin) <= 16)
      .sort((a, b) => a.position.distanceTo(origin) - b.position.distanceTo(origin))
      .slice(0, 4)
    for (const animal of animals) {
      const p = point(animal.position)
      if (!firstPos) firstPos = p
      discovered.push({ kind: 'animal', name: animal.name, position: p })
    }
  }
  return { firstPos, discovered }
}

async function explore(bot, { target, category, distance = 16, strategy = 'surface', heading, relocate = false }, signal) {
  const start = bot.entity.position.clone()
  const position = () => point(bot.entity.position)
  const scanNow = () => {
    if (target) {
      const found = inspect(bot, target, strategy === 'stairs')
      return { found, discovered: found ? [{ kind: 'block', name: target, position: found }] : [] }
    }
    if (category) {
      const { firstPos, discovered } = inspectCategory(bot, category)
      return { found: firstPos, discovered }
    }
    const { discovered } = inspectCategory(bot, 'any')
    return { found: null, discovered }
  }
  const metrics = ({ found, discovered }) => ({
    position: position(),
    moved: bot.entity.position.distanceTo(start),
    found_target: Boolean(found),
    target_position: found,
    ...(discovered.length > 0 ? { discovered } : {})
  })

  const initial = scanNow()
  if (initial.found && !relocate && (target || category !== 'any')) return { ...metrics(initial), strategy }

  const last = explorations.get(bot) ?? 0
  const first = heading ?? last
  explorations.set(bot, (first + 1) % directions.length)
  const ranked = directions.slice(first).concat(directions.slice(0, first))
  if (strategy === 'stairs') {
    const steps = Math.min(distance, 5)
    const trail = [point(start.floored())]
    const deadline = Date.now() + 18000
    for (const direction of ranked) {
      for (let i = 0; i < steps && Date.now() < deadline; i++) {
        signal.throwIfAborted()
        try {
          if (!await staircaseStep(bot, direction, -1, signal)) break
        } catch (error) {
          signal.throwIfAborted()
          // Report actual progress even if the next move failed. Python needs
          // the entry and traversed cells to recover, not a fresh search site.
          const here = bot.entity.position.floored()
          if (trail.length === 1 && here.equals(start.floored())) throw error
          return { ...metrics({ found: null, discovered: [] }), strategy, trail,
            heading: directions.indexOf(direction), code: 'route_interrupted' }
        }
        trail.push(point(bot.entity.position.floored()))
        const found = inspect(bot, target, true)
        if (found) {
          return { ...metrics({ found, discovered: [{ kind: 'block', name: target, position: found }] }), strategy, trail, heading: directions.indexOf(direction) }
        }
      }
      if (trail.length > 1) {
        return { ...metrics({ found: null, discovered: [] }), strategy, trail, heading: directions.indexOf(direction) }
      }
    }
    return null
  }
  const deadline = Date.now() + 21000
  const span = Math.min(distance, 24)
  for (const radius of new Set([span, Math.max(4, Math.floor(span / 2)), 4])) {
    for (const [dx, dz] of ranked) {
      signal.throwIfAborted()
      if (Date.now() >= deadline) return null
      const tx = Math.floor(start.x) + dx * radius
      const tz = Math.floor(start.z) + dz * radius
      try {
        await walkWithRecovery(bot, new goals.GoalXZ(tx, tz), signal, 4000)
      } catch {
        signal.throwIfAborted()
      }
      const result = metrics(scanNow())
      if (result.moved >= 4 || (result.moved >= 2 && result.found_target)) {
        return { ...result, strategy }
      }
    }
  }
  return null
}

module.exports = {
  name: 'explore_area',
  continuous: false,
  validate(args) {
    return Object.keys(args).every(key => allowed.has(key)) &&
      (args.target === undefined || args.target === null || validIdentifier(args.target)) &&
      (args.category === undefined || args.category === null ||
        ['food', 'wood', 'ore', 'any'].includes(args.category)) &&
      (args.distance === undefined ||
        (Number.isSafeInteger(args.distance) && args.distance >= 4 && args.distance <= 64)) &&
      (args.strategy === undefined || ['surface', 'stairs'].includes(args.strategy)) &&
      !(args.strategy === 'stairs' && (args.category === 'ore' || args.target?.endsWith('_ore') || args.target === 'ancient_debris')) &&
      (args.relocate === undefined || typeof args.relocate === 'boolean') &&
      (args.heading === undefined ||
        (Number.isSafeInteger(args.heading) && args.heading >= 0 && args.heading <= 3))
  },
  start(bot, args, signal, complete, registerDrain) {
    const cleanup = () => {
      stopMovement(bot)
      if (bot.targetDigBlock) bot.stopDigging()
    }
    signal.addEventListener('abort', cleanup, { once: true })
    const active = explore(bot, args, signal)
    registerDrain(() => active.catch(() => {}))
    active.then(result => {
      if (signal.aborted) return
      if (result?.code === 'route_interrupted') complete('failed', '阶梯移动受阻。', result)
      else if (result) complete('succeeded', null, result)
      else complete('failed', '周围没有可安全继续的路线。', { code: 'no_safe_route' })
    }, () => {
      if (!signal.aborted) complete('failed', '探索移动受阻。', { code: 'route_interrupted' })
    })
  }
}
