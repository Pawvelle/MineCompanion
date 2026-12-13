'use strict'

const { Vec3 } = require('vec3')
const { Movements, goals } = require('mineflayer-pathfinder')
const { safeGoto, stopMovement, findBestTool, delay } = require('./helpers')

const directions = [[1, 0], [0, 1], [-1, 0], [0, -1]]
const natural = new Set([
  'stone', 'deepslate', 'tuff', 'dirt', 'grass_block', 'coarse_dirt', 'rooted_dirt',
  'granite', 'andesite', 'diorite', 'calcite', 'sandstone', 'netherrack'
])
const hazards = /lava|fire|magma|cactus|powder_snow|sweet_berry|campfire/
const fluid = /water|lava|bubble_column/
const falling = /^(?:red_sand|sand|gravel|suspicious_.*|.*_concrete_powder|.*anvil)$/
const cellKey = p => `${p.x},${p.y},${p.z}`

const returnTrails = new WeakMap()

function rememberStair(bot, from, to) {
  const trail = returnTrails.get(bot) || { entry: from, floors: new Set() }
  for (const feet of [from, to]) trail.floors.add(cellKey(feet.offset(0, -1, 0)))
  while (trail.floors.size > 32) trail.floors.delete(trail.floors.values().next().value)
  returnTrails.set(bot, trail)
}

function protectsFooting(bot, position) {
  return returnTrails.get(bot)?.floors.has(cellKey(position)) === true
}

function clearReturnTrail(bot, position) {
  if (!position || returnTrails.get(bot)?.entry.equals(position.floored())) returnTrails.delete(bot)
}

function walkMovements(bot, minY = -Infinity, maxStepDown = 1) {
  const movements = new Movements(bot)
  movements.canDig = false
  movements.canOpenDoors = false
  movements.allow1by1towers = false
  movements.allowParkour = false
  // Pathfinder counts from feet to the support block for solid landings.
  movements.maxDropDown = maxStepDown + 1
  movements.infiniteLiquidDropdownDistance = false
  movements.liquidCost = 8
  movements.scafoldingBlocks = []
  const getNeighbors = movements.getNeighbors.bind(movements)
  movements.getNeighbors = node => getNeighbors(node).filter(step => {
    if (step.y < minY || node.y - step.y > maxStepDown) return false
    if (node.y - step.y > 1) {
      const landing = new Vec3(step.x, step.y, step.z)
      const [support, body, above] = frame(bot, landing)
      if (!stable(support) || !open(body) || !open(above)) return false
      for (let y = step.y + 2; y <= node.y + 1; y++) {
        if (!open(bot.blockAt(new Vec3(step.x, y, step.z)))) return false
      }
    }
    const [floor, feet, head] = [-1, 0, 1].map(dy => movements.getBlock(step, 0, dy, 0))
    return [floor, feet, head].every(block =>
      block.position && !hazards.test(block.name))
  })
  return movements
}

function limitDescent(bot, minY) {
  const pathfinder = bot.pathfinder
  if (!pathfinder?.setMovements) return () => {}
  const original = pathfinder.movements
  pathfinder.setMovements(walkMovements(bot, minY))
  return () => {
    stopMovement(bot)
    pathfinder.setMovements(original)
  }
}

function frame(bot, feet) {
  return [-1, 0, 1, 2].map(height => bot.blockAt(feet.offset(0, height, 0)))
}

function open(block) {
  return block?.boundingBox === 'empty' && !hazards.test(block.name) && !fluid.test(block.name)
}

function stable(block) {
  return block?.boundingBox === 'block' && !hazards.test(block.name) && !falling.test(block.name)
}

function safeToExcavate(bot, block) {
  if (!block?.diggable || !natural.has(block.name)) return false
  const neighbors = [[0, -1, 0], [0, 1, 0], ...directions.map(([x, z]) => [x, 0, z])]
  return neighbors.every(([dx, dy, dz]) => {
    const adjacent = bot.blockAt(block.position.offset(dx, dy, dz))
    return adjacent && !fluid.test(adjacent.name) && !hazards.test(adjacent.name) &&
      !(dy === 1 && falling.test(adjacent.name))
  })
}

function safeQuarryFace(bot, block) {
  return !returnTrails.has(bot) || !natural.has(block?.name) || safeToExcavate(bot, block)
}

function visibleBlock(bot, block) {
  return Boolean(block && bot.canSeeBlock(block))
}

// Restrict excavation to an adjacent traversable stair. It never takes its heading from ore data.
async function staircaseStep(bot, direction, rise, signal, protectedFloor) {
  const from = bot.entity.position.floored()
  const [dx, dz] = direction
  const to = from.offset(dx, rise, dz)
  const [floor, feet, head, overhead] = frame(bot, to)
  const needed = rise < 0 ? [overhead, head, feet] : [bot.blockAt(from.offset(0, 2, 0)), head, feet]
  if (!stable(floor) || needed.some(block => !open(block) && !safeToExcavate(bot, block))) {
    return false
  }
  const diggable = needed.filter(block => !open(block))
  if (diggable.some(block => protectsFooting(bot, block.position) ||
    block.position.equals(protectedFloor ?? from.offset(0, -1, 0)))) {
    return false
  }
  if (diggable.some(block => !findBestTool(bot, block).canHarvest)) return false

  for (const previous of diggable) {
    signal.throwIfAborted()
    const block = bot.blockAt(previous.position)
    if (open(block)) continue
    if (!safeToExcavate(bot, block) || !bot.canDigBlock(block) || !visibleBlock(bot, block)) {
      return false
    }
    const { canHarvest, tool } = findBestTool(bot, block)
    if (!canHarvest) return false
    if (tool && bot.heldItem?.slot !== tool.slot) await bot.equip(tool, 'hand')
    signal.throwIfAborted()
    await bot.dig(block, true, 'raycast')
    if (!open(bot.blockAt(block.position))) return false
  }
  // A falling player can satisfy GoalBlock before landing. Digging then is
  // slower, and the next ray may still hit the lip of the previous stair.
  if (!stable(bot.blockAt(to.offset(0, -1, 0)))) return false
  signal.throwIfAborted()
  await safeGoto(bot, new goals.GoalBlock(to.x, to.y, to.z), signal, 2500)
  if (rise < 0) rememberStair(bot, from, to)
  for (let tick = 0; bot.entity.onGround === false && tick < 16; tick++) {
    await delay(50, signal)
    signal.throwIfAborted()
  }
  if (bot.entity.onGround === false || !bot.entity.position.floored().equals(to) ||
      !stable(bot.blockAt(to.offset(0, -1, 0)))) throw new Error('未能在台阶上站稳。')
  return true
}

async function scaffoldRoute(bot, goal, signal, timeout) {
  const original = bot.pathfinder.movements
  const origin = bot.entity.position.floored()
  const movements = walkMovements(bot)
  const materials = ['dirt', 'cobblestone', 'cobbled_deepslate', 'netherrack']
  movements.scafoldingBlocks = materials.map(name => bot.registry.itemsByName[name]?.id)
    .filter(Number.isInteger)
  movements.allow1by1towers = true
  movements.placeCost = 8
  const allowed = new Set()
  movements.exclusionAreasPlace.push(block => {
    if (!open(block) || !block.position) return 100
    const { x, y, z } = block.position
    return Math.hypot(x - origin.x, z - origin.z) <= 8 &&
      y >= origin.y - 1 && y <= origin.y + 5 ? 0 : 100
  })
  const result = bot.pathfinder.getPathFromTo(movements, bot.entity.position, goal, {
    timeout: 150, tickTimeout: 40, searchRadius: 14, optimizePath: false
  }).next().value.result
  if (result.status !== 'success') return false
  for (const step of result.path) {
    for (const { x, y, z, dx, dy, dz } of step.toPlace) allowed.add(`${x + dx},${y + dy},${z + dz}`)
  }
  if (allowed.size === 0 || allowed.size > 6) return false
  movements.exclusionAreasPlace.push(block =>
    block.position && allowed.has(cellKey(block.position)) ? 0 : 100)
  // Some moves only add the exclusion cost; forbid those nodes here as well.
  const neighbors = movements.getNeighbors.bind(movements)
  movements.getNeighbors = node => neighbors(node).filter(step => step.toPlace.every(
    ({ x, y, z, dx, dy, dz }) => allowed.has(`${x + dx},${y + dy},${z + dz}`)
  ))
  signal.throwIfAborted()
  // The plugin starts equip/place promises from physicsTick. Keep the action slot
  // until they settle, and recheck permissions immediately before placing.
  const originalEquip = bot.equip
  const originalPlace = bot.placeBlock
  const pending = new Set()
  const track = operation => {
    pending.add(operation)
    operation.then(() => pending.delete(operation), () => pending.delete(operation))
    return operation
  }
  let closed = false
  bot.equip = (...args) => track(originalEquip.apply(bot, args))
  bot.placeBlock = async (reference, face) => {
    const destination = reference.position.plus(face)
    if (closed || signal.aborted || !allowed.has(cellKey(destination)) ||
        !open(bot.blockAt(destination)) || !stable(reference)) {
      throw new Error('放置已停止或地形已改变。')
    }
    await track(originalPlace.call(bot, reference, face))
    allowed.delete(cellKey(destination))
  }
  bot.pathfinder.setMovements(movements)
  try {
    await safeGoto(bot, goal, signal, timeout)
    return true
  } catch {
    signal.throwIfAborted()
    return false
  } finally {
    closed = true
    stopMovement(bot)
    await Promise.allSettled([...pending])
    bot.equip = originalEquip
    bot.placeBlock = originalPlace
    bot.pathfinder.setMovements(original)
  }
}

function waterPassable(block) {
  return block && !hazards.test(block.name) &&
    (open(block) || block.name === 'water' || block.name === 'bubble_column')
}

function reachableBank(bot, stand) {
  const [floor, feet, head] = frame(bot, stand)
  if (!stable(floor) || !open(feet) || !open(head)) return false
  const bank = stand.offset(0.5, 0, 0.5)
  const delta = bank.minus(bot.entity.position)
  // Check the swimmer's line at the surface, including the head clearance.
  for (let i = 0; i < 10; i++) {
    const at = bot.entity.position.plus(delta.scaled(i / 10)).floored()
    at.y = stand.y
    if (at.equals(stand)) break
    const [below, body, above] = frame(bot, at)
    if (!waterPassable(body) || !waterPassable(above)) return false
    if (body.name !== 'water' && below?.name !== 'water') return false
  }
  return true
}

async function recoverInWater(bot, signal, destination) {
  if (!bot.entity?.isInWater || !bot.blockAt || !bot.setControlState || !bot.on) return false
  signal.throwIfAborted()
  const start = bot.entity.position.floored()
  const banks = []
  // Feet may be two blocks below a diagonal bank while treading water.
  for (let dx = -4; dx <= 4; dx++) {
    for (let dz = -4; dz <= 4; dz++) {
      const span = Math.hypot(dx, dz)
      if (!span || span > 4) continue
      for (const rise of [0, 1, 2]) {
        const stand = start.offset(dx, rise, dz)
        if (reachableBank(bot, stand)) banks.push(stand.offset(0.5, 0, 0.5))
      }
    }
  }
  const score = bank => bank.distanceTo(bot.entity.position) +
    (destination ? 0.35 * bank.distanceTo(destination) : 0)
  banks.sort((a, b) => score(a) - score(b))
  const bank = banks[0]
  if (!bank && ![1, 2, 3, 4].every(dy => waterPassable(bot.blockAt(start.offset(0, dy, 0))))) {
    return false
  }

  stopMovement(bot)
  if (bank) await bot.lookAt(bank.offset(0, 1.6, 0), true)
  signal.throwIfAborted()
  return await new Promise(resolve => {
    let ticks = 0
    function finish(progress) {
      clearTimeout(timeout)
      bot.off('physicsTick', check)
      signal.removeEventListener('abort', abort)
      bot.clearControlStates()
      resolve(progress)
    }
    const abort = () => finish(false)
    const timeout = setTimeout(() => finish(false), 1900)
    function check() {
      if (!bot.entity?.position || bot.entity.isInLava || signal.aborted) {
        finish(false)
      } else if (!bot.entity.isInWater && bot.entity.onGround) {
        finish(true)
      } else if (++ticks >= 34) {
        finish(!bot.entity.isInWater || (!bank && bot.entity.position.y >= start.y + 1))
      }
    }
    signal.addEventListener('abort', abort, { once: true })
    bot.on('physicsTick', check)
    bot.setControlState('jump', true)
    if (bank) bot.setControlState('forward', true)
  })
}

// Descend only from a leaf platform, to visible dry ground. Never loosen mine descent.
async function leaveCanopy(bot, signal) {
  if (!bot.blockAt || !bot.pathfinder?.setMovements || !bot.entity?.position?.floored) return false
  const start = bot.entity.position.floored()
  if (!bot.blockAt(start.offset(0, -1, 0))?.name?.endsWith('_leaves')) return false
  const exits = []
  for (let dx = -6; dx <= 6; dx++) {
    for (let dz = -6; dz <= 6; dz++) {
      for (let down = 1; down <= 6; down++) {
        const landing = start.offset(dx, -down, dz)
        const [floor, body, head] = frame(bot, landing)
        if (!stable(floor) || floor.name.endsWith('_leaves') || !open(body) || !open(head)) continue
        if (!visibleBlock(bot, floor) && !visibleBlock(bot, body)) continue
        exits.push(new goals.GoalBlock(landing.x, landing.y, landing.z))
        break
      }
    }
  }
  if (!exits.length) return false
  const original = bot.pathfinder.movements
  const movements = walkMovements(bot, start.y - 6, 3)
  const neighbors = movements.getNeighbors.bind(movements)
  movements.getNeighbors = node => neighbors(node).filter(next =>
    Math.abs(next.x - start.x) <= 7 && Math.abs(next.z - start.z) <= 7)
  bot.pathfinder.setMovements(movements)
  try {
    await safeGoto(bot, new goals.GoalCompositeAny(exits), signal, 5000)
    return true
  } catch {
    signal.throwIfAborted()
    return false
  } finally {
    bot.pathfinder.setMovements(original)
  }
}

async function recoverDryStep(bot, signal, toward) {
  if (await leaveCanopy(bot, signal)) return true
  if (!bot.blockAt || !bot.entity?.position?.floored) return false
  const from = bot.entity.position.floored()
  const candidates = []
  for (const [dx, dz] of directions) {
    for (const rise of [0, 1, -1]) {
      const stand = from.offset(dx, rise, dz)
      const [floor, feet, head] = frame(bot, stand)
      if (stable(floor) && open(feet) && open(head)) candidates.push(stand)
    }
  }
  candidates.sort((a, b) => a.distanceTo(toward) - b.distanceTo(toward))
  const step = candidates[0]
  if (!step) return false
  await safeGoto(bot, new goals.GoalBlock(step.x, step.y, step.z), signal, 1600)
  return true
}

// A full path can stall while trying to sprint up a low staircase. For
// the recorded adjacent return step only, jump once without sprint or digging.
async function climbReturnStep(bot, to, signal) {
  if (!to || !bot.setControlState || !bot.lookAt) return false
  const from = bot.entity.position.floored()
  if (to.y !== from.y + 1 || Math.abs(to.x - from.x) + Math.abs(to.z - from.z) !== 1 ||
      ![from, to].every(p => protectsFooting(bot, p.offset(0, -1, 0)))) return false
  const clear = () => {
    const [base, feet, head, above] = frame(bot, from)
    const [step, body, top] = frame(bot, to)
    return stable(base) && stable(step) && [feet, head, above, body, top].every(open)
  }
  if (!clear() || !bot.entity.onGround) return false
  stopMovement(bot)
  try {
    await bot.lookAt(to.offset(0.5, 0.6, 0.5), true)
    signal.throwIfAborted()
    if (!clear() || !bot.entity.position.floored().equals(from)) return false
    bot.setControlState('jump', true)
    bot.setControlState('forward', true)
    for (let tick = 0; tick < 22; tick++) {
      await delay(50, signal)
      signal.throwIfAborted()
      if (!clear()) break
      const pos = bot.entity.position
      if (!bot.entity.onGround) bot.setControlState('jump', false)
      const cell = pos.floored()
      if (cell.equals(to)) {
        if (Math.hypot(pos.x - to.x - 0.5, pos.z - to.z - 0.5) < 0.3) {
          bot.setControlState('forward', false)
          if (bot.entity.onGround) return true
        }
      } else if (!cell.equals(from) && !cell.equals(from.offset(0, 1, 0))) {
        break
      }
    }
    return false
  } finally {
    stopMovement(bot)
  }
}

async function walkWithRecovery(bot, goal, signal, timeout) {
  const deadline = Date.now() + timeout
  const destination = Number.isFinite(goal.x) && Number.isFinite(goal.y) && Number.isFinite(goal.z)
    ? new Vec3(goal.x, goal.y, goal.z)
    : undefined
  if (returnTrails.has(bot) && goal instanceof goals.GoalBlock &&
      await climbReturnStep(bot, destination, signal)) {
    return 'walk'
  }
  const swimming = bot.entity?.isInWater
  const leftWater = swimming && timeout >= 2400 && await recoverInWater(bot, signal, destination)
  try {
    await safeGoto(bot, goal, signal, Math.max(250, deadline - Date.now()))
    return leftWater ? 'water_recovery' : 'walk'
  } catch (error) {
    signal.throwIfAborted()
    if (!swimming && Date.now() + 2100 < deadline &&
        await recoverInWater(bot, signal, destination)) {
      await safeGoto(bot, goal, signal, Math.max(250, deadline - Date.now()))
      return 'water_recovery'
    }
    throw error
  }
}

async function clearLeafNear(bot, target, signal) {
  if (!bot.entity?.position || !bot.blockAt || !bot.canDigBlock) return false
  const from = bot.entity.position.floored()
  for (const [dx, dz] of directions) {
    if ((target.x - from.x) * dx + (target.z - from.z) * dz <= 0) continue
    const beside = from.offset(dx, 0, dz)
    if (!stable(bot.blockAt(beside.offset(0, -1, 0)))) continue
    for (const dy of [0, 1]) {
      const position = beside.offset(0, dy, 0)
      const block = bot.blockAt(position)
      if (!block?.name?.endsWith('_leaves') || protectsFooting(bot, position) ||
          !bot.canDigBlock(block) || !visibleBlock(bot, block)) continue
      const adjacent = directions.map(([x, z]) => bot.blockAt(position.offset(x, 0, z)))
      if (adjacent.some(b => !b || fluid.test(b.name) || hazards.test(b.name))) continue
      signal.throwIfAborted()
      await bot.dig(block, true, 'raycast')
      return open(bot.blockAt(position))
    }
  }
  return false
}

async function navigate(bot, goal, signal) {
  const deadline = Date.now() + 23500
  let walkError
  try {
    return await walkWithRecovery(bot, goal, signal, 10000)
  } catch (error) {
    signal.throwIfAborted()
    walkError = error
  }
  if (!bot.pathfinder.getPathFromTo) throw walkError
  if (await scaffoldRoute(bot, goal, signal, 6500)) return 'scaffold'
  const goalFloor = new Vec3(goal.x, goal.y - 1, goal.z)
  for (let step = 0; step < 5 && Date.now() < deadline; step++) {
    const from = bot.entity.position.floored()
    if (goal.y <= from.y) break
    const ranked = [...directions].sort(([ax, az], [bx, bz]) =>
      goal.heuristic(from.offset(ax, 1, az)) - goal.heuristic(from.offset(bx, 1, bz))
    )
    let advanced = false
    for (const direction of ranked) {
      const [dx, dz] = direction
      if (Math.hypot(from.x + dx - goal.x, from.z + dz - goal.z) > 8) continue
      try {
        if (await staircaseStep(bot, direction, 1, signal, goalFloor)) {
          advanced = true
          break
        }
      } catch {
        signal.throwIfAborted()
        const reached = bot.entity.position.floored()
        if (!reached.equals(from)) {
          advanced = true
          break
        }
      }
    }
    if (!advanced) break
    if (goal.isEnd(bot.entity.position.floored())) return 'staircase'
    try {
      await safeGoto(bot, goal, signal, 1500)
      return 'staircase'
    } catch {
      signal.throwIfAborted()
    }
  }
  throw walkError
}

module.exports = {
  clearLeafNear, clearReturnTrail, directions, leaveCanopy, limitDescent, navigate, protectsFooting,
  recoverInWater,
  recoverDryStep, safeQuarryFace, staircaseStep, visibleBlock, walkMovements, walkWithRecovery
}
