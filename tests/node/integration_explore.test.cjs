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

  const botWithTarget = {
    entity: { position: new Vec3(0, 64, 0) },
    registry: { blocksByName: { stone: { id: 1, name: 'stone' } } },
    findBlocks: () => [new Vec3(24, 64, 0)],
    pathfinder: {
      setGoal() {},
      async goto(goal) {
        botWithTarget.entity.position = new Vec3(goal.x, goal.y, goal.z)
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
