import { ThemeButton, useTheme, stored, store } from './theme'
import { api } from './transport'
import { Access, Account, Admin, Mark, Spark, type Identity } from './access'
import { useState, useEffect, useRef, useMemo, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Activity,
  PanelLeft,
  ShieldCheck,
  Menu,
  ChevronLeft,
  ChevronRight,
  PlusCircle,
  MinusCircle,
  Maximize2,
  Minimize2,
  RotateCcw,
  Settings2,
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  Bell,
  Bookmark,
  CalendarDays,
  ChartCandlestick,
  CheckCircle2,
  CircleUserRound,
  Database,
  Download,
  ExternalLink,
  FlaskConical,
  LineChart,
  ListFilter,
  Play,
  Plus,
  RefreshCw,
  Search,
  Star,
  Wallet,
  X,
} from 'lucide-react'

type Bar = [string, number, number, number, number, number]
type Member = { name: string; sector: string; key: string }
type Catalog = {
  indexHistory: [string, number][]
  trends: Record<string, number[]>
  members: Record<string, Member>
  start: string
  end: string
  session: string
  quotes: Record<string, Bar[]>
  rules: string[]
  daily: number
  minuteCount: number
  counts: Record<string, [number, string]>
  checks: Record<string, { matched: number; url: string }>
  revision: string
  pulse?: Pulse
}
type Config = {
  start: string
  end: string
  symbols: string[]
  rule: string
  hold: number
  workers: number
  fee: number
  slip: number
  halt: number
  limit: number
  allocation: number
  capital: number
}
type Order = [string, string, string, number, number, number]
type Book = {
  date?: string
  cash: number
  positions: Record<string, number>
  orders: Order[]
  step: number
  version: number
}
type User = Identity & {
  watch: string[]
  alerts: Record<string, [number, boolean]>
  saved: Config[]
  books: Record<string, Book>
}
type Props = {
  data: Catalog
  user: User
  symbol: string
  pick: (s: string) => void
  act: (path: string, p?: object) => Promise<boolean>
  report: (msg: string) => void
}
type Result = {
  dates: string[]
  config: Config
  benchmark: number[]
  symbols: string[]
  workers: number
  trades: number[][]
  curve: number[]
  timings: number[][]
  sharpe: number | null
  cagr: number | null
  drawdown: number
  wins: number
  factor: number | null
  fees: number
  pnl: number
  skipped: number
  partial: string[]
  stopped: number
}
const index = 'NIFTY 50'
const numeric = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const money = (p: number) => (p < 0 ? '−' : '') + '₹' + numeric.format(Math.abs(p) / 100)
const pct = (n: number) => (n > 0 ? '+' : '') + (n * 100).toFixed(2) + '%'
const tone = (n: number) => (n > 0 ? 'up' : n < 0 ? 'down' : '')
const num = (n: number) => n.toLocaleString('en-IN')
const fmt = (s: string) =>
  new Date(s.slice(0, 10) + 'T12:00:00Z').toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
const change = (rows: Bar[]) => rows[1][4] / rows[0][4] - 1
const label = (s: string) => (s.length > 10 ? s.slice(11, 16) : fmt(s))
const short = (s: string) => (s.length > 10 ? s.slice(11, 16) : fmt(s).split(' ').slice(0, 2).join(' '))
function csv(name: string, rows: (string | number)[][]) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(
    new Blob(
      [
        rows
          .map((row) => row.map((x) => '"' + String(x).replaceAll('"', '""') + '"').join(','))
          .join('\r\n'),
      ],
      { type: 'text/csv' },
    ),
  )
  a.download = name + '.csv'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
function Seg({ items, current, set }: { items: string[]; current: string; set: (x: string) => void }) {
  return (
    <div className="seg">
      {items.map((x) => (
        <button key={x} type="button" aria-pressed={x === current} onClick={() => set(x)}>
          {x}
        </button>
      ))}
    </div>
  )
}
function SymbolSelect({
  data,
  symbol,
  pick,
  include = false,
}: {
  data: Catalog
  symbol: string
  pick: (s: string) => void
  include?: boolean
}) {
  return (
    <select
      aria-label="Select instrument"
      className="stock"
      value={symbol}
      onChange={(e) => pick(e.target.value)}
    >
      {[...(include ? [index] : []), ...Object.keys(data.members).sort()].map((s) => (
        <option key={s}>{s}</option>
      ))}
    </select>
  )
}
function Explorer({
  symbol,
  history,
  count,
  candles,
  points,
  minutes,
}: {
  symbol: string
  history: Bar[]
  count: number
  candles: boolean
  points: boolean
  minutes: boolean
}) {
  const [size, resize] = useState(count),
    [offset, pan] = useState(0),
    [ma, indicator] = useState(false),
    [full, expand] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (full) dialog.current?.showModal()
  }, [full])
  const visible = Math.min(size, count),
    back = Math.min(offset, count - visible)
  const end = history.length - back
  const start = end - visible
  const slice = useMemo(() => history.slice(start, end), [history, start, end])
  const average = useMemo(() => {
    if (!ma) return
    const values: number[] = []
    for (let i = Math.max(start, 19); i < end; i++) {
      let sum = 0
      for (let k = 0; k < 20; k++) sum += history[i - k][4]
      values.push(sum / 20)
    }
    return values
  }, [ma, history, start, end])
  const move = (n: number) => pan(Math.min(count - visible, Math.max(0, n)))
  const zoom = (scale: number) => {
    const next = Math.min(count, Math.max(12, Math.round(visible * scale)))
    resize(next)
    pan(Math.min(back, count - next))
  }
  const tools = (
    <div className="chart-tools row wrap">
      <button
        className="indicator"
        aria-pressed={ma}
        onClick={() => indicator(!ma)}
        title="Simple moving average of 20 closing prices"
      >
        <Activity />
        SMA 20{ma && average?.length ? ' · ' + numeric.format(average.at(-1)! / 100) : ''}
      </button>
      <div className="inline">
        <button
          className="icon"
          disabled={back + visible >= count}
          aria-label="Earlier bars"
          title="Earlier bars"
          onClick={() => move(back + Math.ceil(visible / 3))}
        >
          <ChevronLeft />
        </button>
        <button
          className="icon"
          disabled={!back}
          aria-label="Later bars"
          title="Later bars"
          onClick={() => move(back - Math.ceil(visible / 3))}
        >
          <ChevronRight />
        </button>
        <button
          className="icon"
          disabled={visible === count}
          aria-label="Zoom out"
          title="Zoom out"
          onClick={() => zoom(1.6)}
        >
          <MinusCircle />
        </button>
        <button
          className="icon"
          disabled={visible <= 12}
          aria-label="Zoom in"
          title="Zoom in"
          onClick={() => zoom(0.625)}
        >
          <PlusCircle />
        </button>
        <button
          className="icon"
          disabled={visible === count}
          aria-label="Reset zoom"
          title="Reset zoom"
          onClick={() => {
            resize(count)
            pan(0)
          }}
        >
          <RotateCcw />
        </button>
        <button
          className="icon"
          aria-label={full ? 'Close expanded chart' : 'Expand chart'}
          title={full ? 'Close expanded chart' : 'Expand chart'}
          onClick={() => expand(!full)}
        >
          {full ? <Minimize2 /> : <Maximize2 />}
        </button>
      </div>
    </div>
  )
  const graph = (
    <>
      {tools}
      <Chart
        bars={slice}
        candles={candles}
        points={points}
        average={average}
        pan={visible < count ? move : undefined}
        offset={back}
      />
      <div className="row wrap foot">
        <small>
          {minutes ? fmt(slice[0][0].slice(0, 10)) + ' · ' : ''}
          {label(slice[0][0])} – {label(slice.at(-1)![0])}
          {minutes ? ' IST' : ''}
        </small>
        <small>
          {num(visible)} {minutes ? 'minutes' : 'sessions'}
          {back || visible < count ? ' · Drag to pan' : ''}
        </small>
      </div>
    </>
  )
  return full ? (
    <dialog
      className="expanded"
      ref={dialog}
      onCancel={() => expand(false)}
      aria-label="Expanded price chart"
    >
      <h2>
        {symbol} · {minutes ? '1 min' : 'Daily'}
      </h2>
      {graph}
    </dialog>
  ) : (
    graph
  )
}

function Chart({
  bars,
  compare,
  average,
  pan,
  offset = 0,
  candles = false,
  points = false,
}: {
  bars: Bar[]
  compare?: number[]
  average?: number[]
  pan?: (n: number) => void
  offset?: number
  candles?: boolean
  points?: boolean
}) {
  const drag = useRef<{ x: number; offset: number } | null>(null)
  const [at, hover] = useState<number | null>(null)
  const id = at === null ? bars.length - 1 : Math.min(at, bars.length - 1)
  const W = 790,
    H = 221,
    n = bars.length
  const lo = Math.min(
      ...bars.map((b) => (candles ? b[3] : b[4])),
      ...(compare || []),
      ...(average || []),
    ),
    hi = Math.max(...bars.map((b) => (candles ? b[2] : b[4])), ...(compare || []), ...(average || []))
  const step = (hi - lo || 100) / 4
  const y = (v: number) => 8 + (((hi - v) / step) * (H - 16)) / 4
  const x = (i: number) => ((i + 0.5) * W) / n
  const path = (vals: number[]) =>
    vals.map((v, i) => (i ? 'L' : 'M') + x(i).toFixed(2) + ' ' + y(v).toFixed(2)).join(' ')
  const curve = useMemo(() => path(bars.map((b) => b[4])), [bars, hi, lo])
  const volume = Math.max(0, ...bars.map((b) => b[5]))
  const candleWidth = Math.max(0.65, Math.min(15, (W / n) * 0.68))
  const price = (v: number) => (points ? numeric.format(v / 100) : money(v))
  const a = bars[id]
  return (
    <div
      className="chart"
      role="slider"
      tabIndex={0}
      aria-label="Explore chart"
      aria-valuemin={0}
      aria-valuemax={n - 1}
      aria-valuenow={id}
      aria-valuetext={label(a[0]) + ' ' + price(a[4])}
      onPointerDown={(e) => {
        if (pan) {
          e.currentTarget.setPointerCapture(e.pointerId)
          drag.current = { x: e.clientX, offset }
        }
      }}
      onLostPointerCapture={() => {
        drag.current = null
      }}
      onPointerMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect()
        if (drag.current && pan) {
          pan(drag.current.offset + Math.round((n * (e.clientX - drag.current.x)) / r.width))
          return
        }
        hover(Math.max(0, Math.min(n - 1, Math.floor((n * (e.clientX - r.left)) / r.width))))
      }}
      onPointerLeave={() => hover(null)}
      onBlur={() => hover(null)}
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
          e.preventDefault()
          hover(Math.min(n - 1, Math.max(0, id + (e.key === 'ArrowLeft' ? -1 : 1))))
        }
        if (e.key === 'Escape') hover(null)
      }}
    >
      {[0, 1, 2, 3, 4].map((i) => (
        <div className="gridline" key={i} style={{ top: y(hi - step * i) / 2.7 + '%' }}>
          <span>{num(Math.round((hi - step * i) / 100))}</span>
        </div>
      ))}
      {useMemo(
        () => (
          <svg viewBox="0 0 790 270" preserveAspectRatio="none">
            <defs>
              <linearGradient id="fade" x2="0" y2="1">
                <stop stopColor="#386aff" stopOpacity=".22" />
                <stop offset="1" stopColor="#386aff" stopOpacity=".01" />
              </linearGradient>
            </defs>
            {volume > 0 &&
              bars.map((b, i) => (
                <rect
                  key={i}
                  x={x(i) - candleWidth / 2}
                  width={candleWidth}
                  y={268 - (37 * b[5]) / volume}
                  height={(37 * b[5]) / volume}
                  fill={b[4] >= b[1] ? '#98ded0' : '#ffb5c2'}
                />
              ))}
            {compare && (
              <path
                d={path(compare)}
                fill="none"
                stroke="#a5adc6"
                strokeWidth="1.7"
                vectorEffect="non-scaling-stroke"
              />
            )}
            {candles ? (
              bars.map((b, i) => {
                const color = b[4] >= b[1] ? 'var(--rise)' : 'var(--fall)'
                return (
                  <g key={i}>
                    <path d={'M' + x(i) + ' ' + y(b[2]) + 'V' + y(b[3])} stroke={color} />
                    <rect
                      x={x(i) - candleWidth / 2}
                      width={candleWidth}
                      y={Math.min(y(b[1]), y(b[4]))}
                      height={Math.max(1, Math.abs(y(b[1]) - y(b[4])))}
                      fill={color}
                    />
                  </g>
                )
              })
            ) : (
              <>
                <path d={curve + ' L' + x(n - 1) + ' 225 L' + x(0) + ' 225 Z'} fill="url(#fade)" />
                <path
                  d={curve}
                  fill="none"
                  stroke="var(--curve)"
                  strokeLinejoin="round"
                  strokeWidth="2.2"
                  vectorEffect="non-scaling-stroke"
                />
              </>
            )}
            {!!average?.length && (
              <path
                d={average
                  .map((v, i) => (i ? 'L' : 'M') + x(i + n - average.length) + ' ' + y(v))
                  .join(' ')}
                fill="none"
                stroke="var(--average)"
                strokeWidth="1.7"
                vectorEffect="non-scaling-stroke"
              />
            )}
          </svg>
        ),
        [bars, compare, average, candles, hi, lo],
      )}
      {at !== null && (
        <div className="level" style={{ top: y(a[4]) / 2.7 + '%' }}>
          <span>{numeric.format(a[4] / 100)}</span>
        </div>
      )}
      {[0, 0.25, 0.5, 0.75, 1].map((r) => (
        <span className="tick" key={r} style={{ left: r * 100 + '%' }}>
          {bars.at(-1)![0].slice(0, 4) !== bars[0][0].slice(0, 4)
            ? fmt(bars[Math.round(r * (n - 1))][0]).slice(-8)
            : short(bars[Math.round(r * (n - 1))][0])}
        </span>
      ))}
      {at !== null && (
        <div className="cursor" style={{ left: (x(id) / W) * 100 + '%' }}>
          <aside style={id > n / 2 ? { right: 6 } : { left: 6 }}>
            {label(a[0])}
            <br />
            {compare ? 'Equity ' : 'Close '}
            {price(a[4])}
            {compare ? (
              <>
                <br />
                Index {money(compare[id])}
              </>
            ) : (
              <>
                <br />
                Open {price(a[1])}
                <br />
                High {price(a[2])}
                <br />
                Low {price(a[3])}
                {volume > 0 && (
                  <>
                    <br />
                    Vol {num(a[5])}
                  </>
                )}
              </>
            )}
          </aside>
        </div>
      )}
    </div>
  )
}
function Stat({
  title,
  value,
  sub,
  color = '',
  icon,
}: {
  title: string
  value: string
  sub: ReactNode
  color?: string
  icon?: ReactNode
}) {
  return (
    <div className="card stat">
      <div className="row">
        {title}
        {icon}
      </div>
      <strong className={color}>{value}</strong>
      <small>{sub}</small>
    </div>
  )
}
function Delta({ n }: { n: number }) {
  return (
    <span className={'delta ' + tone(n)}>
      {n > 0 ? <ArrowUpRight /> : n < 0 ? <ArrowDownRight /> : null}
      {pct(n)}
    </span>
  )
}
function Markets({ data, user, symbol, pick, act, report, trade }: Props & { trade: () => void }) {
  const [range, setRange] = useState('3M'),
    [kind, setKind] = useState(() => (stored('pt-candles') ? 'Candles' : 'Line')),
    [query, search] = useState(''),
    [sector, setSector] = useState('All sectors'),
    [sort, sortBy] = useState('Change')
  const [series, setSeries] = useState<{ daily: Bar[]; minutes: Bar[] } | null>(null)
  const [alert, toggle] = useState(false)
  useEffect(() => {
    let active = true
    setSeries(null)
    toggle(false)
    api<{ daily: Bar[]; minutes: Bar[] }>('bars', { symbol })
      .then((v) => {
        if (active) setSeries(v)
      })
      .catch((e) => report(e.message))
    return () => {
      active = false
    }
  }, [symbol, data.revision])
  const q = data.quotes,
    prices = data.pulse?.prices || {}
  const active = data.pulse?.phase === 'open' && Object.keys(prices).length > 0
  const priceFor = (s: string) => prices[s]?.price ?? q[s][1][4]
  const move = (s: string) =>
    prices[s] ? prices[s].price / (prices[s].previous || q[s][1][4]) - 1 : change(q[s])
  const names = Object.keys(data.members).sort(
    (a, b) => Number(!!prices[b]) - Number(!!prices[a]) || move(b) - move(a),
  )
  const ranked = active ? names.filter((s) => prices[s]) : names
  const gain = ranked[0],
    loss = ranked.at(-1),
    up = ranked.filter((s) => move(s) > 0).length,
    down = ranked.filter((s) => move(s) < 0).length
  const close = priceFor(symbol),
    isIndex = symbol === index
  const daily = series?.daily || [],
    last = daily.at(-1)?.[0] || data.end
  const from = new Date(last + 'T00:00Z')
  from.setUTCMonth(from.getUTCMonth() - ({ '1M': 1, '3M': 3, '1Y': 12, '5Y': 60 }[range] || 1))
  const bars =
    (range === '1D' && !isIndex
      ? series?.minutes
      : daily.filter((b) => b[0] >= from.toISOString().slice(0, 10))) || []
  const shown = names.filter(
    (s) =>
      (sector === 'All sectors' || data.members[s].sector === sector) &&
      (s + ' ' + data.members[s].name).toLowerCase().includes(query.toLowerCase()),
  )
  if (sort === 'Symbol') shown.sort()
  if (sort === 'Volume') shown.sort((a, b) => q[b][1][5] - q[a][1][5])
  const choose = (s: string) => {
    if (s === index && range === '1D') setRange('3M')
    pick(s)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }
  const watch = (s: string) => (
    <button
      className="icon"
      title={user.watch.includes(s) ? 'Remove from watchlist' : 'Add to watchlist'}
      aria-label={'Watch ' + s}
      onClick={() => act('watch', { symbol: s })}
    >
      <Star
        fill={user.watch.includes(s) ? '#f6b831' : 'none'}
        color={user.watch.includes(s) ? '#e9a21b' : 'currentColor'}
      />
    </button>
  )
  return (
    <>
      <div className="stats">
        <button onClick={() => choose(index)}>
          <Stat
            title="NIFTY 50"
            icon={<LineChart />}
            value={numeric.format(priceFor(index) / 100)}
            sub={
              <>
                <Delta n={move(index)} /> {active && !prices[index] ? 'Last close' : 'vs prior close'}
              </>
            }
          />
        </button>
        <Stat
          title={active ? 'Breadth · ' + ranked.length + ' priced' : 'Market breadth'}
          icon={<Activity />}
          value={up + ' up · ' + down + ' down'}
          sub={
            <div className="breadth">
              <div style={{ width: (up * 100) / Math.max(1, ranked.length) + '%' }} />
            </div>
          }
        />
        {[gain, loss].map((s, i) =>
          !s || (i === 1 && s === gain) ? (
            <Stat
              key={i}
              title={i ? 'Top loser' : 'Top gainer'}
              icon={<Activity />}
              value="—"
              sub="Awaiting prices"
            />
          ) : (
            <button key={s + i} onClick={() => choose(s)}>
              <Stat
                title={i ? 'Top loser' : 'Top gainer'}
                icon={i ? <ArrowDownRight /> : <ArrowUpRight />}
                value={s}
                sub={
                  <>
                    <Delta n={move(s)} /> {money(priceFor(s))}
                  </>
                }
              />
            </button>
          ),
        )}
      </div>
      <div className="overview">
        <section className="card price">
          <div className="row wrap">
            <div>
              <div className="inline">
                <SymbolSelect {...{ data, symbol, pick: choose }} include />
                {!isIndex && watch(symbol)}
              </div>
              <small>{isIndex ? 'NSE benchmark · points' : data.members[symbol].name + ' · NSE'}</small>
            </div>
            <div className="inline">
              {!isIndex && (
                <button className="outline" onClick={() => toggle(!alert)}>
                  <Bell />
                  {user.alerts[symbol] ? 'Edit alert' : 'Alert'}
                </button>
              )}
              <button className="primary" disabled={isIndex} onClick={trade}>
                Paper trade
              </button>
            </div>
          </div>
          {alert && !isIndex && (
            <form
              className="alert inline wrap"
              onSubmit={async (e) => {
                e.preventDefault()
                const form = new FormData(e.currentTarget)
                if (
                  await act('alert', {
                    symbol,
                    target: Math.round(Number(form.get('price')) * 100),
                    above: form.get('test') === 'At or above',
                  })
                )
                  toggle(false)
              }}
            >
              <select
                name="test"
                defaultValue={user.alerts[symbol]?.[1] === false ? 'At or below' : 'At or above'}
              >
                <option>At or above</option>
                <option>At or below</option>
              </select>
              <input
                name="price"
                aria-label="Alert price"
                type="number"
                min=".01"
                step=".01"
                defaultValue={(user.alerts[symbol]?.[0] || close) / 100}
                required
              />
              <button className="primary">Save</button>
              {user.alerts[symbol] && (
                <button
                  type="button"
                  onClick={() => {
                    act('alert', { symbol, target: 0 })
                    toggle(false)
                  }}
                >
                  Remove
                </button>
              )}
              <small>
                Checked against fresh quotes when available, otherwise the last verified close.
              </small>
            </form>
          )}
          <div className="row wrap quote">
            <div className="inline">
              <strong>{isIndex ? numeric.format(close / 100) : money(close)}</strong>
              <Delta n={move(symbol)} />
              <small>
                {prices[symbol]
                  ? (prices[symbol].broker ? 'Last trade · ' : 'Minute close · ') +
                    prices[symbol].stamp.slice(11, 19) +
                    ' IST'
                  : 'Close · ' + fmt(data.end)}
              </small>
            </div>
            <div className="inline">
              <Seg
                items={[...(!isIndex && series?.minutes.length ? ['1D'] : []), '1M', '3M', '1Y', '5Y']}
                current={range}
                set={setRange}
              />
              <button
                className="icon outline"
                aria-label="Toggle candles"
                onClick={() => {
                  store('pt-candles', kind === 'Line')
                  setKind(kind === 'Line' ? 'Candles' : 'Line')
                }}
              >
                {kind === 'Line' ? <ChartCandlestick /> : <LineChart />}
              </button>
            </div>
          </div>
          {active && (
            <small className="history-stamp">
              Historical chart · through {fmt(range === '1D' ? data.session : data.end)}
            </small>
          )}
          {bars.length ? (
            <Explorer
              key={symbol + range}
              symbol={symbol}
              history={range === '1D' && !isIndex ? series!.minutes : daily}
              count={bars.length}
              candles={kind !== 'Line'}
              points={isIndex}
              minutes={range === '1D' && !isIndex}
            />
          ) : (
            <div className="empty">Loading bars…</div>
          )}
        </section>
        <section className="card list">
          <div className="row">
            <h2>
              <Star />
              Watchlist
            </h2>
            <small>{user.watch.length} stocks</small>
          </div>
          <div className="watch">
            {!user.watch.length && <p className="empty">Star a stock below to track it here.</p>}
            {user.watch
              .filter((s) => data.members[s])
              .map((s) => (
                <div key={s} className={'row watchrow ' + (symbol === s ? 'selected' : '')}>
                  <button onClick={() => choose(s)}>
                    <b>{s}</b>
                    <small>{data.members[s].sector}</small>
                  </button>
                  <span className={'micro ' + tone(move(s))}>
                    <Spark values={data.trends[s]} />
                  </span>
                  <div>
                    <b>{money(priceFor(s))}</b>
                    {active && !prices[s] && <small>Last close</small>}
                    <small className={tone(move(s))}>{pct(move(s))}</small>
                  </div>
                  {watch(s)}
                </div>
              ))}
          </div>
          <a className="all" href="#universe">
            <Plus />
            Manage watchlist
          </a>
        </section>
      </div>
      {Object.keys(user.alerts).length > 0 && (
        <section className="card inline wrap alerts">
          <h2>
            <Bell />
            Alerts
          </h2>
          {Object.entries(user.alerts)
            .filter(([s]) => data.members[s])
            .map(([s, [v, above]]) => (
              <button key={s} className="outline" onClick={() => choose(s)}>
                {s} {above ? '≥' : '≤'} {money(v)}{' '}
                {(above ? priceFor(s) >= v : priceFor(s) <= v)
                  ? prices[s]
                    ? '· Hit at quote'
                    : '· Hit at close'
                  : '· Waiting'}
              </button>
            ))}
        </section>
      )}
      <section className="card universe" id="universe">
        <div className="row wrap toolbar">
          <h2>
            <ListFilter />
            NIFTY 50 stocks
          </h2>
          <div className="inline wrap">
            <label className="search">
              <Search />
              <input
                placeholder="Search stocks"
                value={query}
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <select aria-label="Sector" value={sector} onChange={(e) => setSector(e.target.value)}>
              {[
                'All sectors',
                ...Array.from(new Set(Object.values(data.members).map((m) => m.sector))).sort(),
              ].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
            <select aria-label="Sort by" value={sort} onChange={(e) => sortBy(e.target.value)}>
              <option>Change</option>
              <option>Volume</option>
              <option>Symbol</option>
            </select>
          </div>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  '',
                  'Stock',
                  'Sector',
                  active ? 'Price · IST' : 'Close',
                  '1D change',
                  active ? 'Prior high' : 'High',
                  active ? 'Prior low' : 'Low',
                  active ? 'Prior volume' : 'Volume',
                ].map((t) => (
                  <th key={t}>{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {shown.map((s) => (
                <tr key={s}>
                  <td>{watch(s)}</td>
                  <td>
                    <button onClick={() => choose(s)}>{s}</button>
                    <small>{data.members[s].name}</small>
                  </td>
                  <td>{data.members[s].sector}</td>
                  <td>
                    {money(priceFor(s))}
                    {active && <small>{prices[s]?.stamp.slice(11, 19) || 'Last close'}</small>}
                  </td>
                  <td>
                    <Delta n={move(s)} />
                  </td>
                  <td>{money(q[s][1][2])}</td>
                  <td>{money(q[s][1][3])}</td>
                  <td>{num(q[s][1][5])}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!shown.length && <p>No matching stocks.</p>}
        </div>
      </section>
    </>
  )
}
const descriptions: Record<string, string> = {
  Breakout: 'Close above the previous three closes and today’s open, with at least 500 shares traded.',
  Robust:
    'Breakout plus a close more than two median absolute deviations above the prior 31-day median.',
  SMA: '10-day simple average crosses above the 30-day average.',
  RSI: '14-day simple RSI below 30, calculated from closing prices.',
  MACD: '12/26-day MACD crosses above its 9-day signal after 35 closes.',
  Bollinger: 'Close below the 20-day average minus two population standard deviations.',
}
function Test({ data, symbol, user, act, report }: Props) {
  const [config, edit] = useState<Config>({
    start: data.start,
    end: data.end,
    rule: 'Breakout',
    capital: 100000,
    hold: 1,
    fee: 10,
    slip: 5,
    limit: 8,
    allocation: 10,
    halt: 20,
    workers: 2,
    symbols: [],
  })
  const [result, show] = useState<Result | null>(null),
    [busy, wait] = useState(false),
    [page, to] = useState(0)
  const [comparison, compare] = useState<Result[]>([])
  const compareAll = async () => {
    wait(true)
    report('')
    try {
      const runs: Result[] = []
      for (const rule of data.rules)
        runs.push(await api<Result>('test', { config: { ...config, rule } }))
      compare(runs)
      show(runs.find((x) => x.config.rule === config.rule) || runs[0])
      to(0)
    } catch (e) {
      report((e as Error).message)
    } finally {
      wait(false)
    }
  }
  const set = (k: string, v: unknown) => edit((prev) => ({ ...prev, [k]: v }))
  const scope = !config.symbols.length
    ? 'All 50'
    : config.symbols.length === 1
      ? 'Single stock'
      : 'Watchlist'
  const run = async (c: Config) => {
    wait(true)
    compare([])
    report('')
    try {
      show(await api<Result>('test', { config: c }))
      to(0)
    } catch (e) {
      report((e as Error).message)
    } finally {
      wait(false)
    }
  }
  useEffect(() => {
    run(config)
  }, [])
  const field = (k: keyof Config, title: string, min: number, max: number) => (
    <label>
      {title}
      <input
        required
        type="number"
        value={String(config[k])}
        min={min}
        max={max}
        onChange={(e) => set(k, +e.target.value)}
      />
    </label>
  )
  const r = result
  const median = (k: number) =>
    r ? r.timings.map((t) => t[k] / 1e6).sort((a, b) => a - b)[Math.floor(r.timings.length / 2)] : 0
  const headings = [
    'Symbol',
    'Entry',
    'Exit',
    'Quantity',
    'Buy (₹)',
    'Sell (₹)',
    'Fees (₹)',
    'Net P&L (₹)',
  ]
  const trades = r
    ? r.trades.map(([s, a, b, n, buy, sell, fees, pnl]) => [
        r.symbols[s],
        r.dates[a],
        r.dates[b],
        n,
        buy / 100,
        sell / 100,
        fees / 100,
        pnl / 100,
      ])
    : []
  return (
    <div className="layout">
      <div>
        <form
          className="card settings"
          onSubmit={(e) => {
            e.preventDefault()
            run(config)
          }}
        >
          <h2>
            <FlaskConical />
            Strategy settings
          </h2>
          <label>
            Strategy
            <select
              aria-label="Strategy"
              value={config.rule}
              onChange={(e) => set('rule', e.target.value)}
            >
              {data.rules.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <p>{descriptions[config.rule]}</p>
          <label>
            Stock universe
            <select
              aria-label="Stock universe"
              value={scope}
              onChange={(e) =>
                set(
                  'symbols',
                  e.target.value === 'All 50'
                    ? []
                    : e.target.value === 'Single stock'
                      ? [symbol === index ? 'RELIANCE' : symbol]
                      : user.watch,
                )
              }
            >
              <option>All 50</option>
              <option>Single stock</option>
              <option disabled={user.watch.length < 2}>Watchlist</option>
            </select>
          </label>
          {scope === 'Single stock' && (
            <SymbolSelect data={data} symbol={config.symbols[0]} pick={(s) => set('symbols', [s])} />
          )}
          {scope === 'Watchlist' && <p>{config.symbols.join(', ')}</p>}
          <div className="fields">
            {(['start', 'end'] as const).map((k) => (
              <label key={k}>
                {k === 'start' ? 'From' : 'Through'}
                <input
                  required
                  type="date"
                  min={data.start}
                  max={data.end}
                  value={config[k]}
                  onChange={(e) => set(k, e.target.value)}
                />
              </label>
            ))}
            {field('capital', 'Capital (₹)', 1000, 100000000)}
            {field('workers', 'Workers', 1, 8)}
            {field('hold', 'Hold (sessions)', 1, 60)}
            {field('limit', 'Max positions', 1, 50)}
            {field('allocation', 'Order size (%)', 1, 100)}
            {field('halt', 'Drawdown halt (%)', 1, 100)}
            {field('fee', 'Fees (bps)', 0, 200)}
            {field('slip', 'Slippage (bps)', 0, 200)}
          </div>
          <p>
            Order size uses initial capital. Costs apply on each side. 10 bps = 0.1%. A halt blocks new
            entries for the rest of the run.
          </p>
          <button className="primary wide" disabled={busy}>
            <Play />
            {busy ? 'Checking both modes…' : 'Run backtest'}
          </button>
          <button className="outline wide" type="button" disabled={busy} onClick={compareAll}>
            <BarChart3 />
            Compare all strategies
          </button>
        </form>
        <div className="card saved">
          <h2>
            <Bookmark />
            Saved setups
          </h2>
          {!user.saved.length && <p>Save a result’s settings to rerun it here.</p>}
          {user.saved.map((c, i) => (
            <div key={i} className="row">
              <button
                disabled={busy}
                onClick={() => {
                  edit(c)
                  run(c)
                }}
              >
                {c.rule} · {c.symbols.length || 50} stocks
                <small>
                  {c.start} – {c.end}
                </small>
              </button>
              <button
                className="icon"
                aria-label="Remove setup"
                onClick={() => act('forget', { index: i })}
              >
                <X />
              </button>
            </div>
          ))}
        </div>
      </div>
      {!r ? (
        <div className="card empty">
          {busy ? 'Running serial and parallel…' : 'Choose a range and run the strategy.'}
        </div>
      ) : (
        <div className="results">
          <section className="card">
            <div className="row wrap">
              <h2>
                <LineChart />
                {r.config.rule} · {r.symbols.length === 1 ? r.symbols[0] : r.symbols.length + ' stocks'}
              </h2>
              <button className="outline" onClick={() => act('save', { config: r.config })}>
                <Bookmark />
                Save setup
              </button>
            </div>
            <small>
              {fmt(r.dates[0])} – {fmt(r.dates.at(-1)!)} · {num(r.dates.length)} sessions ·{' '}
              {money(r.curve[0])} initial cash
            </small>
            {JSON.stringify(config) !== JSON.stringify(r.config) && (
              <p className="notice">Settings changed. Run again to update these results.</p>
            )}
            <div className="metrics">
              {(
                [
                  ['Final equity', money(r.curve.at(-1)!)],
                  ['Total return', pct(r.pnl / r.curve[0])],
                  ['NIFTY 50', pct(r.benchmark.at(-1)! / r.benchmark[0] - 1)],
                  ['Max drawdown', pct(-r.drawdown)],
                  ['Sharpe ratio', r.sharpe?.toFixed(2) ?? '—'],
                  ['CAGR', r.cagr === null ? '—' : pct(r.cagr)],
                  ['Win rate', trades.length ? ((100 * r.wins) / trades.length).toFixed(1) + '%' : '—'],
                  ['Profit factor', r.factor?.toFixed(2) ?? '—'],
                ] as string[][]
              ).map(([k, v]) => (
                <div key={k}>
                  <small>{k}</small>
                  <b className={v.startsWith('+') ? 'up' : v.startsWith('-') ? 'down' : ''}>{v}</b>
                </div>
              ))}
            </div>
            <div className="inline key">
              <i />
              Portfolio
              <i />
              NIFTY 50 on equal capital
            </div>
            <Chart
              bars={r.curve.map((v, i) => [r.dates[i], 0, 0, 0, v, 0])}
              compare={r.benchmark.map((v) => (v * r.curve[0]) / r.benchmark[0])}
            />
            {r.stopped >= 0 && (
              <p className="notice">
                Drawdown halt triggered on {fmt(r.dates[r.stopped])}. Scheduled exits still filled.
              </p>
            )}
            <p>
              Signals at close, fills at the next open. {r.config.hold} session hold · {r.config.fee} bps
              fees + {r.config.slip} bps slippage per side. {num(r.skipped)} entries skipped by risk
              limits or available cash.{' '}
              {r.partial.length ? 'Partial history: ' + r.partial.join(', ') + '.' : ''}
            </p>
            <small>
              Today’s constituent list introduces survivorship bias. Provider prices, no additional
              dividend credits. Sharpe assumes a zero risk-free rate. CAGR needs one year.
            </small>
          </section>
          {comparison.length > 0 && (
            <section className="card universe">
              <div className="toolbar">
                <h2>Strategies on the same dates and budget</h2>
                <small>
                  Select a strategy to inspect its trades. All runs use the same hold and risk settings.
                </small>
              </div>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      {['Strategy', 'Trades', 'Return', 'Drawdown', 'Sharpe', 'Net P&L'].map((h) => (
                        <th key={h}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {comparison.map((x) => (
                      <tr key={x.config.rule} className={x === r ? 'selected' : ''}>
                        <td>
                          <button
                            onClick={() => {
                              show(x)
                              edit(x.config)
                              to(0)
                            }}
                          >
                            {x.config.rule}
                          </button>
                        </td>
                        <td>{num(x.trades.length)}</td>
                        <td className={tone(x.pnl)}>{pct(x.pnl / x.curve[0])}</td>
                        <td>{pct(-x.drawdown)}</td>
                        <td>{x.sharpe?.toFixed(2) ?? '—'}</td>
                        <td>{money(x.pnl)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          <section className="card performance">
            <div className="row wrap">
              <h2>
                <Activity />
                Engine comparison
              </h2>
              <small className="up">
                <CheckCircle2 /> Identical trades and balances
              </small>
            </div>
            {['Serial', r.workers > 1 ? 'Parallel · ' + r.workers : 'One worker'].map((s, i) => (
              <div className="speed" key={s}>
                <b>{s}</b>
                <div>
                  <i style={{ width: (median(i) / Math.max(median(0), median(1))) * 100 + '%' }} />
                </div>
                <b>{median(i).toFixed(3)} ms</b>
              </div>
            ))}
            <small>
              {r.workers === 1
                ? 'Single-worker replay. Select more stocks and workers to test parallel execution.'
                : (median(0) / median(1)).toFixed(2) +
                  '× serial speed · ' +
                  (median(0) > median(1) ? 'Parallel' : 'Serial') +
                  ' faster'}{' '}
              · Median of {r.timings.length} paired trials. Engine time includes worker setup on first
              use and excludes file I/O.
            </small>
          </section>
          <section className="card universe">
            <div className="toolbar row wrap">
              <div>
                <h2>{num(trades.length)} closed trades</h2>
                <small>
                  {money(r.pnl)} net · {money(r.fees)} fees
                </small>
              </div>
              <div className="inline">
                <button
                  className="outline"
                  onClick={() =>
                    csv('equity', [
                      ['Date', 'Equity INR', 'Nifty points'],
                      ...r.dates.map((v, i) => [v, r.curve[i] / 100, r.benchmark[i] / 100]),
                    ])
                  }
                >
                  <Download />
                  Equity
                </button>
                <button className="outline" onClick={() => csv('trades', [headings, ...trades])}>
                  <Download />
                  Trades
                </button>
              </div>
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {headings.map((x) => (
                      <th key={x}>{x}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {trades.slice(page * 12, page * 12 + 12).map((t, i) => (
                    <tr key={i}>
                      {t.map((v, j) => (
                        <td key={j} className={j === 7 ? tone(+v) : ''}>
                          {j >= 4 ? numeric.format(+v) : v}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="toolbar row">
              <button disabled={!page} onClick={() => to(page - 1)}>
                Previous
              </button>
              <small>
                Page {page + 1} of {Math.max(1, Math.ceil(trades.length / 12))}
              </small>
              <button disabled={(page + 1) * 12 >= trades.length} onClick={() => to(page + 1)}>
                Next
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  )
}
type Quote = { symbol: string; price: number; stamp: string; broker: boolean; previous?: number }
type Pulse = {
  phase: 'unknown' | 'open' | 'closed' | 'preopen' | 'holiday'
  nextOpen?: string
  closes?: string
  holiday?: string
  prices: Record<string, Quote>
  source: 'websocket' | 'minute' | 'none'
  day: string
  asof: string
  revision: string
  target?: string
  refresh: 'unknown' | 'current' | 'pending' | 'updating' | 'retry'
}
function phaseLabel(p?: Pulse) {
  if (!p || p.phase === 'unknown') return 'Hours unavailable'
  if (p.phase === 'holiday') return p.holiday || 'Holiday'
  if (p.phase === 'preopen') return 'Before open'
  if (p.phase === 'closed') return 'Market closed'
  if (!Object.keys(p.prices).length) return 'Open · awaiting prices'
  return p.source === 'websocket' ? 'Live prices' : '1 min · delayed'
}
function FeedInfo({ data }: { data: Catalog }) {
  const p = data.pulse
  const open = p?.phase === 'open'
  const count = Object.keys(p?.prices || {}).filter((symbol) => symbol !== index).length
  return (
    <section className="feed-info" aria-label="NSE market status">
      <span
        className={
          'feed-chip ' + (open && count ? (p?.source === 'websocket' ? 'stream' : 'delayed') : '')
        }
      >
        <i />
        {phaseLabel(p)}
      </span>
      <span>
        {open
          ? count + ' of 50 stocks · closes ' + p?.closes?.slice(11, 16) + ' IST'
          : p?.nextOpen
            ? 'Next session · ' + fmt(p.nextOpen) + ' at ' + p.nextOpen.slice(11, 16) + ' IST'
            : 'Showing verified closing prices'}
      </span>
      <span className="feed-sync">
        {p?.refresh === 'updating'
          ? 'Checking NSE close…'
          : p?.refresh === 'retry'
            ? 'Close pending · retrying automatically'
            : p?.refresh === 'pending'
              ? 'Awaiting verified close'
              : p?.refresh === 'current'
                ? 'Auto-update on'
                : 'Checking exchange calendar'}
      </span>
    </section>
  )
}
function Paper({
  data,
  user,
  act,
  symbol,
  pick,
  report,
  updateFeed,
}: Props & { updateFeed: () => void }) {
  const [mode, select] = useState('Replay')
  const [replayMarks, mark] = useState<Record<string, number>>({}),
    [qty, size] = useState(1),
    [side, direction] = useState('Buy'),
    [busy, wait] = useState(false)
  const [candles, setBars] = useState<Bar[]>([])
  const live = mode === 'Live',
    sym = symbol === index ? 'RELIANCE' : symbol
  const book: Book = user.books[mode.toLowerCase()] || {
    cash: 10000000,
    positions: {},
    orders: [],
    step: 0,
    version: 0,
  }
  const stale = !live && book.date && book.date !== data.session
  const step = book.step
  const fire = async (action: string, extra: object = {}) => {
    wait(true)
    try {
      await act(action, { mode: mode.toLowerCase(), version: book.version, ...extra })
    } finally {
      wait(false)
    }
  }
  useEffect(() => {
    let active = true
    mark({})
    setBars([])
    if (!live) {
      api<Record<string, number>>('marks', { step })
        .then((m) => {
          if (active) mark(m)
        })
        .catch((e) => report(e.message))
      api<{ minutes: Bar[] }>('bars', { symbol: sym })
        .then((r) => {
          if (active) setBars(r.minutes.slice(0, step + 1))
        })
        .catch((e) => report(e.message))
      return () => {
        active = false
      }
    }
  }, [sym, live, step, data.revision])
  const quote = data.pulse?.prices[sym]
  const marks = live
    ? Object.fromEntries(Object.entries(data.pulse?.prices || {}).map(([s, item]) => [s, item.price]))
    : replayMarks
  const error =
    live && !quote
      ? data.pulse?.phase === 'open'
        ? 'Waiting for a fresh price. Paper orders are paused.'
        : 'No active NSE session. Replay is available.'
      : ''
  const price = stale ? 0 : live ? (quote?.symbol === sym ? quote.price : 0) : marks[sym] || 0
  const stamp = live ? quote?.stamp : candles.at(-1)?.[0]
  const positions = Object.entries(book.positions),
    value = positions.reduce((n, [s, q]) => n + q * marks[s], book.cash)
  const trigger = user.alerts[sym]
  return (
    <>
      <div className="row wrap caption">
        <Seg items={['Replay', 'Live']} current={mode} set={select} />
        <small>
          {live
            ? 'Upstox · ' + phaseLabel(data.pulse)
            : fmt(data.session) + ' · regular trading session, IST'}
        </small>
      </div>
      <div className="layout">
        <form
          className="card settings"
          onSubmit={(e) => {
            e.preventDefault()
            fire('order', { symbol: sym, qty, side, price })
          }}
        >
          <h2>
            <Wallet />
            Paper order
          </h2>
          <SymbolSelect data={data} symbol={sym} pick={pick} />
          <div className="row">
            <strong>{price ? money(price) : '—'}</strong>
            {live && (
              <button className="icon" aria-label="Refresh" type="button" onClick={updateFeed}>
                <RefreshCw />
              </button>
            )}
          </div>
          <small>
            {stamp
              ? fmt(stamp) +
                ' · ' +
                stamp.slice(11, 16) +
                ' IST · ' +
                (live && quote?.broker ? 'Last trade' : 'Minute close')
              : 'No fresh quote'}
          </small>
          {!!price && trigger && (trigger[1] ? price >= trigger[0] : price <= trigger[0]) && (
            <p className="notice">Price alert hit at {money(trigger[0])}</p>
          )}
          {stale && (
            <p className="notice">
              This book belongs to {book.date}. Export and reset to trade the new session.
            </p>
          )}
          {error && <p className="notice">{error}</p>}
          {!live && (
            <>
              <input
                type="range"
                aria-label="Replay progress"
                min="0"
                max="374"
                value={step}
                readOnly
                disabled
              />
              <div className="inline">
                {[1, 15, 60].map((n) => (
                  <button
                    type="button"
                    className="outline"
                    key={n}
                    disabled={busy || step === 374}
                    onClick={() => fire('advance', { step: n })}
                  >
                    +{n}m
                  </button>
                ))}
              </div>
            </>
          )}
          <Seg items={['Buy', 'Sell']} current={side} set={direction} />
          <label>
            Shares
            <input
              type="number"
              min="1"
              max="10000"
              value={qty}
              onChange={(e) => size(+e.target.value)}
              required
            />
          </label>
          <div className="row">
            <small>Order value</small>
            <b>{money(price * qty)}</b>
          </div>
          <button
            className="primary wide"
            disabled={!price || busy || (!live && candles.length !== step + 1)}
          >
            {side} with paper cash
          </button>
          <p>
            Simulated fills at the displayed price. No fees, leverage or shorting. ₹25,000 per stock at
            purchase. No real orders are sent.
          </p>
        </form>
        <div className="results">
          <section className="card">
            <div className="row wrap">
              <h2>{mode} portfolio</h2>
              <button
                className="outline"
                disabled={busy}
                onClick={() => {
                  if (confirm('Clear this paper portfolio and its orders?')) fire('reset')
                }}
              >
                Reset book
              </button>
            </div>
            <div className="metrics">
              <div>
                <small>Cash</small>
                <b>{money(book.cash)}</b>
              </div>
              <div>
                <small>Equity</small>
                <b>{!stale && isFinite(value) ? money(value) : '—'}</b>
              </div>
              <div>
                <small>Net P&L</small>
                <b className={tone(value - 10000000)}>
                  {!stale && isFinite(value) ? money(value - 10000000) : '—'}
                </b>
              </div>
              <div>
                <small>Orders</small>
                <b>{book.orders.length}</b>
              </div>
            </div>
            {positions.length ? (
              positions.map(([s, q]) => (
                <div className="row position" key={s}>
                  <button disabled={!data.members[s]} onClick={() => pick(s)}>
                    {s} · {q} shares
                  </button>
                  <b>{marks[s] ? money(q * marks[s]) : 'No fresh mark'}</b>
                </div>
              ))
            ) : (
              <p>No open positions. Each book starts with ₹1,00,000.</p>
            )}
            {live && <small>Total equity is hidden until all positions have a fresh price.</small>}
            {!live &&
              (candles.length >= 2 ? (
                <>
                  <h2>{sym} · minute replay</h2>
                  <Chart bars={candles} candles />
                </>
              ) : (
                <p>Advance the replay clock to see the next completed candles.</p>
              ))}
          </section>
          <section className="card universe">
            <div className="row toolbar">
              <h2>Order history</h2>
              <button
                className="outline"
                onClick={() =>
                  csv('paper-orders', [
                    ['IST', 'Side', 'Symbol', 'Shares', 'Price (paise)', 'Cash (paise)'],
                    ...book.orders,
                  ])
                }
              >
                <Download />
                CSV
              </button>
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {['Time (IST)', 'Side', 'Stock', 'Quantity', 'Fill', 'Cash'].map((x) => (
                      <th key={x}>{x}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {book.orders.map(([t, a, s, n, p, c], i) => (
                    <tr key={i}>
                      <td>{t.slice(0, 16).replace('T', ' ')}</td>
                      <td className={a === 'Buy' ? 'up' : 'down'}>{a}</td>
                      <td>{s}</td>
                      <td>{n}</td>
                      <td>{money(p)}</td>
                      <td>{money(c)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!book.orders.length && <p className="empty">Your simulated fills will appear here.</p>}
          </section>
        </div>
      </div>
    </>
  )
}
function Sources({ data }: { data: Catalog }) {
  return (
    <div className="sources">
      <section className="card">
        <h2>
          <Database />
          Source records
        </h2>
        <p>
          <a href="https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv">
            NSE Indices · NIFTY 50 constituent CSV ↗
          </a>
          <br />
          One snapshot of the 50 members, mapped by ISIN. This is not historical index membership.
        </p>
        <p>
          <a href="https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/">
            Upstox · Historical Candle API v3 ↗
          </a>
          <br />
          {num(data.daily)} daily stock candles and the NIFTY 50 price index. Dates range from{' '}
          {fmt(data.start)} to {fmt(data.end)}. {num(data.minuteCount * 375)} one-minute bars from{' '}
          {fmt(data.session)}. Regular session only, 09:15–15:29 IST. Daily close and last minute close
          can differ.
        </p>
        {Object.entries(data.checks).map(([d, v]) => (
          <p key={d}>
            <a href={v.url}>NSE · Equity report on {fmt(d)} ↗</a>
            <br />
            {v.matched} of 50 daily closing prices matched exactly to the paise. This check covers this
            date only.
          </p>
        ))}
        <p>
          Prices use the provider’s adjustment conventions. Corporate actions can distort results. There
          is no separate dividend or tax model. Use for private research subject to provider terms.
          Confirm rights before distribution.
        </p>
        <div className="inline wrap">
          <a className="outline" href="/sources.json" download>
            <Download />
            URLs and checksums
          </a>
          <a className="outline" href="/market.csv" download>
            <Download />
            Minute CSV
          </a>
        </div>
      </section>
      <section className="card">
        <h2>
          <Activity />
          Data connections
        </h2>
        <p>
          Upstox · {phaseLabel(data.pulse)}. Authenticated streaming provides last trades. The fallback
          uses completed one-minute candles. Stale prices cannot fill orders.
        </p>
        <p>
          Closing data refreshes automatically after NSE publishes its report. Historical charts and
          backtests use verified sessions. Sign in to keep a watchlist, alert levels, saved setups and
          paper orders on this server. Guest data expires after seven days.
        </p>
        <h2>Minute replay</h2>
        <p>
          Choose the NSE real session in Run simulation to compare the original six execution modes.
          Other built-in examples and saved speed benchmarks are synthetic.
        </p>
        <a className="primary" href="/lab">
          Open execution lab <ExternalLink />
        </a>
      </section>
      <section className="card universe">
        <div className="toolbar">
          <h2>Coverage by stock</h2>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Symbol</th>
                <th>ISIN</th>
                <th>First day</th>
                <th>Daily bars</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(data.counts).map(([s, [n, d]]) => (
                <tr key={s}>
                  <td>{s}</td>
                  <td>{data.members[s].key.split('|')[1]}</td>
                  <td>{d}</td>
                  <td>{num(n)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
const pages = ['Markets', 'Backtest', 'Paper trading', 'Data']
const ownerLink = () => new URLSearchParams(location.hash.slice(1)).get('owner') || ''
function clearOwnerLink() {
  if (ownerLink()) history.replaceState(null, '', location.pathname + location.search)
}
const checkInvite = (invite: string) => api<{ valid: boolean }>('check_invite', { invite })
function App() {
  const [data, setData] = useState<Catalog>(),
    [user, setUser] = useState<User>(),
    [symbol, pick] = useState('RELIANCE'),
    [page, go] = useState(0)
  const [error, report] = useState(''),
    [access, open] = useState(false)
  const [menu, showMenu] = useState(false)
  const [invite, invitation] = useState<string | null>(() => (ownerLink() ? null : ''))
  useEffect(() => {
    let revision = 0
    const resolveLink = async () => {
      const step = ++revision
      const code = ownerLink()
      if (!code) {
        invitation('')
        return
      }
      invitation(null)
      report('')
      try {
        const { valid } = await checkInvite(code)
        if (revision !== step || ownerLink() !== code) return
        if (!valid) clearOwnerLink()
        invitation(valid ? code : '')
      } catch {
        if (revision !== step || ownerLink() !== code) return
        invitation('')
        report('Could not check the owner link. Reload to retry or continue as a guest.')
      }
    }
    resolveLink()
    window.addEventListener('hashchange', resolveLink)
    return () => {
      revision++
      window.removeEventListener('hashchange', resolveLink)
    }
  }, [])
  const input = useRef<HTMLInputElement>(null)
  const generation = useRef(0)
  const theme = useTheme()
  const [mini, setMini] = useState(() => stored('pt-mini'))
  useEffect(() => {
    document.body.classList.toggle('mini', mini)
    store('pt-mini', mini)
  }, [mini])
  const refresh = async () => {
    const n = generation.current
    try {
      const next = await api<User>('me')
      if (n !== generation.current) return
      if (user?.name !== next.name || user?.owner !== next.owner) {
        go(0)
        report('')
      }
      setUser(next)
    } catch {}
  }
  useEffect(() => {
    const focus = () => {
      if (user?.name) refresh()
    }
    const key = (e: KeyboardEvent) => {
      if (
        e.key === '/' &&
        !e.metaKey &&
        !e.ctrlKey &&
        input.current &&
        !(e.target as HTMLElement)?.matches('input,select,textarea')
      ) {
        e.preventDefault()
        input.current.focus()
      }
    }
    window.addEventListener('focus', focus)
    window.addEventListener('keydown', key)
    const tick = setInterval(() => {
      if (!document.hidden) focus()
    }, 60000)
    return () => {
      window.removeEventListener('focus', focus)
      window.removeEventListener('keydown', key)
      clearInterval(tick)
    }
  }, [user])
  useEffect(() => {
    Promise.all([api<Catalog>('catalog'), api<User>('me')])
      .then(([d, u]) => {
        setData(d)
        setUser(u)
      })
      .catch((e) => report(e.message))
  }, [])
  const [pulse, setPulse] = useState<Pulse>()
  const [poll, requestPoll] = useState(0)
  useEffect(() => {
    if (!data) return
    let active = true,
      pending = false
    let timer: number
    let controller: AbortController | undefined
    const read = async () => {
      if (!active || pending || document.hidden) return
      window.clearTimeout(timer)
      pending = true
      controller = new AbortController()
      const timeout = window.setTimeout(() => controller?.abort(), 7000)
      let delay = 15000
      try {
        const next = await api<Pulse>('pulse', {}, controller.signal)
        if (!active) return
        if (next.revision !== data.revision) {
          const updated = await api<Catalog>('catalog', {}, controller.signal)
          if (!active) return
          setData(updated)
          pick((prev) =>
            prev === index || updated.members[prev] ? prev : Object.keys(updated.members)[0],
          )
        }
        setPulse(next)
        delay = next.phase === 'open' ? 2500 : next.phase === 'unknown' ? 5000 : 30000
      } catch {
        if (active) setPulse(undefined)
      } finally {
        window.clearTimeout(timeout)
        pending = false
        if (active) timer = window.setTimeout(read, delay)
      }
    }
    const resume = () => {
      if (!document.hidden) {
        setPulse(undefined)
        read()
      }
    }
    document.addEventListener('visibilitychange', resume)
    read()
    return () => {
      active = false
      controller?.abort()
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', resume)
    }
  }, [data?.revision, poll])
  const leaveAccess = () => {
    open(false)
    invitation('')
    clearOwnerLink()
    report('')
  }
  const act = async (path: string, p: object = {}) => {
    generation.current++
    try {
      report('')
      const result = await api<User>(path, p)
      const next = ['login', 'register', 'guest', 'password'].includes(path)
        ? await api<User>('me')
        : result
      if (result.name && !next.name)
        throw Error(
          'Your browser blocked the session cookie. Open this page in a separate tab and allow cookies, then sign in.',
        )
      generation.current++
      setUser(next)
      if (['login', 'register', 'guest', 'logout'].includes(path)) {
        go(0)
        showMenu(false)
        pick('RELIANCE')
        leaveAccess()
        window.scrollTo(0, 0)
      }
      return true
    } catch (e) {
      // A valid invitation can expire or be redeemed in another tab while the form is open.
      if (invite && (path === 'register' || path === 'login')) {
        const state = await checkInvite(invite).catch(() => null)
        if (state && !state.valid && ownerLink() === invite) {
          leaveAccess()
          if (user?.name) refresh()
          return false
        }
      }
      report((e as Error).message)
      if (user?.name) refresh()
      return false
    }
  }
  if (!data || !user || invite === null)
    return (
      <div className="empty">
        {error || 'Opening market workspace…'}
        {error && <button onClick={() => location.reload()}>Retry</button>}
      </div>
    )
  if (invite || access || !user.name)
    return (
      <Access
        key={invite ? 'setup' : 'regular'}
        user={user}
        series={data}
        act={act}
        invite={invite}
        theme={theme}
        error={error}
        back={leaveAccess}
        clear={() => report('')}
      />
    )
  const navigate = (n: number) => {
    report('')
    go(n)
    showMenu(false)
    window.scrollTo(0, 0)
  }
  const current = pulse?.revision === data.revision ? pulse : undefined
  const props = { data: { ...data, pulse: current }, user, symbol, pick, act, report }
  const signed = user.name && user.name !== 'Guest'
  return (
    <>
      <header className={menu ? 'menu-open' : ''}>
        <div className="shell top">
          <button className="brand" aria-label="ParallelTrade markets" onClick={() => navigate(0)}>
            <Mark />
          </button>
          <button
            className="menu-toggle icon"
            aria-expanded={menu}
            aria-label="Workspace menu"
            onClick={() => showMenu(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </button>
          <span className="nav-heading">Workspace</span>
          <nav>
            {pages.map((x, i) => (
              <button
                key={i}
                title={x}
                aria-label={x}
                aria-current={i === page ? 'page' : undefined}
                onClick={() => navigate(i)}
              >
                {[<BarChart3 />, <FlaskConical />, <Wallet />, <Database />][i]}
                <span>{x}</span>
              </button>
            ))}
          </nav>
          <a href="/lab" className="lab" title="Execution lab">
            <Activity />
            <span>Execution lab</span>
          </a>
          {signed && (
            <>
              <span className="nav-heading">Preferences</span>
              <nav className="preferences">
                {user.owner && (
                  <button
                    title="Admin"
                    aria-label="Admin"
                    aria-current={page === 5 ? 'page' : undefined}
                    onClick={() => navigate(5)}
                  >
                    <ShieldCheck />
                    <span>Admin</span>
                  </button>
                )}
                <button
                  title="Account"
                  aria-label="Account"
                  aria-current={page === 4 ? 'page' : undefined}
                  onClick={() => {
                    refresh()
                    navigate(4)
                  }}
                >
                  <Settings2 />
                  <span>Account</span>
                </button>
              </nav>
            </>
          )}
          <button
            className="collapse"
            aria-label={mini ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-pressed={mini}
            onClick={() => setMini(!mini)}
          >
            <PanelLeft />
          </button>
        </div>
      </header>
      <div className="topbar">
        <label className="stock-search">
          <Search />
          <input
            ref={input}
            type="search"
            list="symbols"
            aria-label="Search stocks"
            placeholder="Search NSE stocks"
            autoComplete="off"
            onChange={(e) => {
              const s = e.target.value.toUpperCase().trim()
              if (Object.hasOwn(data.members, s)) {
                pick(s)
                navigate(0)
                e.target.value = ''
                e.target.blur()
              }
            }}
          />
          <kbd>/</kbd>
        </label>
        <datalist id="symbols">
          {Object.keys(data.members)
            .sort()
            .map((s) => (
              <option key={s} value={s} />
            ))}
        </datalist>
        <span className="status inline">
          <CalendarDays />
          {current?.phase === 'open' ? phaseLabel(current) : 'Close · ' + fmt(data.end)}
        </span>
        <ThemeButton {...theme} />
        <button
          className="outline login"
          onClick={() => {
            report('')
            if (signed) {
              refresh()
              navigate(4)
            } else open(true)
          }}
        >
          {signed ? <span className="avatar">{user.name[0]}</span> : <CircleUserRound />}
          <span>{signed ? user.name : 'Sign in'}</span>
          {signed && <ChevronRight />}
        </button>
      </div>
      <main className="shell">
        <div className="row heading">
          <div>
            <h1>
              {
                [
                  'Market overview',
                  'Strategy backtest',
                  'Paper trading',
                  'Market data',
                  'Account settings',
                  'Admin console',
                ][page]
              }
            </h1>
            <small>
              <CalendarDays />
              {
                [
                  'NSE · Verified close · ' + fmt(data.end),
                  'Daily candles · ' + fmt(data.start) + ' – ' + fmt(data.end),
                  'Simulated orders only · INR',
                  'Sources, validation and coverage',
                  'Manage your sessions, password and appearance',
                  'Manage member access and review activity',
                ][page]
              }
            </small>
          </div>
          {page === 0 && (
            <button className="primary" onClick={() => navigate(1)}>
              <Play fill="currentColor" />
              New backtest
            </button>
          )}
        </div>
        {error && (
          <div role="alert" className="row notice">
            {error}
            <button onClick={() => report('')}>
              <X />
            </button>
          </div>
        )}
        {[0, 2, 3].includes(page) && <FeedInfo data={props.data} />}
        <div className="page-body" key={page}>
          {page === 5 && user.owner ? (
            <Admin refreshIdentity={refresh} />
          ) : page === 4 && signed ? (
            <Account user={user} act={act} signout={() => act('logout')} theme={theme} report={report} />
          ) : page === 0 ? (
            <Markets {...props} trade={() => navigate(2)} />
          ) : page === 1 ? (
            <Test {...props} />
          ) : page === 2 ? (
            <Paper {...props} updateFeed={() => requestPoll((v) => v + 1)} />
          ) : (
            <Sources data={props.data} />
          )}
        </div>
        <footer className="row wrap">
          <span>ParallelTrade · Research & paper trading</span>
          {document.querySelector('meta[name=project-download]') && (
            <a href="/download">Download project</a>
          )}
          <button onClick={() => navigate(3)}>NSE Indices · Upstox · Data sources</button>
        </footer>
      </main>
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
