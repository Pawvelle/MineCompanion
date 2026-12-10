'use strict'

// Prepare a narrow soil shaft in a disposable LAN world through vanilla digging.
const { createBot } = require('../bridge/node_modules/mineflayer')
const { pathfinder, Movements, goals } = require('../bridge/node_modules/mineflayer-pathfinder')

const [portArg, username, depthArg, sideArg] = process.argv.slice(2)
const [port, depth, side] = [portArg, depthArg, sideArg].map(Number)
if (!Number.isInteger(port) || port < 1 || port > 65535 ||
    !/^[A-Za-z0-9_]{1,16}$/.test(username || '') ||
    ![2, 3, 5].includes(depth) || ![-1, 1].includes(side)) {
  process.stderr.write('Usage: node scripts/prepare_pit.cjs PORT TEST_PLAYER DEPTH(2|3|5) SIDE(-1|1)\n')
  process.exit(2)
}

const bot = createBot({ host: '127.0.0.1', port, version: '26.1', auth: 'offline', username })
bot.loadPlugin(pathfinder)

const soil = new Set(['dirt', 'grass_block', 'coarse_dirt', 'rooted_dirt', 'podzol'])
const stone = new Set(['stone', 'deepslate', 'andesite', 'granite', 'diorite', 'tuff'])
const natural = block => soil.has(block?.name) || stone.has(block?.name)
const toolFor = block => bot.inventory.items().find(item =>
  block?.harvestTools?.[item.type] && item.maxDurability - item.durabilityUsed >= depth)
const directions = [[1, 0], [-1, 0], [0, 1], [0, -1]]
const cell = ({ x, y, z }) => [x, y, z]
const floor = position => bot.blockAt(position.offset(0, -1, 0))
const goal = position => new goals.GoalBlock(...cell(position))
const deadline = setTimeout(() => {
  process.stderr.write('Fixture preparation timed out.\n')
  process.exitCode = 1
  bot.end()
}, 45000)

function stableSurface(position) {
  return bot.blockAt(position)?.name === 'air' &&
    bot.blockAt(position.offset(0, 1, 0))?.name === 'air' &&
    soil.has(floor(position)?.name)
}

function locate(origin) {
  const fixtures = []
  for (let x = 7; x <= 30; x++) {
    for (let z = -18; z <= 18; z++) {
      for (let y = -8; y <= 12; y++) {
        const top = origin.offset(x * side, y, z)
        const exit = top.offset(-side, 0, 0)
        if (!stableSurface(top) || !stableSurface(exit)) continue
        if (floor(top.offset(0, -depth, 0))?.boundingBox !== 'block') continue
        const layers = Array.from({ length: depth }, (_, i) => top.offset(0, -i - 1, 0))
        const solidLayers = layers.every(layer => {
          const block = bot.blockAt(layer)
          return (soil.has(block?.name) || (stone.has(block?.name) && toolFor(block))) &&
            directions.every(([dx, dz]) => natural(bot.blockAt(layer.offset(dx, 0, dz))))
        })
        if (solidLayers) fixtures.push({ top, layers, exit })
      }
    }
  }
  return fixtures.sort((a, b) => a.top.distanceSquared(origin) - b.top.distanceSquared(origin))
}

bot.once('spawn', async () => {
  try {
    await bot.waitForTicks(30)
    const movement = new Movements(bot)
    movement.canDig = false
    movement.scafoldingBlocks = []
    movement.allow1by1towers = false
    movement.allowParkour = false
    movement.maxDropDown = 1
    bot.pathfinder.setMovements(movement)

    const fixtures = locate(bot.entity.position.floored())
    const fixture = fixtures.slice(0, 8).find(({ top }) => {
      const paths = bot.pathfinder.getPathFromTo(
        movement, bot.entity.position, goal(top), { timeout: 100, tickTimeout: 35 })
      return paths.next().value.result.status === 'success'
    })
    if (!fixture) throw new Error('No reachable naturally solid fixture with the available tool.')
    await bot.pathfinder.goto(goal(fixture.top))
    if (!bot.entity.position.floored().equals(fixture.top)) {
      throw new Error('Could not confirm arrival at the fixture.')
    }

    for (const point of fixture.layers) {
      const block = bot.blockAt(point)
      if (!natural(block) || !bot.canDigBlock(block)) {
        throw new Error('Fixture terrain changed before digging.')
      }
      if (stone.has(block.name)) {
        const tool = toolFor(block)
        if (!tool) throw new Error('Fixture player needs a usable pickaxe for the rock layer.')
        if (bot.heldItem?.slot !== tool.slot) await bot.equip(tool, 'hand')
      }
      await bot.dig(block, true)
      await bot.waitForTicks(12)
    }
    await bot.waitForTicks(20)
    const start = bot.entity.position.floored()
    if (!start.equals(fixture.top.offset(0, -depth, 0))) {
      throw new Error('Could not confirm the fixture floor.')
    }
    process.stdout.write(JSON.stringify({
      depth, start: cell(start), destination: cell(fixture.exit),
      inventory: bot.inventory.items().map(({ name, count }) => ({ name, count })),
      health: bot.health
    }) + '\n')
  } catch (error) {
    process.stderr.write(error.message + '\n')
    process.exitCode = 1
  } finally {
    clearTimeout(deadline)
    bot.end()
  }
})
