'use strict'

const { Vec3 } = require('vec3')
const { goals } = require('mineflayer-pathfinder')
const { hasExposedFace, safeGoto, stopMovement, validIdentifier } = require('./helpers')

const ALLOWED_KEYS = new Set(['target', 'distance'])
const DIRECTIONS = [
  [1, 0],
  [0, 1],
  [-1, 0],
  [0, -1],
  [1, 1],
  [-1, 1]
]
let dirCursor = 0

function isWaterDest(bot, tx, baseY, tz) {
  if (typeof bot.blockAt !== 'function') return false
  const y0 = Math.floor(baseY)
  for (let dy = 2; dy >= -4; dy--) {
    const blk = bot.blockAt(new Vec3(tx, y0 + dy, tz))
    if (blk?.name?.includes('water')) return true
  }
  return false
}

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
      (!Number.isSafeInteger(args.distance) || args.distance < 4 || args.distance > 64)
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
      const softDeadlineAt = Date.now() + 22000
      const startPos = {
        x: bot.entity.position.x,
        y: bot.entity.position.y,
        z: bot.entity.position.z
      }
      const targetDef = target ? bot.registry?.blocksByName?.[target] : null

      if (targetDef && typeof bot.findBlocks === 'function') {
        const minY = Math.floor(startPos.y) - 6
        const maxY = Math.floor(startPos.y) + 6
        const hasBlockAt = typeof bot.blockAt === 'function'
        const distant = bot.findBlocks({
          matching: targetDef.id,
          point: bot.entity.position,
          maxDistance: 40,
          count: 64,
          ...(hasBlockAt
            ? {
                useExtraInfo: block => {
                  if (!block?.position) return false
                  if (block.position.y < minY || block.position.y > maxY) return false
                  const dist = Math.hypot(
                    block.position.x - startPos.x,
                    block.position.y - startPos.y,
                    block.position.z - startPos.z
                  )
                  if (dist <= 12) return false
                  const above = bot.blockAt(new Vec3(block.position.x, block.position.y + 1, block.position.z))
                  if (above?.name?.includes('water')) return false
                  return hasExposedFace(bot, block.position)
                }
              }
            : {})
        })
        const farTargets = distant
          .filter(pos => {
            const dist = Math.hypot(pos.x - startPos.x, pos.y - startPos.y, pos.z - startPos.z)
            if (dist <= 12) return false
            if (!hasBlockAt) return true
            if (pos.y < minY || pos.y > maxY) return false
            const above = bot.blockAt(new Vec3(pos.x, pos.y + 1, pos.z))
            if (above?.name?.includes('water')) return false
            return hasExposedFace(bot, pos)
          })
          .sort((a, b) => {
            const da = Math.hypot(a.x - startPos.x, a.y - startPos.y, a.z - startPos.z)
            const db = Math.hypot(b.x - startPos.x, b.y - startPos.y, b.z - startPos.z)
            return da - db
          })
        for (const pos of farTargets.slice(0, 3)) {
          if (signal.aborted || Date.now() >= softDeadlineAt) break
          try {
            await safeGoto(bot, new goals.GoalNear(pos.x, pos.y, pos.z, 5), signal, 6000)
            if (signal.aborted) return
            const cur = bot.entity.position
            const moved = Math.hypot(cur.x - startPos.x, cur.z - startPos.z)
            if (moved >= 4) {
              complete('succeeded', null, {
                position: { x: cur.x, y: cur.y, z: cur.z },
                moved: Number(moved.toFixed(1)),
                found_target: true,
                target_position: { x: pos.x, y: pos.y, z: pos.z }
              })
              return
            }
          } catch {
            if (signal.aborted) return
          }
        }
      }

      let movedMax = 0
      const stepDist = Math.min(distance, 24)
      const rotatedDirs = DIRECTIONS.slice(dirCursor).concat(DIRECTIONS.slice(0, dirCursor))
      dirCursor = (dirCursor + 1) % DIRECTIONS.length
      const triedDirs = new Set()
      for (const preferDry of [true, false]) {
        for (const [dx, dz] of rotatedDirs) {
          if (signal.aborted || Date.now() >= softDeadlineAt) break
          const dirKey = `${dx},${dz}`
          if (triedDirs.has(dirKey)) continue
          const norm = Math.hypot(dx, dz) || 1
          const tx = Math.round(startPos.x + (dx / norm) * stepDist)
          const tz = Math.round(startPos.z + (dz / norm) * stepDist)
          if (preferDry && isWaterDest(bot, tx, startPos.y, tz)) continue
          triedDirs.add(dirKey)
          try {
            await safeGoto(bot, new goals.GoalXZ(tx, tz), signal, 6000)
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
