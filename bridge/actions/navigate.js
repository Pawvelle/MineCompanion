'use strict'

const { goals } = require('mineflayer-pathfinder')

module.exports = {
  name: 'navigate_to',
  continuous: false,
  validate(args) {
    return Object.keys(args).length === 3 && ['x', 'y', 'z'].every(axis =>
      Number.isSafeInteger(args[axis]) && Math.abs(args[axis]) <= 30000000)
  },
  start(bot, { x, y, z }, signal, complete) {
    const goal = new goals.GoalBlock(x, y, z)
    const position = () => {
      const { x, y, z } = bot.entity.position
      return { x, y, z }
    }
    if (goal.isEnd(bot.entity.position.floored())) {
      complete('succeeded', null, { position: position() })
      return
    }
    signal.addEventListener('abort', () => {
      bot.pathfinder.setGoal(null)
      bot.clearControlStates()
    }, { once: true })
    bot.pathfinder.goto(goal).then(() => {
      if (signal.aborted) return
      if (goal.isEnd(bot.entity.position.floored())) {
        complete('succeeded', null, { position: position() })
      } else {
        complete('failed', '位置尚未达到目标。')
      }
    }, () => {
      if (!signal.aborted) complete('failed', '无法抵达目标位置。')
    })
  }
}
