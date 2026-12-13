'use strict'

const http = require('node:http')
const { randomUUID } = require('node:crypto')
const { isDeepStrictEqual } = require('node:util')
const mineflayer = require('mineflayer')
const { pathfinder } = require('mineflayer-pathfinder')
const { operations } = require('./actions')
const { observe } = require('./perception')
const { clearReturnTrail, walkMovements } = require('./actions/terrain')

const config = JSON.parse(process.env.MC_GAME)
const token = process.env.MC_BRIDGE_TOKEN
if (!token) throw new Error('MC_BRIDGE_TOKEN is required')
if (config.version !== 'auto' && !mineflayer.testedVersions.includes(config.version)) {
  throw new Error('Unverified protocol selection for this build. Use 26.1 or experimental auto.')
}

let bot, active, reconnect, connectTimer
let connected = false
let closing = false
let session = randomUUID()
let sequence = 0
let failure = null
const events = []
const actions = new Map()
const capabilities = Object.fromEntries([...operations].map(([name, operation]) =>
  [name, { continuous: operation.continuous, cancel: true }]))

function publish(type, data) {
  events.push({ seq: ++sequence, session, type, data })
  if (events.length > 512) events.shift()
}

function snapshot({ id, name, status, reason, data = {} }) {
  return { id, name, status, reason, data }
}

function finish(action, status, reason = null, data = {}) {
  if (action.finishing) return action.finishing
  if (action.status !== 'accepted' && action.status !== 'running') return
  const finalize = () => {
    if (active === action) active = null
    action.status = status
    action.reason = reason
    action.data = data
    publish('action', snapshot(action))
  }
  if (active === action) {
    clearTimeout(action.timer)
    action.controller.abort()
    if (action.drain) {
      let timer
      const deadline = new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error('Action cleanup timed out')), 2000)
      })
      action.finishing = Promise.race([Promise.resolve().then(action.drain), deadline])
        .catch(() => {
          status = 'failed'
          reason = '动作资源未释放，已断开机器人连接。'
          data = {}
          connected = false
          action.bot.end('Action cleanup failed')
        })
        .finally(() => {
          clearTimeout(timer)
          finalize()
        })
      return action.finishing
    }
  }
  finalize()
}

function connect() {
  session = randomUUID()
  const current = mineflayer.createBot({
    host: config.host, port: config.port,
    version: config.version === 'auto' ? false : config.version,
    username: config.bot_username, auth: config.auth,
    profilesFolder: config.profiles_folder,
    // Private pipe to the parent only. Never send tokens or verification URLs.
    onMsaCode: ({ user_code: code }) => {
      if (typeof code === 'string' && /^[A-Za-z0-9-]{6,16}$/.test(code)) {
        process.stdout.write('MC_DEVICE ' + code + '\n')
      }
    },
    hideErrors: true
  })
  bot = current
  connectTimer = setTimeout(() => current.end('等待登录或生成超时'), 180000)
  current.loadPlugin(pathfinder)
  current.on('spawn', () => {
    clearTimeout(connectTimer)
    clearReturnTrail(current)
    current.pathfinder.setMovements(walkMovements(current))
    connected = true
    failure = null
    publish('connection', { connected, version: current.version })
  })
  current._client.on('playerChat', ({ sender, plainMessage }) => {
    const player = Object.hasOwn(current.uuidToUsername ?? {}, sender)
      ? current.uuidToUsername[sender] : null
    if (connected && player && player !== current.username && typeof plainMessage === 'string') {
      publish('chat', { player, text: plainMessage })
    }
  })
  current.on('death', () => {
    if (active) finish(active, 'failed', '机器人已死亡。', { code: 'died' })
    connected = false
    publish('connection', { connected, reason: 'death' })
  })
  current.on('error', error => {
    failure = error.code || 'MINECRAFT_CONNECTION_ERROR'
  })
  current.on('kicked', () => {
    failure = 'MINECRAFT_KICKED'
  })
  current.once('end', () => {
    clearTimeout(connectTimer)
    connected = false
    if (active) finish(active, 'failed', '与 Minecraft 断开连接。')
    publish('connection', { connected, error: failure })
    if (!closing) reconnect = setTimeout(connect, 3000)
  })
}

function stack({ name, count, maxDurability, durabilityUsed }) {
  return {
    name, count,
    ...(Number.isInteger(maxDurability) && Number.isInteger(durabilityUsed)
      ? { durability_remaining: Math.max(0, maxDurability - durabilityUsed) }
      : {})
  }
}

const coordinates = ({ x, y, z }) => ({ x, y, z })

function state() {
  const position = connected ? bot.entity?.position : null
  const nearbyPlayers = connected ? Object.values(bot.players)
    .filter(player => player.entity?.position && player.username !== bot.username) : []
  return {
    connected, username: bot?.username || config.bot_username, version: bot?.version || null,
    position: position ? coordinates(position) : null,
    health: connected ? bot.health ?? null : null,
    food: connected ? bot.food ?? null : null,
    game_session: session,
    dimension: connected ? bot.game?.dimension ?? null : null,
    inventory: connected ? bot.inventory.items().map(stack) : [],
    inventory_slots: connected ? bot.inventory.slots.flatMap((item, slot) =>
      item ? [{ slot, ...stack(item) }] : []) : [],
    equipment: connected ? Object.fromEntries(['hand', 'off-hand', 'head', 'torso', 'legs', 'feet']
      .flatMap(slot => {
        const item = bot.inventory.slots[bot.getEquipmentDestSlot(slot)]
        return item ? [[slot, stack(item)]] : []
      })) : {},
    players: nearbyPlayers.map(player => player.username),
    player_positions: Object.fromEntries(nearbyPlayers.map(player =>
      [player.username, coordinates(player.entity.position)])),
    action: active ? snapshot(active) : null,
    ...(position ? observe(bot) : { entities: [], resources: [] })
  }
}

const validId = id => typeof id === 'string' && /^[a-f0-9]{32}$/.test(id)

function remember(action) {
  actions.set(action.id, action)
  if (actions.size > 512) {
    for (const [id, previous] of actions) {
      if (previous !== active) {
        actions.delete(id)
        break
      }
    }
  }
}

function start(data) {
  const { id, name, arguments: args, timeout } = data ?? {}
  const operation = operations.get(name)
  if (!validId(id) || !operation || !args || typeof args !== 'object' ||
      Array.isArray(args) || !operation.validate(args) ||
      !Number.isFinite(timeout) || timeout < 1 || timeout > 3600) {
    return [400, { error: 'INVALID_ACTION' }]
  }
  if (actions.has(id)) {
    const previous = actions.get(id)
    if (previous.name && (previous.name !== name || !isDeepStrictEqual(previous.args, args) ||
          previous.timeout !== timeout)) return [409, { error: 'ID_REUSE' }]
    return [200, snapshot(previous)]
  }
  const action = { id, name, args, timeout, status: 'accepted', reason: null }
  remember(action)
  publish('action', snapshot(action))
  if (!connected || active) {
    finish(action, 'failed', !connected ? '机器人尚未连接。' : '另一个动作正在进行。')
    return [202, snapshot(action)]
  }
  active = action
  action.bot = bot
  action.controller = new AbortController()
  action.status = 'running'
  publish('action', snapshot(action))
  action.timer = setTimeout(() => finish(action, 'timed_out', '动作执行超时。'), timeout * 1000)
  try {
    operation.start(
      bot, args, action.controller.signal,
      (status, reason, result) => {
        if (status !== 'succeeded' && status !== 'failed') {
          return finish(action, 'failed', '动作模块返回了无效的完成状态。')
        }
        return finish(action, status, reason, result)
      },
      drain => {
        if (typeof drain !== 'function') throw new TypeError('Invalid action cleanup')
        action.drain = drain
      }
    )
  } catch (error) {
    finish(action, 'failed', error.message || '游戏端无法执行该动作。')
  }
  return [202, snapshot(action)]
}

async function readJson(req) {
  const chunks = []
  let size = 0
  for await (const chunk of req) {
    size += chunk.length
    if (size > 8192) {
      req.resume()
      return null
    }
    chunks.push(chunk)
  }
  try { return JSON.parse(Buffer.concat(chunks)) } catch { return null }
}

async function route(req) {
  if (req.headers.authorization !== 'Bearer ' + token) return [401, { error: 'UNAUTHORIZED' }]
  const url = new URL(req.url, 'http://127.0.0.1')
  const key = req.method + ' ' + url.pathname
  if (key === 'GET /health') return [200, { connected, session, error: failure }]
  if (key === 'GET /state') return [200, state()]
  if (key === 'GET /capabilities') return [200, capabilities]
  if (key === 'GET /events') {
    const after = Number(url.searchParams.get('after') ?? 0)
    if (!Number.isSafeInteger(after) || after < 0) return [400, { error: 'INVALID_CURSOR' }]
    return [200, { events: events.filter(event => event.seq > after) }]
  }
  if (key === 'POST /actions') return start(await readJson(req))
  if (key === 'POST /chat') {
    const data = await readJson(req)
    if (!connected) return [409, { error: 'DISCONNECTED' }]
    const message = data?.text
    if (typeof message !== 'string' || !message.trim() || message.length > 240 ||
        /^[\s]*\//.test(message) || /[\r\n\x00]/.test(message)) {
      return [400, { error: 'INVALID_CHAT' }]
    }
    bot.chat(message)
    return [200, { sent: true }]
  }
  const match = /^\/actions\/([a-f0-9]{32})(\/cancel)?$/.exec(url.pathname)
  if (match) {
    const [, id, cancel] = match
    const action = actions.get(id)
    if (!cancel && req.method === 'GET' && action) return [200, snapshot(action)]
    if (cancel && req.method === 'POST') {
      if (action) {
        if (action === active) await finish(action, 'cancelled')
        return [200, snapshot(action)]
      }
      // A stop may arrive before a timed-out start request. Reserve the ID as cancelled.
      const tombstone = { id, name: '', status: 'cancelled', reason: null }
      remember(tombstone)
      return [200, tombstone]
    }
  }
  return [404, { error: 'NOT_FOUND' }]
}

const server = http.createServer(async (req, res) => {
  let response
  try { response = await route(req) } catch { response = [500, { error: 'BRIDGE_ERROR' }] }
  res.writeHead(response[0], { 'Content-Type': 'application/json' })
  res.end(JSON.stringify(response[1]))
})
server.listen(0, '127.0.0.1', () => {
  console.log('BRIDGE_READY ' + server.address().port)
  connect()
})

async function shutdown() {
  closing = true
  clearTimeout(reconnect)
  clearTimeout(connectTimer)
  if (active) await finish(active, 'cancelled')
  bot?.end('Companion shutdown')
  server.close(() => process.exit(0))
}
process.once('SIGINT', shutdown)
process.once('SIGTERM', shutdown)
