'use strict'

const { Vec3 } = require('vec3')
const { Movements, goals } = require('mineflayer-pathfinder')
const { safeGoto, stopMovement, findBestTool } = require('./helpers')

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

function walkMovements(bot, minY = -Infinity) {
  const movements = new Movements(bot)
  movements.canDig = false
  movements.canOpenDoors = false
  movements.allow1by1towers = false
  movements.allowParkour = false
  // Pathfinder counts from feet to the support block for solid landings.
  movements.maxDropDown = 2
  movements.infiniteLiquidDropdownDistance = false
  movements.liquidCost = 8
  movements.scafoldingBlocks = []
  const getNeighbors = movements.getNeighbors.bind(movements)
  movements.getNeighbors = node => getNeighbors(node).filter(step => {
    if (step.y < minY || node.y - step.y > 1) return false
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
  await safeGoto(bot, new goals.GoalBlock(to.x, to.y, to.z), signal, 2500)
  if (rise < 0) rememberStair(bot, from, to)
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

async function navigate(bot, goal, signal) {
  const deadline = Date.now() + 23500
  let walkError
  try {
    await safeGoto(bot, goal, signal, 10000)
    return 'walk'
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
  clearReturnTrail, directions, limitDescent, navigate, protectsFooting, staircaseStep,
  visibleBlock, walkMovements
}
