'use strict'

const resourceNames = new Set([
  'oak_log', 'birch_log', 'spruce_log', 'dark_oak_log', 'jungle_log',
  'acacia_log', 'mangrove_log', 'cherry_log',
  'coal_ore', 'deepslate_coal_ore', 'iron_ore', 'deepslate_iron_ore',
  'copper_ore', 'deepslate_copper_ore', 'gold_ore', 'deepslate_gold_ore',
  'diamond_ore', 'deepslate_diamond_ore',
  'stone', 'cobblestone', 'sand',
  'crafting_table', 'furnace', 'chest',
  'sweet_berry_bush', 'wheat', 'carrots', 'potatoes', 'beetroots',
  'melon', 'pumpkin', 'hay_block', 'red_mushroom', 'brown_mushroom'
])
const threats = new Set([
  'zombie', 'zombie_villager', 'skeleton', 'creeper', 'spider', 'cave_spider',
  'drowned', 'husk', 'stray', 'pillager', 'witch', 'slime', 'phantom', 'warden'
])
const edibleAnimals = new Set([
  'cow', 'pig', 'sheep', 'chicken', 'rabbit', 'salmon', 'cod'
])
const cache = new WeakMap()
const point = ({ x, y, z }) => ({ x, y, z })

function observe(bot) {
  const origin = bot.entity.position
  const previous = cache.get(bot)
  const moved = previous
    ? Math.hypot(origin.x - previous.origin.x, origin.y - previous.origin.y, origin.z - previous.origin.z)
    : Infinity
  if (previous && Date.now() - previous.at < 1000 && moved < 2) return previous.value
  const entities = Object.values(bot.entities)
    .filter(entity => entity !== bot.entity && typeof entity.name === 'string' &&
      entity.position.distanceTo(origin) <= 16)
    .map(entity => ({
      name: entity.name,
      position: point(entity.position),
      distance: entity.position.distanceTo(origin),
      threat: threats.has(entity.name),
      ...(edibleAnimals.has(entity.name) ? { edible_source: true } : {})
    }))
    .sort((a, b) => a.distance - b.distance).slice(0, 12)
  const resources = bot.findBlocks({
    matching: [...resourceNames].map(name => bot.registry.blocksByName[name]?.id)
      .filter(Number.isInteger),
    point: origin, maxDistance: 12, count: 12, useExtraInfo: block => bot.canSeeBlock(block)
  }).flatMap(position => {
    const block = bot.blockAt(position)
    return block ? [{ name: block.name, position: point(position) }] : []
  })
  // Keep visible ore evidence when nearby wall blocks saturate the main sample.
  if (resources.length >= 12) {
    const known = new Set(resources.map(resource => resource.name))
    const oreIds = [...resourceNames].filter(name => name.endsWith('_ore') && !known.has(name))
      .map(name => bot.registry.blocksByName[name]?.id).filter(Number.isInteger)
    if (oreIds.length > 0) {
      for (const position of bot.findBlocks({
        matching: oreIds, point: origin, maxDistance: 12, count: 6,
        useExtraInfo: block => bot.canSeeBlock(block)
      })) {
        const block = bot.blockAt(position)
        if (block) resources.push({ name: block.name, position: point(position) })
      }
    }
  }
  const foodBlockIds = [
    'sweet_berry_bush', 'wheat', 'carrots', 'potatoes', 'beetroots',
    'melon', 'pumpkin', 'hay_block', 'red_mushroom', 'brown_mushroom'
  ].map(name => bot.registry.blocksByName[name]?.id).filter(Number.isInteger)
  if (foodBlockIds.length > 0) {
    const seen = new Set(resources.map(r => `${r.position.x},${r.position.y},${r.position.z}`))
    for (const position of bot.findBlocks({
      matching: foodBlockIds, point: origin, maxDistance: 16, count: 4,
      useExtraInfo: block => bot.canSeeBlock(block)
    })) {
      const key = `${position.x},${position.y},${position.z}`
      if (seen.has(key)) continue
      const block = bot.blockAt(position)
      if (block) {
        seen.add(key)
        resources.push({ name: block.name, position: point(position) })
      }
    }
  }
  const utilityIds = ['crafting_table', 'furnace']
    .map(name => bot.registry.blocksByName[name]?.id)
    .filter(Number.isInteger)
  if (utilityIds.length > 0) {
    const seen = new Set(resources.map(r => `${r.position.x},${r.position.y},${r.position.z}`))
    for (const position of bot.findBlocks({
      matching: utilityIds, point: origin, maxDistance: 16, count: 4,
      useExtraInfo: block => bot.canSeeBlock(block)
    })) {
      const key = `${position.x},${position.y},${position.z}`
      if (seen.has(key)) continue
      const block = bot.blockAt(position)
      if (block) {
        seen.add(key)
        resources.push({ name: block.name, position: point(position) })
      }
    }
  }
  const value = { entities, resources }
  cache.set(bot, { value, at: Date.now(), origin: point(origin) })
  return value
}

module.exports = { observe }
