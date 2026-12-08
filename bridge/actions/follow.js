'use strict'

const { goals } = require('mineflayer-pathfinder')

module.exports = {
  name: 'follow',
  continuous: true,
  validate(args) {
    return Object.keys(args).length === 1 && typeof args.player === 'string' &&
      /^[A-Za-z0-9_]{1,16}$/.test(args.player)
  },
  start(bot, { player }, signal, complete) {
    const target = Object.hasOwn(bot.players, player) ? bot.players[player].entity : null
    if (!target || player === bot.username) throw new Error('找不到指定玩家。')

    const gone = entity => {
      if (entity === target) complete('failed', '目标离开了可见范围。')
    }
    const update = result => {
      if (result.status === 'noPath') {
        queueMicrotask(() => complete('failed', '当前没有可通行路线。'))
      }
    }
    bot.on('entityGone', gone)
    bot.on('path_update', update)
    signal.addEventListener('abort', () => {
      bot.off('entityGone', gone)
      bot.off('path_update', update)
      bot.pathfinder.setGoal(null)
      bot.clearControlStates()
    }, { once: true })
    bot.pathfinder.setGoal(new goals.GoalFollow(target, 2), true)
  }
}
