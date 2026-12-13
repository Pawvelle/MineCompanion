'use strict'

const { goals } = require('mineflayer-pathfinder')
const { stopMovement } = require('./helpers')
const { recoverDryStep, recoverInWater } = require('./terrain')

const stopAt = 2.5
const startAt = 4
const waitTicks = 240
const retries = 3

const range = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z)

module.exports = {
  name: 'follow',
  continuous: true,
  validate(args) {
    return Object.keys(args).length === 1 && typeof args.player === 'string' &&
      /^[A-Za-z0-9_]{1,16}$/.test(args.player)
  },
  start(bot, { player }, signal, complete, registerDrain) {
    const findTarget = () => Object.hasOwn(bot.players, player) ? bot.players[player].entity : null
    let target = findTarget()
    if (!target || player === bot.username) throw new Error('找不到指定玩家。')

    let moving = false
    let invalidRoute = false
    let lostAt = null
    let tick = 0
    let lastProgress = 0
    let retryAt = 0
    let attempts = 0
    let checkpoint = bot.entity?.position && { ...bot.entity.position }
    let recovery
    let recoveryCancel
    let detourUsed = false

    function advance() {
      moving = true
      invalidRoute = false
      checkpoint = { ...bot.entity?.position }
      lastProgress = tick
      bot.pathfinder.setGoal(new goals.GoalFollow(target, 2), true)
    }

    function wait() {
      if (!moving) return
      moving = false
      stopMovement(bot)
    }

    function gone(entity) {
      if (entity === target) {
        target = null
        lostAt = tick
        recoveryCancel?.abort()
        wait()
      }
    }

    function update(result) {
      if (moving && ['noPath', 'timeout'].includes(result.status)) invalidRoute = true
    }

    function reset(reason) {
      if (moving && reason === 'stuck') invalidRoute = true
    }

    function physicsTick() {
      if (signal.aborted || !bot.entity?.position) return
      tick++
      const visible = findTarget()
      if (!visible) {
        recoveryCancel?.abort()
        wait()
        target = null
        lostAt ??= tick
        if (tick - lostAt >= waitTicks) {
          complete('failed', '我暂时看不到你，先在这里等一下。', { code: 'player_lost' })
        }
        return
      }
      if (target !== visible) {
        target = visible
        lostAt = null
        attempts = 0
        detourUsed = false
        retryAt = tick
        wait()
      }
      if (recovery) return
      const position = bot.entity.position
      const separation = range(position, target.position)
      if (!bot.entity.isInWater && bot.entity.onGround && separation <= stopAt) {
        wait()
        invalidRoute = false
        attempts = 0
        detourUsed = false
        return
      }
      if (moving && checkpoint && range(position, checkpoint) >= 0.7) {
        checkpoint = { ...position }
        lastProgress = tick
        attempts = 0
      }
      if (moving && (invalidRoute || tick - lastProgress >= 65)) {
        wait()
        retryAt = tick + 12
        invalidRoute = true
      }
      if (moving || tick < retryAt) return
      if (!invalidRoute && !bot.entity.isInWater && separation < startAt) return
      if (attempts >= retries) {
        complete('failed', '这段路我暂时走不通，先在这里等你。', { code: 'no_safe_route' })
        return
      }
      attempts++
      if (bot.entity.isInWater || (invalidRoute && !detourUsed)) {
        const action = bot.entity.isInWater ? recoverInWater : recoverDryStep
        if (action === recoverDryStep) detourUsed = true
        recoveryCancel = new AbortController()
        const recoverySignal = AbortSignal.any([signal, recoveryCancel.signal])
        recovery = action(bot, recoverySignal, target.position).catch(() => false)
          .finally(() => {
            recovery = undefined
            recoveryCancel = undefined
            if (!signal.aborted) retryAt = tick
          })
        invalidRoute = true
        return
      }
      advance()
    }

    bot.on('entityGone', gone)
    bot.on('path_update', update)
    bot.on('path_reset', reset)
    bot.on('physicsTick', physicsTick)
    signal.addEventListener('abort', () => {
      bot.off('entityGone', gone)
      bot.off('path_update', update)
      bot.off('path_reset', reset)
      bot.off('physicsTick', physicsTick)
      stopMovement(bot)
    }, { once: true })
    registerDrain?.(async () => { await recovery })
    physicsTick()
  }
}
