'use strict'

const { goals } = require('mineflayer-pathfinder')
const { safeGoto, stopMovement, validIdentifier } = require('./helpers')
const { directions, staircaseStep, visibleBlock } = require('./terrain')

const allowed = new Set(['target', 'distance', 'strategy', 'heading'])
const explorations = new WeakMap()
const point = ({ x, y, z }) => ({ x, y, z })

function inspect(bot, target) {
  const id = target && bot.registry.blocksByName[target]?.id
  if (!Number.isInteger(id)) return null
  const [pos] = bot.findBlocks({
    matching: id, maxDistance: 16, count: 1,
    useExtraInfo: block => visibleBlock(bot, block)
  })
  return pos && visibleBlock(bot, bot.blockAt(pos)) ? point(pos) : null
}

async function explore(bot, { target, distance = 16, strategy = 'surface', heading }, signal) {
  const start = bot.entity.position.clone()
  const position = () => point(bot.entity.position)
  const metrics = found => ({
    position: position(), moved: bot.entity.position.distanceTo(start),
    found_target: Boolean(found), target_position: found
  })
  const initial = inspect(bot, target)
  if (initial) return { ...metrics(initial), strategy }

  const last = explorations.get(bot) ?? 0
  const first = heading ?? last
  explorations.set(bot, (first + 1) % directions.length)
  const ranked = directions.slice(first).concat(directions.slice(0, first))
  if (strategy === 'stairs') {
    const steps = Math.min(distance, 4)
    const trail = [point(start.floored())]
    const deadline = Date.now() + 18000
    for (const direction of ranked) {
      for (let i = 0; i < steps && Date.now() < deadline; i++) {
        signal.throwIfAborted()
        if (!await staircaseStep(bot, direction, -1, signal)) break
        trail.push(point(bot.entity.position.floored()))
        const found = inspect(bot, target)
        if (found) return { ...metrics(found), strategy, trail }
      }
      if (trail.length > 1) return { ...metrics(null), strategy, trail }
    }
    return null
  }
  const deadline = Date.now() + 21000
  for (const [dx, dz] of ranked) {
    signal.throwIfAborted()
    if (Date.now() >= deadline) break
    const tx = Math.floor(start.x) + dx * Math.min(distance, 24)
    const tz = Math.floor(start.z) + dz * Math.min(distance, 24)
    try {
      await safeGoto(bot, new goals.GoalXZ(tx, tz), signal, 4500)
    } catch {
      signal.throwIfAborted()
    }
    const result = metrics(inspect(bot, target))
    if (result.found_target || result.moved >= 4) return { ...result, strategy }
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
