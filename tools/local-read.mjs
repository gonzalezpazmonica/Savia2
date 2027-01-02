// Uses the Store interface of Cortex, and how it marks a withdrawn text. No SQL, and model data is never imported as code.
// `get` takes a list and `recall` searches and reads, so that several steps cost one engine start.
// If a new edition of Cortex changes this inside, Savia2 reads through its MCP server instead.
import {pathToFileURL} from 'node:url'
import {join} from 'node:path'
import {createHash} from 'node:crypto'
import {existsSync, readFileSync, realpathSync} from 'node:fs'
process.umask(0o077)
const [src, scope, db, action] = process.argv.slice(2)
const load = name => import(pathToFileURL(join(src, name+'.ts')).href)
try {
  const {loadIdentity, isExpired} = await load('identity')
  const {Store} = await load('store')
  const {readBudget} = await load('mcp_budget')
  const marks = await load('marks').catch(() => ({}))
  const who = loadIdentity(scope)
  if (isExpired(who)) throw {code:'IDENTITY_EXPIRED'}
  if (!['get','search','find','recall','concluded'].includes(action)) throw {code:'INVALID_INPUT'}
  const args = JSON.parse(readFileSync(0,'utf8'))
  const store = new Store(db, true)
  try {
    if (isExpired(who)) throw {code:'IDENTITY_EXPIRED'}
    const run = (op, a) => store.execute(who.scope, op, a, readBudget(process.env))
    // An edition with fields gives kind and project with the note. Only those it has are added, so
    // that a note without them reads as it always did.
    const labels = ({kind, project}) => ({...(kind && {kind}), ...(project && {project})})
    const get = a => {
      if (!store.note) return run('get', a)
      const row = run('get', a)
      return {...row, ...labels(store.note(who.scope, a.record_id))}
    }
    // Every current note of an edition with fields, in the order saved, a page at a time. Of a very
    // large memory, the first and the latest ones.
    const every = short => {
      const reader = store.reader(who.scope)
      const first = [], latest = []
      let cursor, limit = 200, dropped = false
      do {
        let page
        try {
          page = reader.batch({schema_version:1,
            steps:[{op:'list', limit, text:true, ...(cursor && {cursor})}]}).steps[0]
        } catch (e) {
          // Long notes: fewer to a page.
          if (e?.code !== 'LIMIT_EXCEEDED' || limit === 1) throw e
          limit = Math.ceil(limit / 4)
          continue
        }
        for (const {record_id, version, source_ref, observed_at, recorded_at, text, kind, project} of page.records) {
          const row = short({record_id, version, source_ref, observed_at, recorded_at, text, ...labels({kind, project})})
          if (first.length < 500) first.push(row)
          else latest.push(row)
          if (latest.length > 8000) { latest.shift(); dropped = true }
        }
        cursor = page.next_cursor
      } while (cursor !== null)
      return {records:[...first, ...latest], dropped}
    }
    // For each beginning, whether a withdrawn note held it followed by `rest`, word for word; null if
    // this edition cannot tell. The store reads its ledger again for every text it is asked about, so
    // it is asked once, which also checks its key and its ledger. The thousands of forms of a phrase
    // are compared here with the marks of the ledger, made by the same function of that edition.
    const withdrawn = (starts, rest) => {
      if (!store.withdrawnBefore) return null
      const {namespace} = who.scope
      const ask = start => store.withdrawnBefore(namespace, start + rest).length > 0
      if (!marks.markOf || !marks.readKeyring || !marks.stateDir) return starts.map(ask)
      if (starts.length) ask(starts[0])
      const ring = marks.readKeyring()
      const mirror = join(marks.stateDir(), 'withdrawn',
        createHash('sha256').update(realpathSync(db)).digest('hex')+'.jsonl')
      const known = new Set()
      for (const file of [db+'.withdrawn', mirror]) {
        for (const line of existsSync(file) ? readFileSync(file, 'utf8').split('\n') : []) {
          try {
            const row = JSON.parse(line)
            if (row.namespace === namespace && typeof row.mark === 'string') known.add(row.mark)
          } catch { /* a line cut short says nothing; the store has already judged its ledger */ }
        }
      }
      const keys = [...new Set([...known].map(mark => mark.split(':')[0]))]
      return starts.map(start => keys.some(id =>
        known.has(marks.markOf(id, ring.keys.get(id), namespace, start + rest))))
    }
    // `recall`: several searches and the text of what they find, in the same start.
    const recall = () => {
      if (args.withdrawn) return {records:[], withdrawn:withdrawn(args.withdrawn, args.rest ?? '')}
      const found = args.queries.map(([op, query, only]) => {
        if (!['search','find'].includes(op)) throw {code:'INVALID_INPUT'}
        const {hits, truncated} = run(op, {query, limit:args.limit, ...labels(only ?? {})})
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
      if (args.all) return {...every(short), capacity:run('status', {}).backup}
      const answer = {records:ids.map(record_id => short(get({record_id}))), found,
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
    // `concluded`: every text that Cortex erases when these notes leave, besides their own: what was
    // concluded from them, at any depth, and what those conclusions said before. The store does not
    // give them, so its own modules are asked. An edition without claims concludes nothing.
    const concluded = async ids => {
      const claims = await load('claims').catch(() => null)
      if (!claims) {
        // Not finding the module is not the same as nothing concluded: the database may hold some.
        if (store.db.prepare("SELECT 1 FROM sqlite_schema WHERE name='claim_refs'").get() &&
            store.db.prepare('SELECT 1 FROM claim_refs WHERE derived_from IS NOT NULL').get()) {
          throw {code:'UNAVAILABLE'}
        }
        return []
      }
      if (!claims.hasClaims(store.db)) return []
      const history = await load('history').catch(() => null)
      const {namespace} = who.scope
      const below = claims.descendants(store.db, namespace, ids, Infinity)
      const before = history ? history.replacedBy(store.db, namespace, below) : []
      return [...new Set([...below, ...before])].filter(id => !ids.includes(id))
        .map(record_id => run('get', {record_id}).text ?? history?.textOf(store.db, namespace, record_id))
        .filter(text => typeof text === 'string')
    }
    const result = action === 'recall' ? recall() : action === 'concluded' ? await concluded(args) :
      action === 'get' ? args.map(get) : run(action, args)
    process.stdout.write(JSON.stringify(result)+'\n')
    for (const w of store.warnings) process.stderr.write(JSON.stringify(w)+'\n')
  } finally {store.close()}
} catch (e) {
  // Without a detail the field is left out. Savia2 only uses the reasons that it knows.
  const detail = typeof e.detail === 'string' ? e.detail : undefined
  process.stderr.write(JSON.stringify({error:e.code || 'UNAVAILABLE', detail})+'\n')
  process.exitCode = 1
}
