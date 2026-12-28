// Uses only the Store interface of Cortex. No SQL, and model data is never imported as code.
// `get` takes a list and `recall` searches and reads, so that several steps cost one engine start.
// If a new edition of Cortex changes this inside, Savia2 reads through its MCP server instead.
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
  if (!['get','search','find','recall'].includes(action)) throw {code:'INVALID_INPUT'}
  const args = JSON.parse(readFileSync(0,'utf8'))
  const store = new Store(db, true)
  try {
    if (isExpired(who)) throw {code:'IDENTITY_EXPIRED'}
    const run = (op, a) => store.execute(who.scope, op, a, readBudget(process.env))
    // `recall`: several searches and the text of what they find, in the same start.
    const recall = () => {
      const found = args.queries.map(([op, query]) => {
        if (!['search','find'].includes(op)) throw {code:'INVALID_INPUT'}
        const {hits, truncated} = run(op, {query, limit:args.limit})
        return {ids:hits.map(h => h.record_id), truncated}
      })
      const ids = [...new Set(found.flatMap(f => f.ids))]
      return {records:ids.map(record_id => run('get', {record_id})), found, capacity:run('status', {}).backup}
    }
    const result = action === 'recall' ? recall() :
      action === 'get' ? args.map(a => run('get', a)) : run(action, args)
    process.stdout.write(JSON.stringify(result)+'\n')
    for (const w of store.warnings) process.stderr.write(JSON.stringify(w)+'\n')
  } finally {store.close()}
} catch (e) {
  process.stderr.write(JSON.stringify({error:e.code || 'UNAVAILABLE'})+'\n')
  process.exitCode = 1
}
