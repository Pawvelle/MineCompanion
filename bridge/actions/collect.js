'use strict'

const { Vec3 } = require('vec3')
const { goals } = require('mineflayer-pathfinder')
const {
  collectNearbyDrops,
  countInventoryMatching,
  findBestTool,
  getExpectedDrops,
  hasExposedFace,
  isAirLike,
  safeGoto,
  stopMovement,
  validCount,
  validIdentifier
} = require('./helpers')

const posKey = pos => `${pos.x},${pos.y},${pos.z}`

const SOFT_OVERBURDEN = new Set([
  'dirt',
  'grass_block',
  'podzol',
  'coarse_dirt',
  'rooted_dirt',
  'mud',
  'sand',
  'red_sand',
  'gravel',
  'moss_block',
  'clay',
  'snow_block'
])

function distanceToCenter(origin, pos) {
  return Math.hypot(pos.x + 0.5 - origin.x, pos.y + 0.5 - origin.y, pos.z + 0.5 - origin.z)
}

function findShallowBuriedCandidate(bot, positions, origin, failedKeys) {
  const scored = []
  for (const pos of positions) {
    if (failedKeys.has(posKey(pos))) continue
    const overburden = []
    let surfaceY = null
    let valid = true
    for (let dy = 1; dy <= 4; dy++) {
      const abovePos = new Vec3(pos.x, pos.y + dy, pos.z)
      const above = bot.blockAt?.(abovePos)
      if (!above || isAirLike(above)) {
        surfaceY = pos.y + dy
        break
      }
      if (!SOFT_OVERBURDEN.has(above.name)) {
        valid = false
        break
      }
      overburden.push(abovePos)
    }
    if (valid && surfaceY !== null && overburden.length > 0) {
      scored.push({ pos, surfaceY, overburden, dist: distanceToCenter(origin, pos) })
    }
  }
  scored.sort((a, b) => a.overburden.length - b.overburden.length || a.dist - b.dist)
  return scored[0] || null
}

async function digWithTimeout(bot, block, signal, timeoutMs = 12000) {
  let timer = null
  const onAbort = () => {
    try {
      if (bot.targetDigBlock) bot.stopDigging?.()
    } catch {}
  }
  signal?.addEventListener('abort', onAbort, { once: true })
  try {
    await Promise.race([
      bot.dig(block, true),
      new Promise((_, reject) => {
        timer = setTimeout(() => {
          onAbort()
          reject(new Error('挖掘超时'))
        }, timeoutMs)
      })
    ])
  } finally {
    if (timer) clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }
}

async function digSoftLayer(bot, blockPos, signal) {
  const block = bot.blockAt?.(blockPos)
  if (!block || isAirLike(block)) return true
  if (!SOFT_OVERBURDEN.has(block.name)) return false
  const { tool } = findBestTool(bot, block)
  if (tool && bot.heldItem?.slot !== tool.slot) {
    await bot.equip(tool, 'hand')
  }
  await digWithTimeout(bot, block, signal, 8000)
  return !signal.aborted
}

async function clearOverburden(bot, candidate, signal) {
  const { pos, surfaceY, overburden } = candidate
  const depth = overburden.length
  const directions = [
    [1, 0],
    [-1, 0],
    [0, 1],
    [0, -1]
  ]

  // Choose an approach direction where the surface rim has standing room without digging under our feet.
  let chosenDir = [1, 0]
  const rimDist = depth + 1
  for (const [dx, dz] of directions) {
    const rimGround = bot.blockAt?.(new Vec3(pos.x + dx * rimDist, surfaceY - 1, pos.z + dz * rimDist))
    const rimHead = bot.blockAt?.(new Vec3(pos.x + dx * rimDist, surfaceY, pos.z + dz * rimDist))
    if (rimGround && rimGround.boundingBox === 'block' && (!rimHead || isAirLike(rimHead))) {
      chosenDir = [dx, dz]
      break
    }
  }

  const [dx, dz] = chosenDir
  const rimX = pos.x + dx * rimDist
  const rimZ = pos.z + dz * rimDist
  // Stand at exact rim block (never on top of the column being dug).
  try {
    await safeGoto(bot, new goals.GoalBlock(rimX, surfaceY, rimZ), signal, 8000)
  } catch {
    await safeGoto(bot, new goals.GoalNear(rimX, surfaceY, rimZ, 1), signal, 8000)
  }
  if (signal.aborted) return

  // Carve a walkable 1-block-per-step staircase from rim down to ty + 1 so pickup and exit never trap the bot.
  for (let step = depth; step >= 1; step--) {
    if (signal.aborted) return
    const colX = pos.x + dx * step
    const colZ = pos.z + dz * step
    const dropLevels = rimDist - step
    let blocked = false
    for (let lvl = 1; lvl <= dropLevels; lvl++) {
      if (signal.aborted) return
      const layerPos = new Vec3(colX, surfaceY - lvl, colZ)
      const ok = await digSoftLayer(bot, layerPos, signal)
      if (!ok) {
        blocked = true
        break
      }
    }
    if (!blocked) {
      const standY = surfaceY - dropLevels
      try {
        await safeGoto(bot, new goals.GoalBlock(colX, standY, colZ), signal, 4000)
      } catch {
        // Continue from current step if stepping forward is obstructed.
      }
    }
  }

  // Clear the overburden directly above the target block while standing one step back.
  for (let i = overburden.length - 1; i >= 0; i--) {
    if (signal.aborted) return
    await digSoftLayer(bot, overburden[i], signal)
  }
}

module.exports = {
  name: 'collect_block',
  continuous: false,
  validate(args) {
    const keys = Object.keys(args)
    return keys.length === 2 && keys.includes('block') && keys.includes('count') &&
      validIdentifier(args.block) && validCount(args.count)
  },
  start(bot, { block: blockName, count }, signal, complete, registerDrain) {
    const cleanup = () => {
      try {
        if (bot.targetDigBlock) bot.stopDigging?.()
      } catch {}
      stopMovement(bot)
    }
    signal.addEventListener('abort', cleanup, { once: true })
    registerDrain(async () => cleanup())

    ;(async () => {
      const blockDef = bot.registry?.blocksByName?.[blockName]
      if (!blockDef || blockDef.diggable === false) {
        complete('failed', `方块 ${blockName} 不存在或不可挖掘。`, { collected: 0 })
        return
      }

      const expectedDrops = getExpectedDrops(bot, blockDef)
      const initialCount = countInventoryMatching(bot, expectedDrops)
      const failedKeys = new Set()
      let minedBlocks = 0
      let gained = 0
      let lastError = null
      let unreachableExposedSkips = 0
      const maxAttempts = Math.max(count * 5, 24)

      for (let attempt = 0; attempt < maxAttempts && !signal.aborted && gained < count; attempt++) {
        const origin = bot.entity.position
        const found = (bot.findBlocks?.({
          matching: blockDef.id,
          point: origin,
          maxDistance: 48,
          count: 128
        }) || []).filter(pos => !failedKeys.has(posKey(pos)))

        if (found.length === 0) break

        const score = pos => {
          const dist = distanceToCenter(origin, pos)
          return dist + Math.abs(pos.y - origin.y) * 1.5
        }
        const surfaceExposed = found
          .filter(pos =>
            pos.y >= Math.floor(origin.y) - 2 &&
            pos.y <= Math.floor(origin.y) + 3 &&
            hasExposedFace(bot, pos)
          )
          .sort((a, b) => score(a) - score(b))

        let targetPos = unreachableExposedSkips < 3 ? (surfaceExposed[0] || null) : null
        let buriedCandidate = null
        if (!targetPos) {
          buriedCandidate = findShallowBuriedCandidate(bot, found, origin, failedKeys)
          if (!buriedCandidate && surfaceExposed[0]) {
            targetPos = surfaceExposed[0]
          } else if (!buriedCandidate) {
            lastError = `附近的 ${blockName} 均被掩埋且无法安全挖掘。`
            break
          } else {
            targetPos = buriedCandidate.pos
          }
        }
        const key = posKey(targetPos)

        let targetBlock = bot.blockAt?.(targetPos)
        if (!targetBlock || targetBlock.name !== blockName) {
          failedKeys.add(key)
          continue
        }

        const toolCheckTarget = targetBlock.harvestTools !== undefined
          ? targetBlock
          : { ...targetBlock, harvestTools: blockDef.harvestTools }
        const { tool, canHarvest } = findBestTool(bot, toolCheckTarget)
        if (!canHarvest) {
          if (gained > 0) {
            complete('succeeded', null, {
              block: blockName,
              collected: gained,
              requested: count,
              mined_blocks: minedBlocks,
              tool_broken: true
            })
            return
          }
          complete('failed', `采集 ${blockName} 缺少合适工具。`, {
            missing_tool: true,
            collected: 0
          })
          return
        }

        if (buriedCandidate) {
          try {
            await clearOverburden(bot, buriedCandidate, signal)
          } catch {
            if (signal.aborted) return
            failedKeys.add(key)
            lastError = `无法清理 ${blockName} 上方土层或路径不可达。`
            continue
          }
        } else if (distanceToCenter(bot.entity.position, targetPos) > 4.2) {
          try {
            await safeGoto(bot, new goals.GoalNear(targetPos.x, targetPos.y, targetPos.z, 3), signal, 8000)
          } catch {
            if (signal.aborted) return
            failedKeys.add(key)
            unreachableExposedSkips += 1
            lastError = `目标 ${blockName} 路径不可达。`
            continue
          }
          if (signal.aborted) return
          const eyeDist = Math.hypot(
            targetPos.x + 0.5 - bot.entity.position.x,
            targetPos.y + 0.5 - (bot.entity.position.y + (bot.entity.eyeHeight ?? 1.62)),
            targetPos.z + 0.5 - bot.entity.position.z
          )
          if (eyeDist > 4.9 && distanceToCenter(bot.entity.position, targetPos) > 4.9) {
            failedKeys.add(key)
            unreachableExposedSkips += 1
            lastError = `目标 ${blockName} 距离过远，无法到达。`
            continue
          }
        }

        targetBlock = bot.blockAt?.(targetPos)
        if (!targetBlock || targetBlock.name !== blockName) {
          failedKeys.add(key)
          lastError = `目标 ${blockName} 已消失。`
          continue
        }

        if (tool && bot.heldItem?.slot !== tool.slot) {
          try {
            await bot.equip(tool, 'hand')
          } catch {
            if (signal.aborted) return
            failedKeys.add(key)
            lastError = `无法装备采集工具 ${tool.name}。`
            continue
          }
        }
        if (signal.aborted) return

        try {
          await digWithTimeout(bot, targetBlock, signal, 12000)
          minedBlocks += 1
        } catch {
          if (signal.aborted) return
          failedKeys.add(key)
          lastError = `挖掘 ${blockName} 失败。`
          continue
        }
        if (signal.aborted) return

        await collectNearbyDrops(bot, targetPos, expectedDrops, signal, initialCount + gained)
        gained = Math.max(0, countInventoryMatching(bot, expectedDrops) - initialCount)
      }

      if (signal.aborted) return
      if (gained > 0) {
        complete('succeeded', null, {
          block: blockName,
          collected: gained,
          requested: count,
          mined_blocks: minedBlocks
        })
      } else if (minedBlocks > 0) {
        complete('failed', `已挖掘 ${blockName}，但背包未增加目标掉落物。`, {
          collected: 0,
          mined_blocks: minedBlocks
        })
      } else {
        complete('failed', lastError || `附近没有找到可采集的 ${blockName}。`, {
          collected: 0
        })
      }
    })().catch(error => {
      if (!signal.aborted) {
        complete('failed', error?.message || `采集 ${blockName} 失败。`, { collected: 0 })
      }
    })
  }
}
