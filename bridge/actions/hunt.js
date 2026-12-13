'use strict'

const { goals } = require('mineflayer-pathfinder')
const { collectNearbyDrops, countInventoryMatching, delay, inventoryItems, safeGoto, stopMovement, validCount, validIdentifier } = require('./helpers')

const PASSIVE_FOOD_ANIMALS = new Map([
  ['cow', new Set(['beef', 'cooked_beef'])],
  ['pig', new Set(['porkchop', 'cooked_porkchop'])],
  ['sheep', new Set(['mutton', 'cooked_mutton'])],
  ['chicken', new Set(['chicken', 'cooked_chicken'])],
  ['rabbit', new Set(['rabbit', 'cooked_rabbit'])]
])

const THREATS = new Set([
  'zombie', 'zombie_villager', 'skeleton', 'creeper', 'spider', 'cave_spider',
  'drowned', 'husk', 'stray', 'pillager', 'witch', 'warden'
])

function pickMeleeWeapon(bot) {
  const weapons = inventoryItems(bot).filter(item =>
    typeof item?.name === 'string' &&
    (item.name.endsWith('_sword') || item.name.endsWith('_axe'))
  )
  const order = ['netherite', 'diamond', 'iron', 'stone', 'copper', 'wooden', 'golden']
  weapons.sort((a, b) => {
    const as = a.name.endsWith('_sword') ? 0 : 1
    const bs = b.name.endsWith('_sword') ? 0 : 1
    if (as !== bs) return as - bs
    const ai = order.findIndex(t => a.name.startsWith(t + '_'))
    const bi = order.findIndex(t => b.name.startsWith(t + '_'))
    return (ai === -1 ? 99 : ai) - (bi === -1 ? 99 : bi)
  })
  return weapons[0] || null
}

function isUnsafe(bot) {
  if (typeof bot.health === 'number' && bot.health <= 6) return true
  const origin = bot.entity?.position
  if (!origin) return false
  return Object.values(bot.entities || {}).some(entity =>
    entity && entity !== bot.entity && THREATS.has(entity.name) &&
    entity.position && entity.position.distanceTo(origin) <= 4.5
  )
}

function findNearestAnimal(bot, target, maxDistance, excluded) {
  const origin = bot.entity.position
  const candidates = Object.values(bot.entities || {})
    .filter(entity => {
      if (!entity || entity === bot.entity || !entity.position) return false
      if (excluded.has(entity.id)) return false
      if (!PASSIVE_FOOD_ANIMALS.has(entity.name)) return false
      if (target && entity.name !== target) return false
      return entity.position.distanceTo(origin) <= maxDistance
    })
    .sort((a, b) => a.position.distanceTo(origin) - b.position.distanceTo(origin))
  return candidates[0] || null
}

module.exports = {
  name: 'hunt_food',
  continuous: false,
  validate(args) {
    const allowed = new Set(['target', 'count', 'max_distance'])
    return Object.keys(args).every(k => allowed.has(k)) &&
      (args.target === undefined || args.target === null ||
        (validIdentifier(args.target) && PASSIVE_FOOD_ANIMALS.has(args.target))) &&
      (args.count === undefined || (validCount(args.count) && args.count <= 8)) &&
      (args.max_distance === undefined ||
        (Number.isSafeInteger(args.max_distance) && args.max_distance >= 4 && args.max_distance <= 24))
  },
  start(bot, args, signal, complete, registerDrain) {
    const target = args.target ?? null
    const count = args.count ?? 1
    const maxDistance = args.max_distance ?? 16
    const cleanup = () => stopMovement(bot)
    signal.addEventListener('abort', cleanup, { once: true })

    const work = (async () => {
      const allFoods = new Set()
      if (target) {
        for (const item of PASSIVE_FOOD_ANIMALS.get(target)) allFoods.add(item)
      } else {
        for (const set of PASSIVE_FOOD_ANIMALS.values()) {
          for (const item of set) allFoods.add(item)
        }
      }
      const initialFood = countInventoryMatching(bot, allFoods)
      const excluded = new Set()
      let hunted = 0
      let collected = 0
      const deadline = Date.now() + 25000

      while (!signal.aborted && Date.now() < deadline && collected < count && hunted < count * 2) {
        if (isUnsafe(bot)) {
          if (collected > 0) break
          complete('failed', '附近存在危险或生命过低，已中止狩猎。', {
            code: 'unsafe',
            hunted,
            collected
          })
          return
        }
        const animal = findNearestAnimal(bot, target, maxDistance, excluded)
        if (!animal) break

        const weapon = pickMeleeWeapon(bot)
        if (weapon && bot.heldItem?.slot !== weapon.slot) {
          try {
            await bot.equip(weapon, 'hand')
          } catch {}
        }

        const expected = PASSIVE_FOOD_ANIMALS.get(animal.name) || allFoods
        const beforeKill = countInventoryMatching(bot, expected)
        const killDeadline = Math.min(deadline, Date.now() + 9000)
        let killed = false
        let lastPos = animal.position.clone()

        while (!signal.aborted && Date.now() < killDeadline) {
          if (isUnsafe(bot)) {
            complete('failed', '附近出现危险，已中止狩猎。', { code: 'unsafe', collected })
            return
          }
          const current = bot.entities?.[animal.id]
          if (!current || !current.isValid) {
            killed = true
            break
          }
          if (current !== animal || !PASSIVE_FOOD_ANIMALS.has(current.name)) break
          lastPos = current.position.clone()
          const dist = bot.entity.position.distanceTo(lastPos)
          if (dist > 2.8) {
            try {
              await safeGoto(
                bot,
                new goals.GoalNear(Math.floor(lastPos.x), Math.floor(lastPos.y), Math.floor(lastPos.z), 1),
                signal,
                2500
              )
            } catch {
              if (signal.aborted) return
              break
            }
          }
          if (signal.aborted) return
          if (isUnsafe(bot) || bot.entities?.[animal.id] !== animal) continue
          if (bot.entity.position.distanceTo(lastPos) <= 3.5) {
            stopMovement(bot)
            await bot.attack?.(current)
            await delay(550, signal)
          } else {
            await delay(150, signal)
          }
        }

        if (!killed && bot.entities?.[animal.id]) {
          excluded.add(animal.id)
          continue
        }
        hunted += 1
        await collectNearbyDrops(bot, lastPos.floored(), expected, signal, beforeKill)
        collected = Math.max(0, countInventoryMatching(bot, allFoods) - initialFood)
      }

      if (signal.aborted) return
      if (collected > 0) {
        complete('succeeded', null, { target: target || 'food', hunted, collected })
      } else if (hunted > 0) {
        complete('failed', '击倒动物后暂未拾取到肉类掉落。', {
          code: 'no_drops_collected',
          hunted,
          collected: 0
        })
      } else {
        complete('failed', `附近 ${maxDistance} 格内未发现可安全狩猎的动物。`, {
          code: 'animal_unseen',
          hunted: 0,
          collected: 0
        })
      }
    })().catch(error => {
      if (!signal.aborted) {
        complete('failed', error?.message || '狩猎动作失败。', { code: 'hunt_failed', collected: 0 })
      }
    })
    registerDrain(() => work)
  }
}
