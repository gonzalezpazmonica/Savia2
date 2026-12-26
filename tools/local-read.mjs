// Solo usa la interfaz Store de Cortex. No hay SQL ni importación de datos del modelo como código.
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
    const result = store.execute(who.scope, action==='init'?'status':action, args, readBudget(process.env))
    process.stdout.write(JSON.stringify(result)+'\n')
    for (const w of store.warnings) process.stderr.write(JSON.stringify(w)+'\n')
  } finally {store.close()}
} catch (e) {
  process.stderr.write(JSON.stringify({error:e.code || 'UNAVAILABLE'})+'\n')
  process.exitCode = 1
}
