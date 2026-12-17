import { PortfolioHistory } from './timeline'
import { useEffect, useMemo, useState } from 'react'
import {
  ArrowDownRight,
  ArrowUpRight,
  ArrowLeftRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Crosshair,
  Search,
  TrendingUp,
  Wallet,
  X,
  ArrowRight,
  ScanSearch,
} from 'lucide-react'
import { hm, label, money, num, type Row, type Run } from './data'

export const sign = (n: number | string | bigint) =>
  Number(n) < 0 ? 'negative' : Number(n) > 0 ? 'positive' : ''
const actions = ['BUY', 'SELL', 'HOLD']
export function Signal({ action }: { action: string }) {
  return <span className={'signal ' + action}>{action}</span>
}
export function Switch({
  items,
  value,
  set,
}: {
  items: string[]
  value: string
  set: (s: string) => void
}) {
  return (
    <div className="switch">
      {items.map((s) => (
        <button key={s} aria-pressed={value === s} onClick={() => set(s)}>
          {s}
        </button>
      ))}
    </div>
  )
}
export function Stat({
  title,
  icon,
  value,
  detail,
  tone = '',
  color = '',
}: {
  title: string
  icon: React.ReactNode
  value: string
  detail: React.ReactNode
  tone?: string
  color?: string
}) {
  return (
    <div className={'box stat ' + tone}>
      <div className="flex">
        <span className="square">{icon}</span>
        {title}
      </div>
      <strong className={color}>{value}</strong>
      <small>{detail}</small>
    </div>
  )
}
function Equity({ run }: { run: Run }) {
  const [choice, set] = useState('Value'),
    [at, hover] = useState<number | null>(null)
  const data = run.portfolio,
    base = BigInt(run.c.initial_cash_p)
  const values = data.map((d) => Number(BigInt(d.value_p) - base) / 100)
  const top = Math.max(...values),
    low = Math.min(...values)
  const rough = (top - low) / 4 || 1,
    power = 10 ** Math.floor(Math.log10(rough))
  const step = ([1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((n) => n * power >= rough) || 10) * power
  const min = Math.floor(low / step) * step,
    max = Math.max(min + step, Math.ceil(top / step) * step)
  const ticks = Array.from({ length: Math.round((max - min) / step) + 1 }, (_, i) => min + step * i)
  const x = (i: number) => i / Math.max(1, data.length - 1),
    y = (v: number) => 0.03 + (0.94 * (max - v)) / (max - min)
  const line = values
    .map((v, i) => (i ? 'L' : 'M') + (x(i) * 900).toFixed(2) + ' ' + (y(v) * 200).toFixed(2))
    .join('')
  const amount = (i: number) =>
    choice === 'Value' ? BigInt(data[i].value_p) : BigInt(data[i].value_p) - base
  const end = values.length - 1
  const axis = Array.from({ length: Math.min(6, data.length) }, (_, i) =>
    Math.round((end * i) / Math.min(5, end || 1)),
  )
  return (
    <section className="box equity">
      <div className="between">
        <h2>{choice === 'Value' ? 'Portfolio value' : 'Portfolio P&L'}</h2>
        <Switch items={['Value', 'P&L']} value={choice} set={set} />
      </div>
      <div
        className="graph"
        role="slider"
        aria-label="Portfolio by minute"
        aria-valuemin={0}
        aria-valuemax={end}
        aria-valuenow={at ?? end}
        aria-valuetext={hm(data[at ?? end].close_ist) + ' ' + money(amount(at ?? end))}
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'Escape') hover(null)
          if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
            e.preventDefault()
            hover(Math.max(0, Math.min(end, (at ?? end) + (e.key === 'ArrowLeft' ? -1 : 1))))
          }
        }}
        onBlur={() => hover(null)}
        onPointerLeave={() => hover(null)}
        onPointerMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect()
          hover(Math.min(end, Math.max(0, Math.round(((e.clientX - rect.left) / rect.width) * end))))
        }}
      >
        {ticks.map((t) => (
          <div className="gridline" key={t} style={{ top: y(t) * 100 + '%' }}>
            <span>
              {money((choice === 'Value' ? base : 0n) + BigInt(Math.round(t * 100))).replace(
                /\.00$/,
                '',
              )}
            </span>
          </div>
        ))}
        <svg viewBox="0 0 900 200" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="shade" x1="0" y1="0" x2="0" y2="1">
              <stop stopColor="#0ab685" stopOpacity=".26" />
              <stop offset="1" stopColor="#0ab685" stopOpacity=".015" />
            </linearGradient>
          </defs>
          <path d={line + ' L900 200 L0 200Z'} fill="url(#shade)" />
          <path
            d={line}
            fill="none"
            stroke="#009970"
            strokeWidth="2.15"
            strokeLinejoin="round"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        {axis.map((i, j) => (
          <span className={'tick t' + j} key={i} style={{ left: x(i) * 100 + '%' }}>
            {hm(data[i].close_ist)}
          </span>
        ))}
        <i
          className="point"
          style={{ top: y(values[at ?? end]) * 100 + '%', left: x(at ?? end) * 100 + '%' }}
        />
        {at !== null && (
          <div className="cursor" style={{ left: x(at) * 100 + '%' }}>
            <b style={{ [x(at) > 0.5 ? 'right' : 'left']: 8 }}>
              {hm(data[at].close_ist)} IST
              <br />
              {money(amount(at))}
            </b>
          </div>
        )}
      </div>
    </section>
  )
}
function Breakdown({ run, filter, choose }: { run: Run; filter: string; choose: (s: string) => void }) {
  const total = run.decisions.length,
    counts = actions.map((a) => run.decisions.filter((d) => d.signal === a).length)
  let offset = 0
  return (
    <section className="box breakdown">
      <h2>Signal breakdown</h2>
      <div className="donut">
        <svg viewBox="0 0 130 130">
          {counts.map((n, i) => {
            const pct = (n / total) * 100,
              start = offset
            offset += pct
            return (
              n > 0 && (
                <circle
                  key={i}
                  cx="65"
                  cy="65"
                  r="54"
                  pathLength="100"
                  fill="none"
                  strokeWidth="18"
                  className={actions[i]}
                  strokeDasharray={Math.max(pct * 0.6, pct - (pct === 100 ? 0 : 0.52)) + ' 100'}
                  strokeDashoffset={-start}
                  transform="rotate(-90 65 65)"
                />
              )
            )
          })}
        </svg>
        <div>
          <strong>{num(total)}</strong>
          <small>Signals</small>
        </div>
      </div>
      <div className="legend">
        {actions.map((a, i) => (
          <button
            key={a}
            aria-pressed={filter === a}
            onClick={() => choose(a === filter ? 'All signals' : a)}
          >
            <span>
              <i className={a} />
              {label(a.toLowerCase())}
            </span>
            <b>{num(counts[i])}</b>
            <small>{((counts[i] * 100) / total).toFixed(1)}%</small>
          </button>
        ))}
      </div>
    </section>
  )
}
export function Inspector({ run, d, tasks }: { run: Run; d: Row; tasks: () => void }) {
  const prior = [d.prior_1_p, d.prior_2_p, d.prior_3_p].filter(Boolean)
  const events = run.ledger.filter((e) => e.trade_id === d.trade_id)
  const check = (value: string, text: string) => (
    <div className="flex rule">
      {!value ? '—' : value === '1' ? <Check className="positive" /> : <X className="negative" />}
      {text}
    </div>
  )
  return (
    <section className="box inspector">
      <div className="between">
        <h2>Decision inspector</h2>
        <ScanSearch size={18} />
      </div>
      <div className="between symbol">
        <strong>{d.symbol}</strong>
        <Signal action={d.signal} />
      </div>
      <small>
        {hm(d.decision_ist)} IST · {label(d.reason)}
      </small>
      <h3>Prior closes</h3>
      <div className="priors">
        {prior.map((p, i) => (
          <span key={i}>{money(p)}</span>
        ))}
        {!prior.length && 'No prior bars'}
      </div>
      <h3>Entry checks</h3>
      {check(
        d.breakout,
        prior.length < 3
          ? 'Waiting for three closes'
          : money(d.close_p) +
              (d.breakout === '1' ? ' > ' : ' ≤ ') +
              'prior high ' +
              money(prior.reduce((a, b) => (BigInt(a) > BigInt(b) ? a : b))),
      )}
      {check(
        d.bullish,
        money(d.close_p) + (d.bullish === '1' ? ' > ' : ' ≤ ') + 'open ' + money(d.open_p),
      )}
      {check(
        d.volume_ok,
        'Volume ' + num(d.volume) + (d.volume_ok === '1' ? ' ≥ ' : ' < ') + run.c.min_volume,
      )}
      {d.signal === 'SELL' && <p>The holding period ended. The next open settles the exit.</p>}
      <h3>{events.length ? 'Order #' + d.trade_id : 'Order history'}</h3>
      {!events.length && <small>No order was submitted.</small>}
      {events.map((e) => (
        <div key={e.sequence} className="event">
          <div className="between">
            <b>{label(e.event.toLowerCase())}</b>
            {e.quantity} × {money(e.price_p)}
          </div>
          <small>
            {hm(e.time_ist)} · {label(e.reason)} · {money(e.cash_p)} cash
          </small>
          <small>
            {money(e.reserved_p)} reserved · {money(e.available_p)} available
          </small>
        </div>
      ))}
      <button className="link" onClick={tasks}>
        View task execution <ArrowRight size={15} />
      </button>
    </section>
  )
}
export function Trading({
  run,
  selected,
  pick,
  tasks,
}: {
  run: Run
  selected: number
  pick: (i: number) => void
  tasks: () => void
}) {
  const tabs = ['Decisions', 'Trades', 'Rejected']
  const [tab, setTab] = useState(tabs[0]),
    [query, search] = useState(''),
    [filter, setFilter] = useState('All signals')
  const [page, setPage] = useState(Math.floor(selected / 12))
  const base = BigInt(run.c.initial_cash_p),
    final = BigInt(run.portfolio.at(-1)!.value_p),
    change = final - base
  const wins = run.trades.filter((t) => +t.pnl_p > 0).length,
    trades = run.trades.length
  const orders = useMemo(
    () => new Map(run.decisions.map((d, i) => [d.signal === 'BUY' ? d.trade_id : '', i])),
    [run],
  )
  const rejects = useMemo(() => run.ledger.filter((e) => e.event === 'REJECT'), [run])
  const rows = useMemo(
    () =>
      (tab === tabs[0] ? run.decisions : tab === tabs[1] ? run.trades : rejects)
        .map((r, i) => ({ r, index: tab === tabs[0] ? i : (orders.get(r.trade_id) ?? 0) }))
        .filter(
          ({ r }) =>
            r.symbol.toUpperCase().includes(query.toUpperCase().trim()) &&
            (tab !== 'Decisions' || filter === 'All signals' || filter === r.signal),
        ),
    [run, tab, query, filter],
  )
  const changeFilter = (s: string) => {
    setTab('Decisions')
    setFilter(s)
    setPage(0)
  }
  const shown = rows.slice(page * 12, page * 12 + 12)
  useEffect(() => {
    if (shown.length && !shown.some((row) => row.index === selected)) pick(shown[0].index)
  }, [rows, page, selected])
  const inspect = (index: number) => {
    pick(index)
    if (matchMedia('(max-width:935px)').matches)
      document.querySelector('.inspector')?.scrollIntoView({ block: 'start' })
  }
  const headers =
    tab === tabs[0]
      ? ['Time (IST)', 'Symbol', 'Signal', 'Close', 'Volume', 'Reason']
      : tab === tabs[1]
        ? ['Symbol', 'Entry', 'Price', 'Exit', 'Price', 'P&L']
        : ['Time (IST)', 'Symbol', 'Order', 'Price', 'Reason']
  const ratio = base ? (Number(change) * 100) / Number(base) : 0
  return (
    <>
      <div className="stats">
        <Stat
          title="Final portfolio"
          icon={<Wallet />}
          value={money(final)}
          detail={'Started at ' + money(base)}
        />
        <Stat
          title="Net P&L"
          icon={<TrendingUp />}
          value={money(change, true)}
          tone="green"
          color={sign(change)}
          detail={
            <>
              <b className={sign(change)}>
                {change >= 0n ? <ArrowUpRight /> : <ArrowDownRight />}
                {base ? Math.abs(ratio).toFixed(2) + '%' : '—'}
              </b>{' '}
              return
            </>
          }
        />
        <Stat
          title="Closed trades"
          icon={<ArrowLeftRight />}
          value={num(trades)}
          tone="purple"
          detail={num(rejects.length) + ' rejected orders'}
        />
        <Stat
          title="Win rate"
          icon={<Crosshair />}
          value={trades ? ((100 * wins) / trades).toFixed(1) + '%' : '—'}
          tone="amber"
          detail={num(wins) + ' wins out of ' + num(trades)}
        />
      </div>
      <div className="split">
        <Equity run={run} />
        <Breakdown run={run} filter={tab === 'Decisions' ? filter : ''} choose={changeFilter} />
      </div>
      <PortfolioHistory
        run={run}
        index={selected}
        jump={(i) => {
          setTab('Decisions')
          setFilter('All signals')
          search('')
          setPage(Math.floor(i / 12))
          pick(i)
        }}
      />
      <div className="split bottom">
        <section className="box records">
          <div className="toolbar between">
            <div className="tabs">
              {tabs.map((t) => (
                <button
                  key={t}
                  aria-pressed={t === tab}
                  onClick={() => {
                    setTab(t)
                    setPage(0)
                  }}
                >
                  {t}
                </button>
              ))}
            </div>
            <div className="flex tools">
              <label className="search">
                <Search size={15} />
                <input
                  type="search"
                  placeholder="Find symbol"
                  aria-label="Find symbol"
                  value={query}
                  onChange={(e) => {
                    search(e.target.value)
                    setPage(0)
                  }}
                />
              </label>
              {tab === 'Decisions' && (
                <select
                  aria-label="Filter signals"
                  value={filter}
                  onChange={(e) => changeFilter(e.target.value)}
                >
                  {['All signals', ...actions].map((a) => (
                    <option key={a}>{a}</option>
                  ))}
                </select>
              )}
            </div>
          </div>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {headers.map((h, i) => (
                    <th key={i}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {shown.map(({ r, index }, i) => (
                  <tr
                    key={i}
                    tabIndex={0}
                    aria-selected={index === selected}
                    onClick={() => inspect(index)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        inspect(index)
                      }
                    }}
                  >
                    {tab === 'Decisions' ? (
                      <>
                        <td>{hm(r.decision_ist)}</td>
                        <td>
                          <b>{r.symbol}</b>
                        </td>
                        <td>
                          <Signal action={r.signal} />
                        </td>
                        <td>{money(r.close_p)}</td>
                        <td>{num(r.volume)}</td>
                        <td>{label(r.reason)}</td>
                      </>
                    ) : tab === 'Trades' ? (
                      <>
                        <td>
                          <b>{r.symbol}</b>
                        </td>
                        <td>{hm(r.entry_ist)}</td>
                        <td>{money(r.entry_p)}</td>
                        <td>{hm(r.exit_ist)}</td>
                        <td>{money(r.exit_p)}</td>
                        <td className={sign(r.pnl_p)}>{money(r.pnl_p, true)}</td>
                      </>
                    ) : (
                      <>
                        <td>{hm(r.time_ist)}</td>
                        <td>
                          <b>{r.symbol}</b>
                        </td>
                        <td>#{r.trade_id}</td>
                        <td>{money(r.price_p)}</td>
                        <td>{label(r.reason)}</td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!rows.length && (
            <p className="empty">
              {query
                ? 'No matching symbols.'
                : 'No ' + tab.toLowerCase() + (tab === 'Rejected' ? ' orders' : '') + ' in this run.'}
            </p>
          )}
          <div className="between pager">
            <small>
              {rows.length ? page * 12 + 1 : 0}–{Math.min(rows.length, page * 12 + 12)} of{' '}
              {num(rows.length)}
            </small>
            <div className="flex">
              <button aria-label="Previous page" disabled={!page} onClick={() => setPage(page - 1)}>
                <ChevronLeft />
              </button>
              <button
                aria-label="Next page"
                disabled={(page + 1) * 12 >= rows.length}
                onClick={() => setPage(page + 1)}
              >
                <ChevronRight />
              </button>
            </div>
          </div>
        </section>
        {shown.length ? (
          <Inspector run={run} d={run.decisions[selected]} tasks={tasks} />
        ) : (
          <section className="box empty">No decision selected</section>
        )}
      </div>
    </>
  )
}
