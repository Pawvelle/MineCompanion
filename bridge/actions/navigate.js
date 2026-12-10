'use strict'

const { goals } = require('mineflayer-pathfinder')
const { stopMovement } = require('./helpers')
const { navigate } = require('./terrain')

module.exports = {
  name: 'navigate_to',
  continuous: false,
  validate(args) {
    return Object.keys(args).length === 3 && ['x', 'y', 'z'].every(axis =>
      Number.isSafeInteger(args[axis]) && Math.abs(args[axis]) <= 30000000)
  },
  start(bot, { x, y, z }, signal, complete, registerDrain) {
    const goal = new goals.GoalBlock(x, y, z)
    const finish = movement => {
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
    const active = navigate(bot, goal, signal)
    registerDrain?.(() => active.catch(() => {}))
    active.then(movement => {
      if (!signal.aborted) finish(movement)
    }, () => {
      if (!signal.aborted) complete('failed', '无法抵达目标位置。', { code: 'no_safe_route' })
    })
  }
}
