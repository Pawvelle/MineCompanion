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
    for (let dy = 1; dy <= 5; dy++) {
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
    if (valid && surfaceY !== null && overburden.length > 0 && overburden.length <= 3) {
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

function isUnderBotFeet(bot, blockPos) {
  const pos = bot.entity?.position
  if (!pos) return false
  const fx = Math.floor(pos.x)
  const fy = Math.floor(pos.y)
  const fz = Math.floor(pos.z)
  return blockPos.x === fx && blockPos.z === fz && blockPos.y < fy
}

async function digSoftLayer(bot, blockPos, signal) {
  if (isUnderBotFeet(bot, blockPos)) return false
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
  let chosenDir = null
  let rimSurfaceY = surfaceY
  const rimDist = depth + 1
  for (const yOff of [0, -1]) {
    for (const [dx, dz] of directions) {
      const candY = surfaceY + yOff
      const rimGround = bot.blockAt?.(new Vec3(pos.x + dx * rimDist, candY - 1, pos.z + dz * rimDist))
      const rimHead = bot.blockAt?.(new Vec3(pos.x + dx * rimDist, candY, pos.z + dz * rimDist))
      const rimAbove = bot.blockAt?.(new Vec3(pos.x + dx * rimDist, candY + 1, pos.z + dz * rimDist))
      if (
        rimGround &&
        rimGround.boundingBox === 'block' &&
        (!rimHead || isAirLike(rimHead)) &&
        (!rimAbove || isAirLike(rimAbove))
      ) {
        chosenDir = [dx, dz]
        rimSurfaceY = candY
        break
      }
    }
    if (chosenDir) break
  }
  const [dx, dz] = chosenDir || [1, 0]
  const rimPos = new Vec3(pos.x + dx * rimDist, rimSurfaceY, pos.z + dz * rimDist)
  // Stand at exact rim block (never on top of the column being dug).
  await safeGoto(bot, new goals.GoalBlock(rimPos.x, rimPos.y, rimPos.z), signal, 8000)
  if (signal.aborted) return { rimPos }

  // Carve a walkable 1-block-per-step staircase from rim down to ty + 1 so pickup and exit never trap the bot.
  let currentStepY = rimSurfaceY
  for (let step = depth; step >= 1; step--) {
    if (signal.aborted) return { rimPos }
    const colX = pos.x + dx * step
    const colZ = pos.z + dz * step
    const dropLevels = rimDist - step
    const maxAllowedLvl = Math.max(0, surfaceY - (currentStepY - 1))
    const targetLevels = Math.min(dropLevels, maxAllowedLvl)
    await digSoftLayer(bot, new Vec3(colX, surfaceY, colZ), signal)
    let dugLevels = 0
    for (let lvl = 1; lvl <= targetLevels; lvl++) {
      if (signal.aborted) return { rimPos }
      const layerPos = new Vec3(colX, surfaceY - lvl, colZ)
      const ok = await digSoftLayer(bot, layerPos, signal)
      if (!ok) break
      dugLevels = lvl
    }
    if (dugLevels > 0) {
      const standY = surfaceY - dugLevels
      try {
        await safeGoto(bot, new goals.GoalBlock(colX, standY, colZ), signal, 4000)
        currentStepY = standY
      } catch {
        if (depth >= 2) throw new Error('台阶步进受阻。')
        // Continue from current step if stepping forward is obstructed on 1-layer dig.
      }
    }
  }

  if (depth >= 2 && bot.entity?.position && Math.floor(bot.entity.position.y) > pos.y + 2) {
    throw new Error('未能沿台阶靠近目标高度。')
  }

  // Clear the overburden directly above the target block while standing one step back.
  for (let i = overburden.length - 1; i >= 0; i--) {
    if (signal.aborted) return { rimPos }
    await digSoftLayer(bot, overburden[i], signal)
  }
  return { rimPos }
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
      let consecutiveFailures = 0
      let lastRimPos = null
      const recordFailure = (key, message = null) => {
        failedKeys.add(key)
        consecutiveFailures += 1
        if (message) lastError = message
      }
      const startOrigin = bot.entity?.position
        ? new Vec3(bot.entity.position.x, bot.entity.position.y, bot.entity.position.z)
        : null
      const softDeadlineAt = Date.now() + Math.min(98000, Math.max(32000, 15000 + count * 6500))
      const maxAttempts = Math.max(count * 5, 24)
      const exitRimIfNeeded = async (allowStartFallback = false) => {
        const escapeTarget = lastRimPos || (
          allowStartFallback && startOrigin && bot.entity?.position &&
          bot.entity.position.y < startOrigin.y - 1.2
            ? startOrigin
            : null
        )
        if (!escapeTarget) {
          lastRimPos = null
          return
        }
        if (!signal.aborted && bot.entity.position.y < escapeTarget.y - 0.3) {
          try {
            await safeGoto(
              bot,
              new goals.GoalNear(escapeTarget.x, escapeTarget.y, escapeTarget.z, 1),
              signal,
              5000
            )
          } catch {
            // Stay safe if rim walkback fails; pathfinder will try from current spot.
          }
        }
        lastRimPos = null
      }

      for (let attempt = 0; attempt < maxAttempts && !signal.aborted && gained < count; attempt++) {
        if (Date.now() >= softDeadlineAt) {
          lastError = lastError || `采集 ${blockName} 耗时较长，提前结束本轮采集。`
          break
        }
        if (gained === 0 && consecutiveFailures >= 10) {
          break
        }
        const origin = bot.entity.position
        const minDown = 6
        const maxUp = blockName.endsWith('_log') ? 4 : 3
        const minY = Math.floor(origin.y) - minDown
        const maxY = Math.floor(origin.y) + maxUp
        const exposedFound = (bot.findBlocks?.({
          matching: blockDef.id,
          point: origin,
          maxDistance: 36,
          count: 128,
          useExtraInfo: block => {
            if (!block?.position) return false
            if (block.position.y < minY || block.position.y > maxY) return false
            const above = bot.blockAt?.(new Vec3(block.position.x, block.position.y + 1, block.position.z))
            if ((above?.name || '').includes('water')) return false
            return hasExposedFace(bot, block.position)
          }
        }) || []).filter(pos => !failedKeys.has(posKey(pos)))

        const score = pos => {
          const dist = distanceToCenter(origin, pos)
          return dist + Math.abs(pos.y - origin.y) * 2.5
        }
        const surfaceExposed = exposedFound
          .filter(pos =>
            pos.y >= minY &&
            pos.y <= maxY &&
            !(bot.blockAt?.(new Vec3(pos.x, pos.y + 1, pos.z))?.name || '').includes('water') &&
            hasExposedFace(bot, pos)
          )
          .sort((a, b) => score(a) - score(b))

        let targetPos = unreachableExposedSkips < 4 ? (surfaceExposed[0] || null) : null
        let buriedCandidate = null
        if (!targetPos) {
          const buriedFound = (bot.findBlocks?.({
            matching: blockDef.id,
            point: origin,
            maxDistance: 32,
            count: 512
          }) || []).filter(pos => !failedKeys.has(posKey(pos)))
          if (exposedFound.length === 0 && buriedFound.length === 0) break
          buriedCandidate = findShallowBuriedCandidate(bot, buriedFound, origin, failedKeys)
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
          recordFailure(key)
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
            const cleared = await clearOverburden(bot, buriedCandidate, signal)
            lastRimPos = cleared?.rimPos || null
          } catch {
            if (signal.aborted) return
            recordFailure(key, `无法清理 ${blockName} 上方土层或路径不可达。`)
            continue
          }
        } else if (
          distanceToCenter(bot.entity.position, targetPos) > 2.8 ||
          (bot.entity.position.y - targetPos.y) > 1.2
        ) {
          const approachGoal = targetPos.y > bot.entity.position.y + 1.5
            ? new goals.GoalNear(targetPos.x, bot.entity.position.y, targetPos.z, 2)
            : new goals.GoalNear(targetPos.x, targetPos.y, targetPos.z, 1)
          try {
            await safeGoto(bot, approachGoal, signal, 4500)
          } catch {
            if (signal.aborted) return
            unreachableExposedSkips += 1
            recordFailure(key, `目标 ${blockName} 路径不可达。`)
            continue
          }
          if (signal.aborted) return
          const eyeDist = Math.hypot(
            targetPos.x + 0.5 - bot.entity.position.x,
            targetPos.y + 0.5 - (bot.entity.position.y + (bot.entity.eyeHeight ?? 1.62)),
            targetPos.z + 0.5 - bot.entity.position.z
          )
          if (
            (eyeDist > 4.9 && distanceToCenter(bot.entity.position, targetPos) > 4.9) ||
            (bot.entity.position.y - targetPos.y) > 1.2
          ) {
            unreachableExposedSkips += 1
            recordFailure(key, `目标 ${blockName} 距离或落差过大，无法拾取掉落物。`)
            continue
          }
        }

        targetBlock = bot.blockAt?.(targetPos)
        if (!targetBlock || targetBlock.name !== blockName) {
          recordFailure(key, `目标 ${blockName} 已消失。`)
          continue
        }
        if (isUnderBotFeet(bot, targetPos)) {
          recordFailure(key, `目标 ${blockName} 位于脚下，跳过垂直下挖。`)
          continue
        }

        if (tool && bot.heldItem?.slot !== tool.slot) {
          try {
            await bot.equip(tool, 'hand')
          } catch {
            if (signal.aborted) return
            recordFailure(key, `无法装备采集工具 ${tool.name}。`)
            continue
          }
        }
        if (signal.aborted) return

        try {
          await digWithTimeout(bot, targetBlock, signal, 12000)
          minedBlocks += 1
        } catch {
          if (signal.aborted) return
          recordFailure(key, `挖掘 ${blockName} 失败。`)
          continue
        }
        if (signal.aborted) return

        await collectNearbyDrops(bot, targetPos, expectedDrops, signal, initialCount + gained)
        const nextGained = Math.max(0, countInventoryMatching(bot, expectedDrops) - initialCount)
        if (nextGained > gained) consecutiveFailures = 0
        gained = nextGained
        await exitRimIfNeeded(false)
      }

      await exitRimIfNeeded(true)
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
