'use strict'

// Keep this allowlist explicit. The maintainer adds each reviewed action once.
function registerActions(modules) {
  const actions = new Map()
  for (const action of modules) {
    if (typeof action.name !== 'string' || !/^[a-z][a-z0-9_]*$/.test(action.name) ||
        actions.has(action.name) ||
        typeof action.continuous !== 'boolean' || typeof action.validate !== 'function' ||
        typeof action.start !== 'function') throw new Error('Invalid or duplicate Bridge action')
    actions.set(action.name, action)
  }
  return actions
}

module.exports = {
  registerActions,
  operations: registerActions([
    require('./follow'),
    require('./navigate'),
    require('./collect'),
    require('./craft'),
    require('./smelt'),
    require('./give'),
    require('./eat'),
    require('./explore'),
    require('./hunt')
  ])
}
