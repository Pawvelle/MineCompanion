'use strict'

const { goals } = require('mineflayer-pathfinder')
const {
  collectNearbyDrops,
  countInventoryMatching,
  findBestTool,
  getExpectedDrops,
  safeGoto,
  stopMovement,
  validCount,
  validIdentifier
} = require('./helpers')

const seenCode = error => error ? 'no_safe_route' : 'resource_unseen'
const posKey = pos => `${pos.x},${pos.y},${pos.z}`
const CROP_MATURE_AGE = {
  wheat: 7,
  carrots: 7,
  potatoes: 7,
  beetroots: 3,
  sweet_berry_bush: 2
}

function isMatureCrop(block, blockName) {
  const minAge = CROP_MATURE_AGE[blockName]
  if (minAge === undefined) return true
  const rawAge = block?._properties?.age ?? block?.getProperties?.()?.age
  if (rawAge === undefined || rawAge === null) return true
  return Number(rawAge) >= minAge
}

const { clearLeafNear, leaveCanopy, limitDescent, protectsFooting, safeQuarryFace, visibleBlock, walkWithRecovery } = require('./terrain')

function distanceToCenter(origin, pos) {
  return Math.hypot(pos.x + 0.5 - origin.x, pos.y + 0.5 - origin.y, pos.z + 0.5 - origin.z)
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
      bot.dig(block, true, 'raycast'),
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
    let restore
    const work = (async () => {
      const blockDef = bot.registry?.blocksByName?.[blockName]
      if (!blockDef || blockDef.diggable === false) {
        complete('failed', `方块 ${blockName} 不存在或不可挖掘。`, { collected: 0 })
        return
      }

      if (blockName.endsWith('_log')) await leaveCanopy(bot, signal)
      signal.throwIfAborted()
      restore = limitDescent(bot, Math.floor(bot.entity.position.y) - 1)
      const expectedDrops = getExpectedDrops(bot, blockDef)
      const initialCount = countInventoryMatching(bot, expectedDrops)
      const failedKeys = new Set()
      let minedBlocks = 0
      let gained = 0
      let lastError = null
      let consecutiveFailures = 0
      let leafClearances = 0
      const recordFailure = (key, message = null) => {
        failedKeys.add(key)
        consecutiveFailures += 1
        if (message) lastError = message
      }
      const startOrigin = bot.entity.position.clone()
      const softDeadlineAt = Date.now() + Math.min(98000, Math.max(32000, 15000 + count * 6500))
      const maxAttempts = Math.max(count * 5, 24)
      const returnIfBelowStart = async () => {
        if (signal.aborted || bot.entity.position.y >= startOrigin.y - 1.2) return true
        const home = startOrigin.floored()
        try {
          await safeGoto(bot, new goals.GoalBlock(home.x, home.y, home.z), signal, 5000)
          return true
        } catch {
          return false
        }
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
        const seen = (bot.findBlocks({
          matching: blockDef.id, point: origin, maxDistance: 24, count: 16,
          useExtraInfo: block => !isUnderBotFeet(bot, block.position) &&
            !protectsFooting(bot, block.position) && safeQuarryFace(bot, block) && visibleBlock(bot, block) &&
            isMatureCrop(block, blockName)
        })).filter(pos => !failedKeys.has(posKey(pos)) && !isUnderBotFeet(bot, pos) &&
          !protectsFooting(bot, pos) &&
          visibleBlock(bot, bot.blockAt(pos)) &&
          isMatureCrop(bot.blockAt(pos), blockName))
        const score = pos => distanceToCenter(origin, pos) + Math.abs(pos.y - origin.y) * 2.5
        const targetPos = seen.sort((a, b) => score(a) - score(b))[0]
        if (!targetPos) break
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
            const safe = await returnIfBelowStart()
            if (signal.aborted) return
            complete(safe ? 'succeeded' : 'failed', null, {
              block: blockName,
              collected: gained,
              requested: count,
              mined_blocks: minedBlocks,
              tool_broken: true,
              ...(safe ? {} : { code: 'return_blocked' })
            })
            return
          }
          complete('failed', `采集 ${blockName} 缺少合适工具。`, {
            missing_tool: true,
            collected: 0
          })
          return
        }

        if (distanceToCenter(bot.entity.position, targetPos) > 2.8 ||
          (bot.entity.position.y - targetPos.y) > 1.2) {
          let approachGoal
          if (bot.world?.raycast) {
            approachGoal = new goals.GoalLookAtBlock(targetPos, bot.world, {
              reach: 4.5, entityHeight: bot.entity.eyeHeight
            })
            const canReach = approachGoal.isEnd.bind(approachGoal)
            approachGoal.isEnd = node => node.y <= targetPos.y + 1 && canReach(node)
          } else {
            approachGoal = new goals.GoalNear(targetPos.x, targetPos.y, targetPos.z, 1)
          }
          try {
            await walkWithRecovery(bot, approachGoal, signal, 4500)
          } catch {
            if (signal.aborted) return
            if (blockName.endsWith('_log') && leafClearances < 2) {
              leafClearances++
              if (await clearLeafNear(bot, targetPos, signal)) continue
            }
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
            recordFailure(key, `目标 ${blockName} 距离或落差过大，无法拾取掉落物。`)
            continue
          }
        }

        targetBlock = bot.blockAt?.(targetPos)
        if (!targetBlock || targetBlock.name !== blockName || !visibleBlock(bot, targetBlock)) {
          recordFailure(key, `目标 ${blockName} 已消失。`)
          continue
        }
        if (!safeQuarryFace(bot, targetBlock)) {
          recordFailure(key, '采集面附近存在危险或无法确认安全。')
          continue
        }
        if (isUnderBotFeet(bot, targetPos) || protectsFooting(bot, targetPos) ||
          bot.canDigBlock?.(targetBlock) === false) {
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
          if (blockName === 'sweet_berry_bush' && typeof bot.activateBlock === 'function') {
            await bot.activateBlock(targetBlock)
          } else {
            await digWithTimeout(bot, targetBlock, signal, 12000)
          }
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
      }

      const safe = await returnIfBelowStart()
      if (signal.aborted) return
      if (gained > 0) {
        complete(safe ? 'succeeded' : 'failed', safe ? null : '采集后返程受阻。', {
          ...(safe ? {} : { code: 'return_blocked' }),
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
          collected: 0, code: seenCode(lastError)
        })
      }
    })().catch(error => {
      if (!signal.aborted) {
        complete('failed', error?.message || `采集 ${blockName} 失败。`, { collected: 0 })
      }
    }).finally(() => restore?.())
    registerDrain(() => work)
  }
}
