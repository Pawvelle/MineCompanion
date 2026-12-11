'use strict'

const { goals } = require('mineflayer-pathfinder')
const { stopMovement, validIdentifier } = require('./helpers')
const { directions, protectsFooting, staircaseStep, visibleBlock, walkWithRecovery } = require('./terrain')

const allowed = new Set(['target', 'distance', 'strategy', 'heading', 'relocate'])
const explorations = new WeakMap()
const point = ({ x, y, z }) => ({ x, y, z })

function inspect(bot, target, nearbyFace = false) {
  const id = target && bot.registry.blocksByName[target]?.id
  if (!Number.isInteger(id)) return null
  const feet = bot.entity.position.floored()
  const usable = block => {
    if (!visibleBlock(bot, block)) return false
    const { x, y, z } = block.position
    if (protectsFooting(bot, block.position)) return false
    if (nearbyFace && (y < feet.y - 1 || y > feet.y + 3 ||
        Math.hypot(x - feet.x, z - feet.z) > 3)) return false
    return !(x === feet.x && z === feet.z && y < feet.y)
  }
  const [pos] = bot.findBlocks({ matching: id, maxDistance: 16, count: 1, useExtraInfo: usable })
  return pos && usable(bot.blockAt(pos)) ? point(pos) : null
}

async function explore(bot, { target, distance = 16, strategy = 'surface', heading, relocate = false }, signal) {
  const start = bot.entity.position.clone()
  const position = () => point(bot.entity.position)
  const metrics = found => ({
    position: position(), moved: bot.entity.position.distanceTo(start),
    found_target: Boolean(found), target_position: found
  })
  const initial = inspect(bot, target, strategy === 'stairs')
  if (initial && !relocate) return { ...metrics(initial), strategy }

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
        if (!await staircaseStep(bot, direction, -1, signal)) break
        trail.push(point(bot.entity.position.floored()))
        const found = inspect(bot, target, true)
        if (found) {
          return { ...metrics(found), strategy, trail, heading: directions.indexOf(direction) }
        }
      }
      if (trail.length > 1) {
        return { ...metrics(null), strategy, trail, heading: directions.indexOf(direction) }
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
      const result = metrics(inspect(bot, target))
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
      (args.distance === undefined ||
        (Number.isSafeInteger(args.distance) && args.distance >= 4 && args.distance <= 64)) &&
      (args.strategy === undefined || ['surface', 'stairs'].includes(args.strategy)) &&
      !(args.strategy === 'stairs' && (args.target?.endsWith('_ore') || args.target === 'ancient_debris')) &&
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
      if (result) complete('succeeded', null, result)
      else complete('failed', '周围没有可安全继续的路线。', { code: 'no_safe_route' })
    }, () => {
      if (!signal.aborted) complete('failed', '探索移动受阻。', { code: 'route_interrupted' })
    })
  }
}
