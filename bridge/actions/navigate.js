'use strict'

const { goals } = require('mineflayer-pathfinder')
const { stopMovement } = require('./helpers')
const { clearReturnTrail, navigate, walkWithRecovery } = require('./terrain')

module.exports = {
  name: 'navigate_to',
  continuous: false,
  validate(args) {
    return Object.keys(args).every(key => ['x', 'y', 'z', 'walk_only', 'radius'].includes(key)) &&
      ['x', 'y', 'z'].every(axis => Number.isSafeInteger(args[axis]) &&
        Math.abs(args[axis]) <= 30000000) &&
      (args.walk_only === undefined || typeof args.walk_only === 'boolean') &&
      (args.radius === undefined || (Number.isInteger(args.radius) && args.radius >= 0 &&
        args.radius <= 3 && args.walk_only === true))
  },
  start(bot, { x, y, z, walk_only: walkOnly, radius = 0 }, signal, complete, registerDrain) {
    const goal = radius ? new goals.GoalNear(x, y, z, radius) : new goals.GoalBlock(x, y, z)
    const finish = movement => {
      clearReturnTrail(bot, bot.entity.position)
      const { x, y, z } = bot.entity.position
      complete('succeeded', null, { position: { x, y, z }, movement })
    }
    if (goal.isEnd(bot.entity.position.floored())) {
      finish('walk')
      return
    }
    const cleanup = () => {
      stopMovement(bot)
      if (bot.targetDigBlock) bot.stopDigging()
    }
    signal.addEventListener('abort', cleanup, { once: true })
    const active = walkOnly
      ? walkWithRecovery(bot, goal, signal, 16000)
      : navigate(bot, goal, signal)
    registerDrain?.(() => active.catch(() => {}))
    active.then(movement => {
      if (!signal.aborted) finish(movement)
    }, () => {
      if (!signal.aborted) {
        const { x, y, z } = bot.entity.position
        complete('failed', '无法抵达目标位置。', { code: 'no_safe_route', position: { x, y, z } })
      }
    })
  }
}
