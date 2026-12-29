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
      // With `cut`, only the start of each text comes back, with its length. Whole notes by the
      // hundred would not fit in one answer. Cut by characters, never through one.
      const short = row => {
        if (!args.cut || row.text === null) return row
        const chars = Array.from(row.text)
        return {...row, text:chars.slice(0, args.cut).join(''), length:chars.length}
      }
      const answer = {records:ids.map(record_id => short(run('get', {record_id}))), found,
        capacity:run('status', {}).backup}
      // A search gives the latest saved and has no next page. When one of the first `whole`
      // searches leaves some out, the export of this read-only store tells what is further back.
      const left = f => f.truncated ?? f.ids.length >= args.limit
      if (found.slice(0, args.whole ?? 0).some(left)) {
        try {
          answer.whole = run('export', {}).records.filter(r => r.text !== null)
            .map(({id, source_ref, observed_at, recorded_at, text}) =>
              short({record_id:id, source_ref, observed_at, recorded_at, text}))
        } catch (e) {
          // What was found still serves, and Savia2 says what it lacks. Being over the limit of an
          // export is expected in a large memory. Anything else is a failure, and is told by its code.
          if (e?.code !== 'LIMIT_EXCEEDED') answer.failed = e?.code || 'UNAVAILABLE'
        }
      }
      return answer
    }
    const result = action === 'recall' ? recall() :
      action === 'get' ? args.map(a => run('get', a)) : run(action, args)
    process.stdout.write(JSON.stringify(result)+'\n')
    for (const w of store.warnings) process.stderr.write(JSON.stringify(w)+'\n')
  } finally {store.close()}
} catch (e) {
  // Without a detail the field is left out. Savia2 only uses the reasons that it knows.
  const detail = typeof e.detail === 'string' ? e.detail : undefined
  process.stderr.write(JSON.stringify({error:e.code || 'UNAVAILABLE', detail})+'\n')
  process.exitCode = 1
}
