'use strict'

const { goals } = require('mineflayer-pathfinder')
const { safeGoto, stopMovement, validIdentifier } = require('./helpers')

const ALLOWED_KEYS = new Set(['target', 'distance'])
const DIRECTIONS = [
  [1, 0],
  [0, 1],
  [-1, 0],
  [0, -1],
  [1, 1],
  [-1, 1]
]

module.exports = {
  name: 'explore_area',
  continuous: false,
  validate(args) {
    const keys = Object.keys(args)
    if (!keys.every(key => ALLOWED_KEYS.has(key))) return false
    if (Object.hasOwn(args, 'target') && args.target !== null && !validIdentifier(args.target)) {
      return false
    }
    if (
      Object.hasOwn(args, 'distance') &&
      (!Number.isSafeInteger(args.distance) || args.distance < 4 || args.distance > 48)
    ) {
      return false
    }
    return true
  },
  start(bot, { target = null, distance = 16 }, signal, complete, registerDrain) {
    const cleanup = () => stopMovement(bot)
    signal.addEventListener('abort', cleanup, { once: true })
    registerDrain(async () => cleanup())

    ;(async () => {
      const startPos = {
        x: bot.entity.position.x,
        y: bot.entity.position.y,
        z: bot.entity.position.z
      }
      const targetDef = target ? bot.registry?.blocksByName?.[target] : null

      if (targetDef && typeof bot.findBlocks === 'function') {
        const distant = bot.findBlocks({
          matching: targetDef.id,
          point: bot.entity.position,
          maxDistance: 48,
          count: 16
        })
        if (distant.length > 0) {
          distant.sort((a, b) => {
            const da = Math.hypot(a.x - startPos.x, a.y - startPos.y, a.z - startPos.z)
            const db = Math.hypot(b.x - startPos.x, b.y - startPos.y, b.z - startPos.z)
            return da - db
          })
          for (const pos of distant.slice(0, 3)) {
            if (signal.aborted) return
            try {
              await safeGoto(bot, new goals.GoalNear(pos.x, pos.y, pos.z, 5), signal)
              if (signal.aborted) return
              complete('succeeded', null, {
                position: {
                  x: bot.entity.position.x,
                  y: bot.entity.position.y,
                  z: bot.entity.position.z
                },
                found_target: true,
                target_position: { x: pos.x, y: pos.y, z: pos.z }
              })
              return
            } catch {
              if (signal.aborted) return
            }
          }
        }
      }

      let movedMax = 0
      for (const [dx, dz] of DIRECTIONS) {
        if (signal.aborted) return
        const norm = Math.hypot(dx, dz) || 1
        const tx = Math.round(startPos.x + (dx / norm) * distance)
        const tz = Math.round(startPos.z + (dz / norm) * distance)
        try {
          await safeGoto(bot, new goals.GoalXZ(tx, tz), signal)
        } catch {
          if (signal.aborted) return
          continue
        }
        const cur = bot.entity.position
        const distMoved = Math.hypot(cur.x - startPos.x, cur.z - startPos.z)
        movedMax = Math.max(movedMax, distMoved)
        if (distMoved >= 4) {
          let targetPos = null
          if (targetDef && typeof bot.findBlocks === 'function') {
            const found = bot.findBlocks({
              matching: targetDef.id,
              point: cur,
              maxDistance: 16,
              count: 4
            })
            if (found.length > 0) {
              targetPos = { x: found[0].x, y: found[0].y, z: found[0].z }
            }
          }
          complete('succeeded', null, {
            position: { x: cur.x, y: cur.y, z: cur.z },
            moved: Number(distMoved.toFixed(1)),
            found_target: Boolean(targetPos),
            target_position: targetPos
          })
          return
        }
      }

      if (signal.aborted) return
      complete('failed', '周围方向均被阻挡，无法继续探索。', {
        moved: Number(movedMax.toFixed(1)),
        found_target: false
      })
    })().catch(error => {
      if (!signal.aborted) {
        complete('failed', error?.message || '探索移动失败。', { found_target: false })
      }
    })
  }
}
