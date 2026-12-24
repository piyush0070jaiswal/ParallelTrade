import { Scaling } from './scaling'
import { Timeline, Transfers } from './timeline'
import { useState } from 'react'
import { Activity, Clock3, GitFork, Layers, ArrowLeft, CheckCircle2 } from 'lucide-react'
import { hm, label, num, summary, type Row, type Run } from './data'
import { Signal, Stat, Switch } from './trading'

function median(rows: Row[], key: string) {
  if (rows.some((r) => !r[key])) return ''
  if (!rows.length) return ''
  const ns = rows.map((r) => +r[key]).sort((a, b) => a - b)
  return String((ns[Math.floor((ns.length - 1) / 2)] + ns[Math.floor(ns.length / 2)]) / 2)
}
function localComparison(run: Run, runs: Run[]) {
  const groups = new Map<string, Row[]>()
  const seen = new Set<string>()
  for (const r of runs) {
    if (!r.rank || r.key !== run.key) continue
    if (seen.has(r.manifest.run_id)) continue
    seen.add(r.manifest.run_id)
    const m = r.m
    const key =
      m.mode === 'serial'
        ? 'Serial'
        : m.mode === 'precompute' ? 'Precompute · ' + m.workers + 'w'
        : label(m.mode) +
          ' · ' +
          m.workers +
          'w · Q' +
          m.queue_capacity +
          (m.mode === 'adaptive' ? (m.stealing === '1' ? ' · on' : ' · off') : '')
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(m)
  }
  const base = Number(median(groups.get('Serial') || [], 'elapsed_ns'))
  return Array.from(groups, ([name, ms]) => {
    const row: Row = { ...ms[0], name, repeats: String(ms.length) }
    for (const key of [
      'elapsed_ns',
      'p50_us',
      'p95_us',
      'p99_us',
      'cpu_pct',
      'cpu_seconds',
      'peak_rss_bytes',
      'memory_pct',
      'bars_per_second',
    ])
      row[key] = median(ms, key)
    row.elapsed_ms = String(+row.elapsed_ns / 1e6)
    row.speedup = String(base / +row.elapsed_ns)
    row.efficiency_pct = String((100 * +row.speedup) / +row.workers)
    return row
  })
}
const decimal = (v: string, d = 2) => (v ? Number(v).toFixed(d) : '—')
const format = (n: number) => (n < 0.01 ? n.toPrecision(2) : n.toFixed(2))
const pct = (n: string) => (n ? decimal(n, +n < 0.1 ? 3 : 1) + '%' : '—')
export function Performance({ run, runs }: { run: Run; runs: Run[] }) {
  const [size, setSize] = useState('Burst'),
    [metric, setMetric] = useState('Time')
  const m = run.m
  const demo = run.source === 'Demo'
  const rows = demo
    ? summary.filter((r) => r.workload === size.toLowerCase())
    : localComparison(run, runs)
  const field = metric === 'Time' ? 'elapsed_ms' : metric === 'Throughput' ? 'bars_per_second' : 'p99_us'
  const max = Math.max(...rows.map((r) => +r[field]))
  const metricName = metric === 'Time' ? 'execution time' : metric === 'P99' ? 'P99 latency' : 'throughput'
  return (
    <>
      <div className="stats">
        <Stat
          title="Selected run"
          value={format(+m.elapsed_ns / 1e6) + ' ms'}
          detail={label(m.mode) + ' · ' + m.workers + ' worker' + (m.workers === '1' ? '' : 's')}
          icon={<Clock3 />}
        />
        <Stat
          title="Throughput"
          value={num(Math.round(+m.bars_per_second))}
          detail="Bars per second"
          icon={<Activity />}
          tone="green"
        />
        <Stat
          title="P99 latency"
          value={decimal(m.p99_us, 3) + ' µs'}
          detail={num(m.samples) + ' samples'}
          icon={<GitFork />}
          tone="purple"
        />
        <Stat
          title="CPU utilization"
          value={pct(m.cpu_pct)}
          detail={
            m.peak_rss_bytes
              ? decimal(String(+m.peak_rss_bytes / 1048576)) + ' MiB peak memory'
              : 'Peak memory unavailable'
          }
          icon={<Layers />}
          tone="amber"
        />
      </div>
      {demo && <Scaling />}
      <section className="box analysis">
        <div className="between wrap">
          <h2>
            {demo
              ? 'Saved benchmark'
              : run.source === 'Simulation'
                ? 'Simulation comparison'
                : 'Matched imports'}
          </h2>
          {demo && <Switch items={['Paced', 'Burst', 'Stress']} value={size} set={setSize} />}
        </div>
        {demo ? (
          <p>
            Synthetic data ·{' '}
            {size === 'Paced'
              ? '50 symbols, one group per millisecond'
              : size === 'Burst'
                ? '500 symbols, unpaced'
                : '50 symbols, 10,000 CPU iterations per bar'}{' '}
            · 375 minutes · 5 repeats · 4 parallel workers
          </p>
        ) : run.source === 'Simulation' ? (
          <p>
            Each mode ran once on the uploaded session. Timing excludes tracing, validation and export.
            Repeat with larger inputs before drawing performance conclusions.
          </p>
        ) : (
          <p>
            Grouped by input, strategy, worker count and queue settings. Import a serial run and
            candidates from the same machine and build.
          </p>
        )}
        {rows.some((r) => r.mode === 'precompute') && (
          <p>Precompute times each decision from replay start until its outcome is final. Workers can
            finish independent holds early. Other modes time from each minute’s evaluation. Compare total time.</p>
        )}
        {rows.length > 0 && (
          <div className="flex positive">
            <CheckCircle2 size={16} />
            Serial reference verified · {num(rows[0].samples_per_run || rows[0].samples)} decisions per
            run
          </div>
        )}
        {rows.length < 2 && (
          <p>No eligible comparison yet. Use untraced runs with automatic cost estimates.</p>
        )}
        {rows.length > 1 && (
          <>
            <div className="between wrap subhead">
              <h2>{run.source === 'Simulation' ? label(metricName) : 'Median ' + metricName}</h2>
              <Switch items={['Time', 'Throughput', 'P99']} value={metric} set={setMetric} />
            </div>
            {rows.map((r, i) => (
              <div className="bar" key={i}>
                <b>{r.name || label(r.mode)}</b>
                <div>
                  <i
                    style={{
                      width: (100 * +r[field]) / max + '%',
                      background:
                        r.mode === 'serial' ? '#9fadc4' : r.mode === 'precompute' ? '#365df3' : r.mode === 'adaptive' ? '#0ca989' : '#90b1fc',
                    }}
                  />
                </div>
                <span>
                  {metric === 'Throughput'
                    ? num(Math.round(+r[field])) + ' bars/s'
                    : format(+r[field]) + (metric === 'Time' ? ' ms' : ' µs')}
                </span>
              </div>
            ))}
          </>
        )}
      </section>
      {rows.length > 1 && (
        <section className="box measures">
          <h2>Performance metrics</h2>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    'Mode',
                    'Runs',
                    'Speedup',
                    'Efficiency',
                    'P50 (µs)',
                    'P95 (µs)',
                    'P99 (µs)',
                    'Bars/s',
                    'CPU',
                    'Peak MiB',
                    'Memory',
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={i}>
                    <td>
                      <b>{r.name || label(r.mode)}</b>
                    </td>
                    <td>{r.repeats}</td>
                    <td>{format(+r.speedup)}×</td>
                    <td>{pct(r.efficiency_pct)}</td>
                    <td>{decimal(r.p50_us, 3)}</td>
                    <td>{decimal(r.p95_us, 3)}</td>
                    <td>{decimal(r.p99_us, 3)}</td>
                    <td>{num(Math.round(+r.bars_per_second))}</td>
                    <td>{pct(r.cpu_pct)}</td>
                    <td>{r.peak_rss_bytes ? (+r.peak_rss_bytes / 1048576).toFixed(2) : '—'}</td>
                    <td>{pct(r.memory_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            Speedup divides median serial time by median mode time. Values below 1× indicate a slowdown.
            Efficiency divides speedup by worker count.
          </p>
        </section>
      )}
    </>
  )
}
export function Tasks({
  run,
  index,
  back,
  pick,
}: {
  run: Run
  index: number
  back: () => void
  pick: (i: number) => void
}) {
  const d = run.decisions[index],
    group = Math.floor(index / +run.c.symbols),
    m = run.m,
    p = run.policy[group]
  const tasks = run.trace
    .filter((t) => {
      const offset = index + 1 - Number(t.first_decision_id)
      return (
        +t.group === group && offset >= 0 && offset % +t.stride === 0 && offset / +t.stride < +t.count
      )
    })
    .sort((a, b) => +a.start_ns - +b.start_ns)
  const worker = (id: string) =>
    m.mode === 'adaptive' && id === m.workers ? 'Coordinator' : 'Worker ' + id
  const cpuTotal = run.workers.reduce((total, w) => total + Number(w.task_cpu_ns || 0), 0)
  const start = Math.min(...tasks.map((t) => +t.start_ns))
  const us = (v: number) => (v / 1000).toFixed(3)
  return (
    <>
      <div className="stats">
        <Stat title="Workers" value={m.workers} detail={label(m.mode) + ' mode'} icon={<Layers />} />
        <Stat
          title="Queue peak"
          value={m.peak_queue}
          detail={'Capacity ' + m.queue_capacity}
          tone="purple"
          icon={<Activity />}
        />
        <Stat
          title="Tasks traced"
          value={num(run.trace.length)}
          detail={num(m.samples) + ' decisions'}
          tone="green"
          icon={<Clock3 />}
        />
        <Stat
          title="Successful steals"
          value={m.steals || '0'}
          detail={num(m.steal_attempts || 0) + ' queue probes'}
          tone="amber"
          icon={<GitFork />}
        />
      </div>
      {m.controlled === '1' && (
        <div className="banner neutral">
          Controlled cost estimates · Stealing {m.stealing === '1' ? 'enabled' : 'disabled'} · Excluded
          from speedup
        </div>
      )}
      <section className="box measures">
        <div className="between wrap taskhead">
          <h2 className="flex">
            {d.symbol} · {hm(d.decision_ist)} IST <Signal action={d.signal} />
          </h2>
          <button className="link" onClick={back}>
            <ArrowLeft size={15} /> Choose decision
          </button>
        </div>
        {p && (
          <p>
            <b>
              {label(p.choice)} · {label(p.reason)}
            </b>
            <br />
            Group {group} · {p.estimate_ns} ns estimated per symbol · {p.dispatch_ns} ns dispatch ·{' '}
            {p.observed_ns} ns observed per symbol · {p.jobs} jobs · {p.steals} steals
          </p>
        )}
        {!!tasks.length && <Timeline key={index} tasks={tasks} run={run} worker={worker} />}
        {tasks.length ? (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    'Task',
                    'Operation',
                    'Requires',
                    'Executed by',
                    'Start +µs',
                    'Time (µs)',
                    'Wait (µs)',
                    'Depth',
                    'Transfer',
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {tasks.map((t) => (
                  <tr key={t.task_id}>
                    <td>#{t.task_id}</td>
                    <td>
                      {label(t.node)} {+t.count > 1 ? '× ' + t.count : ''}
                    </td>
                    <td>{t.prerequisites || '—'}</td>
                    <td>{worker(t.worker)}</td>
                    <td>{us(+t.start_ns - start)}</td>
                    <td>{us(+t.end_ns - +t.start_ns)}</td>
                    <td>{t.wait_ns ? us(+t.wait_ns) : '—'}</td>
                    <td>{t.depth}</td>
                    <td>{t.stolen === '1' ? t.owner + ' → ' + t.worker : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>
            No trace for this decision. Run the engine with <code>--trace</code> to capture individual
            tasks.
          </p>
        )}
      </section>
      {!!run.workers.length && (
        <section className="box measures">
          <h2>Work distribution</h2>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Thread</th>
                  <th>Tasks</th>
                  <th>Local tasks</th>
                  <th>Task time (µs)</th>
                  <th>Task CPU (µs)</th>
                  <th>CPU share</th>
                </tr>
              </thead>
              <tbody>
                {run.workers.map((w) => (
                  <tr key={w.worker}>
                    <td>{worker(w.worker)}</td>
                    <td>{num(w.tasks)}</td>
                    <td>{num(w.local_tasks)}</td>
                    <td>{us(+w.task_wall_ns)}</td>
                    <td>{w.task_cpu_ns ? us(+w.task_cpu_ns) : '—'}</td>
                    <td>
                      {cpuTotal && w.task_cpu_ns
                        ? ((100 * +w.task_cpu_ns) / cpuTotal).toFixed(1) + '%'
                        : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <Transfers run={run} pick={pick} />
    </>
  )
}
