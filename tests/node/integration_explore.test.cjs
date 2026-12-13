'use strict'

const assert = require('node:assert/strict')
const { test } = require('node:test')
const { setImmediate: tick } = require('node:timers/promises')
const { Vec3 } = require('../../bridge/node_modules/vec3')
const explore = require('../../bridge/actions/explore')

test('explore_area validates arguments and moves toward target or open direction', async () => {
  assert.equal(explore.validate({}), true)
  assert.equal(explore.validate({ target: 'stone', distance: 16 }), true)
  assert.equal(explore.validate({ distance: 2 }), false)
  assert.equal(explore.validate({ target: 'gold_ore', strategy: 'stairs' }), false)
  assert.equal(explore.validate({ target: 'deepslate_iron_ore', strategy: 'stairs' }), false)
  assert.equal(explore.validate({ target: 'stone', strategy: 'stairs' }), true)

  const botWithTarget = {
    entity: { position: new Vec3(0, 64, 0) },
    registry: { blocksByName: { stone: { id: 1, name: 'stone' } } },
    findBlocks: () => [new Vec3(16, 64, 0)],
    blockAt: position => ({ position }),
    canSeeBlock: () => botWithTarget.entity.position.x >= 12,
    pathfinder: {
      setGoal() {},
      async goto(goal) {
        botWithTarget.entity.position = new Vec3(goal.x, goal.y ?? 64, goal.z)
      }
    },
    clearControlStates() {}
  }
  const res1 = []
  explore.start(
    botWithTarget,
    { target: 'stone', distance: 16 },
    new AbortController().signal,
    (...r) => res1.push(r),
    () => {}
  )
  await tick()
  assert.equal(res1[0][0], 'succeeded')
  assert.equal(res1[0][2].found_target, true)

  const botDirectional = {
    entity: { position: new Vec3(0, 64, 0) },
    registry: { blocksByName: { stone: { id: 1, name: 'stone' } } },
    findBlocks: () => [],
    pathfinder: {
      setGoal() {},
      async goto(goal) {
        botDirectional.entity.position = new Vec3(goal.x, 64, goal.z)
      }
    },
    clearControlStates() {}
  }
  const res2 = []
  explore.start(
    botDirectional,
    { distance: 12 },
    new AbortController().signal,
    (...r) => res2.push(r),
    () => {}
  )
  await tick()
  assert.equal(res2[0][0], 'succeeded')
  assert.ok(res2[0][2].moved >= 10)
})

test('stair exploration verifies the one-block footing and avoids liquid', async () => {
  const { staircaseStep } = require('../../bridge/actions/terrain')
  const excavated = new Set()
  const position = new Vec3(0, 64, 0)
  const bot = {
    entity: { position },
    inventory: { items: () => [] },
    blockAt(p) {
      const wet = p.x === -1 && p.y === 63
      const solid = p.y < 64 && !excavated.has(String(p))
      return {
        position: p, diggable: solid, name: wet ? 'water' : solid ? 'dirt' : 'air',
        boundingBox: solid && !wet ? 'block' : 'empty'
      }
    },
    canDigBlock: () => true,
    canSeeBlock: () => true,
    async dig(block) { excavated.add(String(block.position)) },
    pathfinder: {
      setGoal() {},
      async goto(goal) { bot.entity.position = new Vec3(goal.x, goal.y, goal.z) }
    }
  }
  const signal = new AbortController().signal
  assert.equal(await staircaseStep(bot, [-1, 0], -1, signal), false)
  assert.equal(excavated.size, 0)
  assert.equal(await staircaseStep(bot, [1, 0], -1, signal, new Vec3(1, 63, 0)), false)
  assert.equal(excavated.size, 0)
  assert.equal(await staircaseStep(bot, [1, 0], -1, signal), true)
  assert.equal(excavated.size, 1)
  assert.deepEqual(bot.entity.position, new Vec3(1, 63, 0))
})

test('stair exploration waits for landing and preserves partial trails on route failure',
  { timeout: 2000 }, async () => {
    const { protectsFooting, clearReturnTrail, safeQuarryFace } = require('../../bridge/actions/terrain')
    let landed = false
    let attempts = 0
    const bot = {
      entity: { position: new Vec3(0, 64, 0), onGround: true },
      registry: { blocksByName: { stone: { id: 1 } } },
      inventory: { items: () => [] },
      findBlocks: () => [],
      blockAt(p) {
        const solid = p.y < 64 - p.x
        const wet = p.z === 3
        return { position: p, diggable: solid, name: wet ? 'water' : solid ? 'dirt' : 'air',
          boundingBox: solid && !wet ? 'block' : 'empty' }
      },
      pathfinder: {
        setGoal() {},
        async goto(goal) {
          if (++attempts > 1) throw new Error('simulated obstruction')
          bot.entity.position = new Vec3(goal.x, goal.y, goal.z)
          bot.entity.onGround = false
          setImmediate(() => { landed = bot.entity.onGround = true })
        }
      },
      clearControlStates() {}
    }
    const [status, , result] = await new Promise(resolve =>
      explore.start(bot, { target: 'stone', strategy: 'stairs', heading: 0 },
        new AbortController().signal, (...args) => resolve(args), () => {}))
    assert.equal(landed, true)
    assert.equal(attempts, 2)
    assert.equal(status, 'failed')
    assert.equal(result.code, 'route_interrupted')
    assert.deepEqual(result.trail, [{ x: 0, y: 64, z: 0 }, { x: 1, y: 63, z: 0 }])
    const support = new Vec3(0, 63, 0)
    assert.equal(protectsFooting(bot, support), true)
    assert.equal(safeQuarryFace(bot, bot.blockAt(new Vec3(0, 63, 1))), true)
    assert.equal(safeQuarryFace(bot, bot.blockAt(new Vec3(0, 63, 2))), false)
    clearReturnTrail(bot, new Vec3(0, 64, 0))
    assert.equal(protectsFooting(bot, support), false)
  })

test('one-step recovery uses only known support, stops on landing and releases jump on abort',
  { timeout: 2400 }, async () => {
    const { goals } = require('../../bridge/node_modules/mineflayer-pathfinder')
    const { staircaseStep, walkWithRecovery } = require('../../bridge/actions/terrain')
    const controls = new Set()
    const entry = new Vec3(0, 64, 0)
    const downstairs = new Vec3(1, 63, 0)
    const goal = new goals.GoalBlock(0, 64, 0)
    const stop = new AbortController()
    let mode = 'abort'
    let paths = 0
    const bot = {
      entity: { position: entry.clone(), onGround: true },
      inventory: { items: () => [] },
      blockAt(p) {
        const solid = p.y < 64 - p.x
        return { position: p, name: solid ? 'dirt' : 'air', boundingBox: solid ? 'block' : 'empty' }
      },
      pathfinder: {
        setGoal() {},
        async goto() {
          paths++
          bot.entity.position = downstairs.clone()
        }
      },
      async lookAt() {},
      clearControlStates() { controls.clear() },
      setControlState(name, active) {
        if (!active) return controls.delete(name)
        controls.add(name)
        if (name === 'forward') {
          assert.equal(controls.has('jump'), true)
          if (mode === 'abort') setImmediate(() => stop.abort())
          else bot.entity.position = entry.offset(0.5, 0, 0.5)
        }
      }
    }
    const signal = new AbortController().signal
    assert.equal(await staircaseStep(bot, [1, 0], -1, signal), true)
    await assert.rejects(walkWithRecovery(bot, goal, stop.signal, 1500), { name: 'AbortError' })
    assert.equal(controls.size, 0)
    mode = 'land'
    assert.equal(await walkWithRecovery(bot, goal, signal, 1500), 'walk')
    assert.equal(controls.size, 0)
    assert.equal(paths, 1)
    assert.deepEqual(bot.entity.position.floored(), entry)
  })
