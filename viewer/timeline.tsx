import { History, ChevronDown } from 'lucide-react'
import { useState } from 'react'
import { hm, label, money, num, type Row, type Run } from './data'

export function PortfolioHistory({
  run,
  index,
  jump,
}: {
  run: Run
  index: number
  jump: (index: number) => void
}) {
  const minute = Math.floor(index / +run.c.symbols)
  const p = run.portfolio[minute]
  const navigate = (group: number) => jump(group * +run.c.symbols + (index % +run.c.symbols))
  return (
    <details className="history box">
      <summary>
        <History size={16} /> Portfolio history{' '}
        <span>
          {hm(p.close_ist)} IST · {money(p.value_p)}<ChevronDown size={16} />
        </span>
      </summary>
      <div className="between wrap">
        <label>
          Minute{' '}
          <select
            aria-label="Portfolio minute"
            value={minute}
            onChange={(e) => navigate(+e.target.value)}
          >
            {run.portfolio.map((v, i) => (
              <option key={i} value={i}>
                {hm(v.close_ist)} IST
              </option>
            ))}
          </select>
        </label>
        <small>
          At close · {p.positions} positions · {p.pending} pending
        </small>
      </div>
      <input
        aria-label="Inspect minute"
        type="range"
        min="0"
        max={run.portfolio.length - 1}
        value={minute}
        onChange={(e) => navigate(+e.target.value)}
      />
      <div className="historyGrid">
        {[
          ['Cash', p.cash_p],
          ['Reserved', p.reserved_p],
          ['Available', p.available_p],
          ['Realized P&L', p.realized_p],
          ['Unrealized P&L', p.unrealized_p],
          ['Portfolio value', p.value_p],
        ].map(([k, v]) => (
          <div key={k}>
            <small>{k}</small>
            <b>{v ? money(v) : '—'}</b>
          </div>
        ))}
      </div>
    </details>
  )
}

const micros = (v: number) => (v / 1000).toFixed(3)
export function Timeline({
  run,
  tasks,
  worker,
}: {
  run: Run
  tasks: Row[]
  worker: (id: string) => string
}) {
  const [id, select] = useState(tasks.at(-1)!.task_id)
  const focus = tasks.find((t) => t.task_id === id) ?? tasks[0]
  const parents = focus.prerequisites.split('|').filter(Boolean)
  const info = run.graph.find((g) => g.node_id === focus.node_id)
  const origin = Math.min(...tasks.map((t) => +(t.enqueue_ns || t.start_ns)))
  const span = Math.max(1, ...tasks.map((t) => +t.end_ns - origin))
  const pos = (n: number) => (100 * n) / span + '%'
  const lanes = Array.from(new Set(tasks.map((t) => t.worker))).sort((a, b) => +a - +b)
  const taskName = (t: Row) => '#' + t.task_id + ' ' + label(t.node)
  return (
    <div className="timeline">
      <div className="between wrap">
        <b>Worker timeline</b>
        <div className="flex keys">
          <i />
          Queued
          <i />
          Running
          <i />
          Selected
        </div>
      </div>
      <div className="axis">
        <span>0 µs</span>
        <span>{micros(span / 2)} µs</span>
        <span>{micros(span)} µs</span>
      </div>
      {lanes.map((l) => (
        <div key={l} className="lane">
          <span>{worker(l)}</span>
          <div>
            {tasks
              .filter((t) => t.worker === l)
              .map((t) => (
                <div key={t.task_id}>
                  {t.enqueue_ns && (
                    <i style={{ left: pos(+t.enqueue_ns - origin), width: pos(+t.wait_ns) }} />
                  )}
                  <button
                    title={taskName(t) + ' · ' + micros(+t.end_ns - +t.start_ns) + ' µs'}
                    aria-label={'Inspect ' + taskName(t)}
                    aria-pressed={t === focus}
                    style={{ left: pos(+t.start_ns - origin), width: pos(+t.end_ns - +t.start_ns) }}
                    onClick={() => select(t.task_id)}
                  />
                </div>
              ))}
          </div>
        </div>
      ))}
      <div className="nodeList">
        {tasks.map((t) => (
          <button key={t.task_id} aria-pressed={t === focus} onClick={() => select(t.task_id)}>
            {taskName(t)}
          </button>
        ))}
      </div>
      <div className="taskDetail" aria-live="polite">
        <b>
          {taskName(focus)} · {worker(focus.worker)}
        </b>
        {info && (
          <span>
            {info.inputs.split('|').join(' + ')} → {info.output}{' '}
            {focus.output_value && '= ' + focus.output_value}
          </span>
        )}
        <span>
          {focus.dispatch === 'local'
            ? 'Local execution'
            : 'Queue depth ' + focus.depth + ' · Wait ' + micros(+focus.wait_ns) + ' µs'}{' '}
          · Duration {micros(+focus.end_ns - +focus.start_ns)} µs · CPU{' '}
          {focus.cpu_ns ? micros(+focus.cpu_ns) + ' µs' : 'unavailable'}
        </span>
        {focus.stolen === '1' && (
          <span>
            Stolen from {worker(focus.owner)} at {micros(+focus.stolen_ns)} µs after replay start
          </span>
        )}
        {parents.length > 0 && (
          <div className="nodeList">
            Requires{' '}
            {parents.map((pid) => (
              <button key={pid} onClick={() => select(pid)}>
                #{pid}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export function Transfers({ run, pick }: { run: Run; pick: (i: number) => void }) {
  const transfers = run.trace.filter((t) => t.stolen === '1').sort((a, b) => +a.stolen_ns - +b.stolen_ns)
  const [page, change] = useState(0)
  if (!transfers.length) return null
  return (
    <section className="box analysis">
      <div className="between wrap">
        <h2>Work stealing · {num(transfers.length)} transfers</h2>
        <div className="flex">
          <button disabled={!page} onClick={() => change(page - 1)}>
            Previous
          </button>
          <small>
            {page + 1} / {Math.ceil(transfers.length / 8)}
          </small>
          <button disabled={(page + 1) * 8 >= transfers.length} onClick={() => change(page + 1)}>
            Next
          </button>
        </div>
      </div>
      <p>Select a transfer to inspect its first decision and worker timeline.</p>
      <div className="transfers">
        {transfers.slice(page * 8, page * 8 + 8).map((t) => (
          <button
            key={t.task_id}
            onClick={() => {
              pick(+t.first_decision_id - 1)
              window.scrollTo(0, 0)
            }}
          >
            <b>
              #{t.task_id} · {t.first_symbol}
            </b>
            <span>
              Worker {t.owner} → {t.worker}
            </span>
            <small>+{micros(+t.stolen_ns)} µs</small>
          </button>
        ))}
      </div>
    </section>
  )
}
