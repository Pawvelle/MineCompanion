'use strict'

const http = require('node:http')
const { randomUUID } = require('node:crypto')
const mineflayer = require('mineflayer')
const { pathfinder, Movements, goals } = require('mineflayer-pathfinder')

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
const capabilities = { follow: { continuous: true, cancel: true } }

function publish(type, data) {
  events.push({ seq: ++sequence, session, type, data })
  if (events.length > 512) events.shift()
}

function snapshot({ id, name, status, reason }) {
  return { id, name, status, reason }
}

function finish(action, status, reason = null) {
  if (active === action) {
    active = null
    clearTimeout(action.timer)
    if (bot?.entity) {
      bot.pathfinder.setGoal(null)
      bot.clearControlStates()
    }
  }
  action.status = status
  action.reason = reason
  publish('action', snapshot(action))
}

function connect() {
  session = randomUUID()
  const current = mineflayer.createBot({
    host: config.host, port: config.port,
    version: config.version === 'auto' ? false : config.version,
    username: config.bot_username, auth: config.auth,
    profilesFolder: config.profiles_folder,
    hideErrors: true
  })
  bot = current
  connectTimer = setTimeout(() => current.end('等待登录或生成超时'), 180000)
  current.loadPlugin(pathfinder)
  current.on('spawn', () => {
    clearTimeout(connectTimer)
    const moves = new Movements(current)
    moves.canDig = false
    moves.scafoldingBlocks = []
    moves.allow1by1towers = false
    moves.canOpenDoors = false
    current.pathfinder.setMovements(moves)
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
  current.on('entityGone', entity => {
    if (active?.target === entity) finish(active, 'failed', '目标离开了可见范围。')
  })
  current.on('death', () => {
    if (active) finish(active, 'failed', '机器人已死亡。')
    connected = false
    publish('connection', { connected })
  })
  current.on('path_update', result => {
    if (active && result.status === 'noPath') {
      const failed = active
      queueMicrotask(() => {
        if (active === failed) finish(failed, 'failed', '当前没有可通行路线。')
      })
    }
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

function state() {
  const position = connected ? bot.entity?.position : null
  return {
    connected, username: bot?.username || config.bot_username, version: bot?.version || null,
    position: position ? { x: position.x, y: position.y, z: position.z } : null,
    health: connected ? bot.health ?? null : null,
    food: connected ? bot.food ?? null : null,
    inventory: connected ? bot.inventory.items().map(({ name, count }) => ({ name, count })) : [],
    players: connected ? Object.values(bot.players).filter(player => player.entity)
      .map(player => player.username).filter(name => name !== bot.username) : [],
    action: active ? snapshot(active) : null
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
  if (!validId(id) || !Object.hasOwn(capabilities, name) ||
      !args || typeof args.player !== 'string' || !/^[A-Za-z0-9_]{1,16}$/.test(args.player) ||
      Object.keys(args).length !== 1 || !Number.isFinite(timeout) || timeout < 1 || timeout > 3600) {
    return [400, { error: 'INVALID_ACTION' }]
  }
  if (actions.has(id)) {
    const previous = actions.get(id)
    if (previous.name && (previous.name !== name || previous.player !== args.player ||
          previous.timeout !== timeout)) return [409, { error: 'ID_REUSE' }]
    return [200, snapshot(previous)]
  }
  const action = { id, name, player: args.player, timeout, status: 'accepted', reason: null }
  remember(action)
  publish('action', snapshot(action))
  const target = connected ? bot.players[args.player]?.entity : null
  if (!target || args.player === bot.username || active) {
    finish(action, 'failed', !connected ? '机器人尚未连接。'
      : active ? '另一个动作正在进行。' : '找不到指定玩家。')
  } else {
    active = action
    action.target = target
    try {
      bot.pathfinder.setGoal(new goals.GoalFollow(target, 2), true)
      action.status = 'running'
      publish('action', snapshot(action))
      action.timer = setTimeout(() => finish(action, 'timed_out', '跟随时限已到。'), timeout * 1000)
    } catch {
      finish(action, 'failed', '游戏端无法设置跟随目标。')
    }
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
        if (action === active) finish(action, 'cancelled')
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

function shutdown() {
  closing = true
  clearTimeout(reconnect)
  clearTimeout(connectTimer)
  if (active) finish(active, 'cancelled')
  bot?.end('Companion shutdown')
  server.close(() => process.exit(0))
}
process.once('SIGINT', shutdown)
process.once('SIGTERM', shutdown)
