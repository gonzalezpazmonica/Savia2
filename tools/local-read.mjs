// Uses only the Store interface of Cortex. No SQL, and model data is never imported as code.
// `get` also takes a list, so that several records cost one engine start.
import {pathToFileURL} from 'node:url'
import {join} from 'node:path'
import {readFileSync} from 'node:fs'
process.umask(0o077)
const [src, scope, db, action] = process.argv.slice(2)
const load = name => import(pathToFileURL(join(src, name+'.ts')).href)
try {
  const {loadIdentity, isExpired} = await load('identity')
  const {Store} = await load('store')
  const {readBudget} = await load('mcp_budget')
  const who = loadIdentity(scope)
  if (isExpired(who)) throw {code:'IDENTITY_EXPIRED'}
  if (!['get','search','find','status','init'].includes(action)) throw {code:'INVALID_INPUT'}
  const args = JSON.parse(readFileSync(0,'utf8'))
  const store = new Store(db, action !== 'init')
  try {
    if (isExpired(who)) throw {code:'IDENTITY_EXPIRED'}
    if (Array.isArray(args) && action !== 'get') throw {code:'INVALID_INPUT'}
    const one = a => store.execute(who.scope, action==='init'?'status':action, a, readBudget(process.env))
    const result = Array.isArray(args) ? args.map(one) : one(args)
    process.stdout.write(JSON.stringify(result)+'\n')
    for (const w of store.warnings) process.stderr.write(JSON.stringify(w)+'\n')
  } finally {store.close()}
} catch (e) {
  process.stderr.write(JSON.stringify({error:e.code || 'UNAVAILABLE'})+'\n')
  process.exitCode = 1
}
