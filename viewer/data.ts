export type Row = Record<string, string>
type Files = Record<string, string>
import { gunzipSync, strFromU8 } from 'fflate'
declare const PACKED: string
// The offline viewer carries the same samples as the server, compressed once at build time.
const DATA: { examples: Record<string, Files>; summary: string; breakout: string; scaling: string; samples: Record<string, string> } =
  JSON.parse(strFromU8(gunzipSync(Uint8Array.from(atob(PACKED), c => c.charCodeAt(0)))))
const business = ['decisions', 'ledger', 'trades', 'portfolio']
const modes = ['serial', 'pool', 'partition', 'dag', 'adaptive', 'precompute']
export const label = (s: string) =>
  s === 'dag' ? 'DAG' : s[0]?.toUpperCase() + s.slice(1).replaceAll('_', ' ')
export const num = (value: string | number) => Number(value).toLocaleString('en-IN')
export const hm = (s: string) => s.slice(11, 16)
export function money(v: string | bigint | number, plus = false) {
  const value = BigInt(v),
    n = value < 0n ? -value : value
  return (
    (value < 0n ? '−' : plus && value > 0n ? '+' : '') +
    '₹' +
    (n / 100n).toLocaleString('en-IN') +
    '.' +
    String(n % 100n).padStart(2, '0')
  )
}
// The engine uses a restricted CSV dialect. Symbols and enum fields cannot contain separators.
export function csv(s: string): Row[] {
  const [head, ...lines] = s.trimEnd().split(/\r?\n/),
    keys = head.split(',')
  if (!head || new Set(keys).size !== keys.length) throw Error('Invalid column names')
  return lines.map((line) => {
    const fields = line.split(',')
    if (fields.length !== keys.length) throw Error('Truncated row')
    const row: Row = Object.create(null)
    keys.forEach((key, i) => {
      row[key] = fields[i]
    })
    return row
  })
}
export const templates = DATA.samples
export const summary = csv(DATA.summary)
export const breakout = csv(DATA.breakout)
export const scaling = csv(DATA.scaling)
export type Run = {
  name: string
  source: string
  files: Files
  c: Row
  m: Row
  manifest: Row
  decisions: Row[]
  ledger: Row[]
  trades: Row[]
  portfolio: Row[]
  trace: Row[]
  workers: Row[]
  policy: Row[]
  graph: Row[]
  state: string
  error: string
  key: string
  rank: boolean
}
export function parse(name: string, files: Files, source: string, shared?: Run): Run {
  const r: Run = {
    name,
    files,
    source,
    c: {},
    m: {},
    manifest: {},
    decisions: [],
    ledger: [],
    trades: [],
    portfolio: [],
    trace: [],
    workers: [],
    policy: [],
    graph: [],
    state: 'Incomplete',
    error: '',
    key: '',
    rank: false,
  }
  try {
    if (files['status.txt']?.trim() !== 'complete' || /\.partial( \(\d+\))?$/.test(name))
      throw Error(files['status.txt']?.trim().split('\n')[1] || 'Missing completion marker')
    const read = (file: string, n: number, required: string) => {
      const text = files[file + '.csv']
      if (!text?.endsWith('\n')) throw Error('Missing or unfinished ' + file + '.csv')
      const rows =
        shared && business.includes(file) && shared.files[file + '.csv'] === text
          ? shared[file as 'decisions' | 'trades' | 'ledger' | 'portfolio']
          : csv(text)
      const keys = text.split('\n', 1)[0].trim().split(',')
      if (rows.length !== n || required.split(' ').some((k) => !keys.includes(k)))
        throw Error('Invalid ' + file + '.csv')
      return rows
    }
    const c = (r.c = read(
      'config',
      1,
      'version mode minutes symbols start_ist initial_cash_p quantity min_volume fill entry_cap_p prior_closes holding_bars fees_p slippage_p',
    )[0])
    const m = (r.m = read(
      'metrics',
      1,
      'mode workers samples elapsed_ns input_fnv64 trace queue_capacity bars_per_second p50_us p95_us p99_us cpu_pct peak_rss_bytes',
    )[0])
    const h = (r.manifest = read(
      'manifest',
      1,
      'schema_version run_id groups symbols decisions ledger_events trades trace_rows graph_nodes',
    )[0])
    if (
      !/^\d{4}-\d{2}-\d{2}T/.test(c.start_ist) ||
      !Number.isFinite(Date.parse(c.start_ist)) ||
      !/^\d+$/.test(h.trace_rows) ||
      !/^\d+$/.test(h.graph_nodes) ||
      !/^\d+$/.test(c.minutes) ||
      !/^\d+$/.test(c.symbols) ||
      (m.mode === 'serial' && m.workers !== '1') ||
      h.schema_version !== '2' ||
      c.version !== '1' ||
      !modes.includes(m.mode) ||
      !h.run_id ||
      h.mode !== m.mode ||
      c.mode !== m.mode ||
      h.workers !== m.workers ||
      h.groups !== c.minutes ||
      h.symbols !== c.symbols ||
      h.decisions !== m.samples ||
      +c.minutes * +c.symbols !== +m.samples ||
      !(+m.samples > 0 && +m.elapsed_ns > 0 && +m.workers > 0) ||
      !/^[0-9a-f]+$/.test(m.input_fnv64) ||
      !/^\d+$/.test(c.initial_cash_p) ||
      m.trace !== String(+(+h.trace_rows > 0)) ||
      (m.mode === 'adaptive' && !/^[01]$/.test(m.controlled ?? ''))
    )
      throw Error('Inconsistent run metadata')
    for (const key of [
      'p50_us',
      'p95_us',
      'p99_us',
      'bars_per_second',
      'elapsed_ns',
      'workers',
      'queue_capacity',
    ])
      if (!m[key]?.trim() || !Number.isFinite(+m[key]) || +m[key] < 0)
        throw Error('Invalid measurement in ' + key)
    r.decisions = read(
      'decisions',
      +m.samples,
      'bar_start_ist decision_ist symbol open_p close_p volume prior_1_p prior_2_p prior_3_p breakout bullish volume_ok signal reason trade_id',
    )
    r.ledger = read(
      'ledger',
      +h.ledger_events,
      'trade_id event symbol price_p cash_p reserved_p available_p time_ist reason quantity',
    )
    r.trades = read(
      'trades',
      +h.trades,
      'symbol quantity trade_id entry_ist entry_p exit_ist exit_p pnl_p',
    )
    r.portfolio = read(
      'portfolio',
      +h.groups,
      'close_ist value_p cash_p positions reserved_p pending realized_p',
    )
    if (+h.graph_nodes) r.graph = read('graph', +h.graph_nodes, 'name inputs node_id')
    if (m.mode === 'adaptive')
      r.policy = read(
        'policy',
        +h.groups,
        'group choice reason estimate_ns observed_ns dispatch_ns jobs peak_queue steals steal_attempts',
      )
    if (+h.trace_rows) {
      r.trace = read(
        'trace',
        +h.trace_rows,
        'run_id task_id group worker node depth start_ns end_ns wait_ns first_decision_id stride count prerequisites',
      )
      r.workers = read(
        'workers',
        +m.workers + Number(m.mode === 'adaptive'),
        'worker tasks task_wall_ns task_cpu_ns',
      )
      if (r.trace.some((v, i) => v.run_id !== h.run_id || +v.task_id !== i + 1))
        throw Error('Inconsistent task IDs')
    }
    if (!shared)
      for (const rows of [r.portfolio, r.trades, r.ledger, r.decisions]) {
        const keys = Object.keys(rows[0] || {}).filter((k) => k.endsWith('_p'))
        if (
          rows.some((row) =>
            keys.some((k) => !(k.startsWith('prior_') && !row[k]) && !/^-?\d+$/.test(row[k])),
          )
        )
          throw Error('Invalid money amount')
      }
    if (
      r.policy.some(
        (p, i) => +p.group !== i || !['batch', 'local', 'split'].includes(p.choice) || !p.reason,
      )
    )
      throw Error('Invalid scheduler policy')
    if (
      !shared &&
      r.decisions.some((d) => !['BUY', 'SELL', 'HOLD'].includes(d.signal) || !d.symbol || !d.reason)
    )
      throw Error('Invalid signal record')
    r.key = JSON.stringify([
      source,
      m.input_fnv64,
      Object.keys(c)
        .sort()
        .filter((k) => k !== 'mode')
        .map((k) => [k, c[k]]),
    ])
    r.state = 'Unverified'
  } catch (e) {
    r.error = String((e as Error).message)
  }
  return r
}
function difference(a: Run, b: Run) {
  for (const table of business) {
    const file = table + '.csv'
    if (a.files[file] === b.files[file]) continue
    const expected = a.files[file].trimEnd().split(/\r?\n/),
      actual = b.files[file].trimEnd().split(/\r?\n/)
    for (let i = 0; i < Math.max(expected.length, actual.length); i++) {
      if (expected[i] === actual[i]) continue
      if (!expected[i] || !actual[i] || !i) return file + ' differs at row ' + i
      const x = expected[i].split(','),
        y = actual[i].split(','),
        j = x.findIndex((v, k) => v !== y[k])
      return (
        file +
        ' · Record ' +
        i +
        ' · ' +
        expected[0].split(',')[j] +
        ' expected ' +
        x[j] +
        ', found ' +
        y[j]
      )
    }
  }
  return ''
}
export function verify(input: Run[]) {
  const refs = new Map<string, Run>()
  for (const r of input)
    if (
      r.key &&
      r.m.mode === 'serial' &&
      r.m.trace === '0' &&
      !r.files['comparison.txt']?.startsWith('MISMATCH') &&
      !refs.has(r.key)
    )
      refs.set(r.key, r)
  return input.map((r) => {
    if (!r.key) return r
    const ref = refs.get(r.key)
    const error =
      (ref && difference(ref, r)) ||
      (r.files['comparison.txt']?.startsWith('MISMATCH') ? r.files['comparison.txt'].trim() : '')
    const state = error
      ? 'Mismatch'
      : !ref
        ? 'Unverified'
        : r.m.mode === 'serial'
          ? 'Reference'
          : 'Matched'
    return {
      ...r,
      state,
      error,
      rank: !!ref && !error && r.m.trace === '0' && (!r.m.controlled || r.m.controlled === '0'),
    }
  })
}
export const examples = verify(
  Object.entries(DATA.examples).map(([name, files]) => parse(name, files, 'Demo')),
)
export async function readFolder(list: File[], existing: Run[]) {
  const groups = new Map<string, Files>()
  let size = 0
  for (const f of list) {
    if (
      !/^(status\.txt|comparison\.txt|(manifest|metrics|config|decisions|ledger|trades|portfolio|trace|workers|graph|policy)\.csv)$/.test(
        f.name,
      )
    )
      continue
    const name = f.webkitRelativePath.split('/').slice(0, -1).join('/') || 'Imported run'
    if (!groups.has(name)) groups.set(name, {})
    if ((size += f.size) > 128 * 1024 * 1024)
      throw Error('This import exceeds 128 MiB. Select a smaller set of run folders.')
    groups.get(name)![f.name] = await f.text()
  }
  if (!groups.size)
    throw Error('Choose a folder containing engine results such as status.txt and manifest.csv.')
  const used = new Set(existing.map((r) => r.name))
  return [...groups].map(([path, files]) => {
    let name = path,
      n = 1
    while (used.has(name)) name = path + ' (' + ++n + ')'
    used.add(name)
    return parse(name, files, 'Imported')
  })
}
