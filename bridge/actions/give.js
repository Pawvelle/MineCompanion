'use strict'

const { Vec3 } = require('vec3')
const { goals } = require('mineflayer-pathfinder')
const {
  countInventory,
  delay,
  inventoryItems,
  safeGoto,
  stopMovement,
  validCount,
  validIdentifier,
  validPlayerName
} = require('./helpers')

async function backoffFromTarget(bot, target, signal) {
  const dx = bot.entity.position.x - target.position.x
  const dz = bot.entity.position.z - target.position.z
  const horiz = Math.hypot(dx, dz)
  const ux = horiz > 0.05 ? dx / horiz : 1
  const uz = horiz > 0.05 ? dz / horiz : 0
  if (typeof bot.blockAt === 'function' && target.position.floored) {
    const anchor = target.position.floored()
    const candidates = []
    for (let x = -2; x <= 2; x++) {
      for (let z = -2; z <= 2; z++) {
        if (Math.hypot(x, z) < 1.75 || Math.hypot(x, z) > 2.3) continue
        const feet = anchor.offset(x, 0, z)
        const head = bot.blockAt(feet.offset(0, 1, 0))
        const body = bot.blockAt(feet)
        const floor = bot.blockAt(feet.offset(0, -1, 0))
        if (head?.boundingBox !== 'empty' || body?.boundingBox !== 'empty' ||
            floor?.boundingBox !== 'block' ||
            /water|lava|magma|fire|cactus|campfire/.test(body.name + head.name + floor.name)) continue
        candidates.push(new goals.GoalBlock(feet.x, feet.y, feet.z))
      }
    }
    if (candidates.length > 0) {
      await safeGoto(bot, new goals.GoalCompositeAny(candidates), signal, 3000)
      return
    }
  }
  await safeGoto(bot, new goals.GoalNear(
    target.position.x + ux * 2, target.position.y, target.position.z + uz * 2, 1
  ), signal, 3000)
}

module.exports = {
  name: 'give_item',
  continuous: false,
  validate(args) {
    const keys = Object.keys(args)
    return keys.length === 3 && keys.includes('item') && keys.includes('player') &&
      keys.includes('count') && validIdentifier(args.item) &&
      validPlayerName(args.player) && validCount(args.count)
  },
  start(bot, { item: itemName, player, count }, signal, complete, registerDrain) {
    let collectListener = null
    const cleanup = () => {
      stopMovement(bot)
      if (collectListener) {
        bot.off?.('playerCollect', collectListener)
        collectListener = null
      }
    }
    signal.addEventListener('abort', cleanup, { once: true })
    registerDrain(async () => cleanup())

    ;(async () => {
      const itemDef = bot.registry?.itemsByName?.[itemName]
      if (!itemDef) {
        complete('failed', `未知物品 ${itemName}。`, {
          dropped_count: 0,
          confirmed_received: false,
          delivery_status: 'failed'
        })
        return
      }

      const heldTotal = countInventory(bot, itemName)
      if (heldTotal < count) {
        complete('failed', `背包中 ${itemName} 数量不足（有 ${heldTotal}/需 ${count}）。`, {
          dropped_count: 0,
          confirmed_received: false,
          delivery_status: 'failed'
        })
        return
      }

      const getTarget = () => (Object.hasOwn(bot.players || {}, player) ? bot.players[player].entity : null)
      let target = getTarget()
      if (!target || player === bot.username) {
        complete('failed', `找不到指定玩家 ${player}。`, {
          dropped_count: 0,
          confirmed_received: false,
          delivery_status: 'failed'
        })
        return
      }

      for (let hop = 0; hop < 2; hop++) {
        target = getTarget()
        if (!target) {
          complete('failed', `玩家 ${player} 离开了可见范围。`, {
            dropped_count: 0,
            confirmed_received: false,
            delivery_status: 'failed'
          })
          return
        }
        const dist = Math.hypot(
          target.position.x - bot.entity.position.x,
          target.position.y - bot.entity.position.y,
          target.position.z - bot.entity.position.z
        )
        if (dist <= 2.4 && dist >= 1.75) break
        try {
          if (dist < 1.75) {
            await backoffFromTarget(bot, target, signal)
            break
          }
          await safeGoto(
            bot,
            new goals.GoalNear(target.position.x, target.position.y, target.position.z, 2),
            signal
          )
        } catch {
          if (signal.aborted) return
          complete('failed', `无法接近玩家 ${player}。`, {
            dropped_count: 0,
            confirmed_received: false,
            delivery_status: 'failed'
          })
          return
        }
      }

      if (signal.aborted) return
      target = getTarget()
      if (!target) {
        complete('failed', `玩家 ${player} 离开了可见范围。`, {
          dropped_count: 0,
          confirmed_received: false,
          delivery_status: 'failed'
        })
        return
      }

      let finalDist = Math.hypot(
        target.position.x - bot.entity.position.x,
        target.position.y - bot.entity.position.y,
        target.position.z - bot.entity.position.z
      )
      if (finalDist < 1.75) {
        try {
          await backoffFromTarget(bot, target, signal)
        } catch {
          // Proceed from current spot if backoff space is blocked.
        }
        if (signal.aborted) return
        finalDist = Math.hypot(
          target.position.x - bot.entity.position.x,
          target.position.y - bot.entity.position.y,
          target.position.z - bot.entity.position.z
        )
      }
      if (finalDist > 4.5) {
        complete('failed', `未能走到玩家 ${player} 身边（当前距离 ${finalDist.toFixed(1)} 格）。`, {
          dropped_count: 0,
          confirmed_received: false,
          delivery_status: 'failed'
        })
        return
      }

      if (typeof bot.lookAt === 'function') {
        const aim = target.position.offset
          ? target.position.offset(0, 0.2, 0)
          : { x: target.position.x, y: target.position.y + 0.2, z: target.position.z }
        await bot.lookAt(aim, true)
        await delay(100, signal)
      }
      if (signal.aborted) return

      let receivedCount = 0
      const received = new Set()
      collectListener = (collector, collected) => {
        if (!collector || !collected || received.has(collected)) return
        const recipient = collector === target || collector.username === player ||
          (target.id !== undefined && collector.id === target.id)
        if (!recipient) return
        let stack
        try {
          stack = collected.getDroppedItem?.()
        } catch {
          // A despawned entity can lack item metadata. Its pickup stays unconfirmed.
          return
        }
        if (stack?.name !== itemName || !Number.isInteger(stack.count) || stack.count <= 0) return
        received.add(collected)
        receivedCount += stack.count
      }
      bot.on?.('playerCollect', collectListener)

      const preCount = countInventory(bot, itemName)
      try {
        // Select exactly one transfer mechanism. A late slot update must never
        // turn a previously submitted drop into another full-stack transfer.
        if (itemDef.stackSize === 1 && count === 1 && typeof bot.tossStack === 'function') {
          // Drop the exact inventory slot, including the tool's damage components.
          const tool = inventoryItems(bot).find(item => item.name === itemName)
          await bot.tossStack(tool)
        } else if ((itemDef.stackSize > 1 || count > 1) && typeof bot.toss === 'function') {
          await bot.toss(itemDef.id, null, count)
        } else if (typeof bot._client?.write === 'function' && typeof bot.equip === 'function') {
          for (let i = 0; i < count && !signal.aborted; i++) {
            const entry = inventoryItems(bot).find(
              item => item.name === itemName || item.type === itemDef.id
            )
            if (!entry) break
            if (bot.heldItem?.slot !== entry.slot) {
              await bot.equip(entry, 'hand')
              await delay(60, signal)
              if (signal.aborted) return
            }
            bot._client.write('block_dig', {
              status: 4,
              location: new Vec3(0, 0, 0),
              face: 0,
              sequence: 0
            })
            await delay(80, signal)
          }
        } else {
          await bot.toss(itemDef.id, null, count)
        }
        await delay(150, signal)
        for (let i = 0; i < 10 && preCount - countInventory(bot, itemName) < count; i++) {
          if (signal.aborted) return
          await delay(100, signal)
        }
      } catch (error) {
        cleanup()
        if (!signal.aborted) {
          complete('failed', error?.message || `丢出 ${itemName} 失败。`, {
            dropped_count: 0,
            confirmed_received: false,
            delivery_status: 'failed'
          })
        }
        return
      }

      if (signal.aborted) return
      const afterDropCount = countInventory(bot, itemName)
      const droppedCount = Math.max(0, preCount - afterDropCount)
      if (droppedCount <= 0) {
        cleanup()
        complete('failed', `未能从背包丢出 ${itemName}。`, {
          dropped_count: 0,
          confirmed_received: false,
          delivery_status: 'failed'
        })
        return
      }

      for (let step = 0; step < 32 && receivedCount < count && !signal.aborted; step++) {
        await delay(100, signal)
      }
      cleanup()
      if (signal.aborted) return

      const postCount = countInventory(bot, itemName)
      const confirmedReceived = receivedCount >= count && preCount - postCount >= count
      if (postCount >= preCount) {
        complete('failed', `丢出的 ${itemName} 被机器人自己拾回，未完成交付。`, {
          dropped_count: 0,
          confirmed_received: false,
          delivery_status: 'failed'
        })
        return
      }

      complete('succeeded', null, {
        item: itemName,
        player,
        dropped_count: droppedCount,
        confirmed_received: confirmedReceived,
        delivery_status: confirmedReceived ? 'confirmed_picked_up' : 'dropped_unconfirmed'
      })
    })().catch(error => {
      cleanup()
      if (!signal.aborted) {
        complete('failed', error?.message || `交付 ${itemName} 失败。`, {
          dropped_count: 0,
          confirmed_received: false,
          delivery_status: 'failed'
        })
      }
    })
  }
}
