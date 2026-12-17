import { useRef, useState, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Activity,
  CalendarDays,
  ChartNoAxesColumn,
  CheckCircle2,
  Clock3,
  FolderOpen,
  Layers,
  Play,
  Download,
  TriangleAlert,
  Upload,
  X,
} from 'lucide-react'
import { examples, hm, label, readFolder, verify, type Run } from './data'
import { Trading } from './trading'
import { Performance, Tasks } from './analysis'
import { Simulation, engine, type Batch } from './simulation'
const pages = ['Trading results', 'Performance', 'Task execution']
const icons = [<Activity />, <ChartNoAxesColumn />, <Layers />]
function first(r: Run) {
  return Math.max(
    0,
    r.decisions.findIndex((d) => d.signal === 'BUY'),
  )
}
function App() {
  const [runs, update] = useState(examples),
    [idx, select] = useState(0),
    [view, show] = useState(0)
  const [selected, pick] = useState(first(examples[0])),
    [notice, notify] = useState(''),
    [loading, busy] = useState(false)
  const [open, setOpen] = useState(false)
  const [batch, setBatch] = useState<Batch | null>(null)
  useEffect(
    () => () => {
      if (batch) URL.revokeObjectURL(batch.url)
    },
    [batch],
  )
  const file = useRef<HTMLInputElement>(null),
    r = runs[idx],
    c = r.c,
    m = r.m
  const timed =
    r.source === 'Simulation' && m.trace === '1'
      ? runs.find((x) => x.rank && x.key === r.key && x.m.mode === m.mode)
      : undefined
  const good = r.state === 'Reference' || r.state === 'Matched'
  const change = (i: number, all = runs) => {
    select(i)
    pick(first(all[i]))
    notify('')
  }
  const load = async (list: File[]) => {
    if (!list.length) return
    busy(true)
    try {
      const extra = await readFolder(list, runs)
      const all = verify([...runs, ...extra])
      update(all)
      change(runs.length, all)
    } catch (e) {
      notify((e as Error).message)
    } finally {
      busy(false)
    }
  }
  const receive = (next: Batch) => {
    const all = [...next.runs, ...runs.filter((r) => r.source !== 'Simulation')]
    setBatch(next)
    update(all)
    change(next.selected, all)
    setOpen(false)
    go(0)
  }
  const date = r.key
    ? new Date(c.start_ist.slice(0, 10) + 'T12:00Z').toLocaleDateString('en-GB', {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        timeZone: 'UTC',
      })
    : ''
  const go = (i: number) => {
    show(i)
    window.scrollTo(0, 0)
  }
  return (
    <>
      <header>
        <div className="shell top">
          <div className="brand">
            <svg width="32" height="32" viewBox="0 0 32 32">
              <rect width="32" height="32" fill="#0b2d35" rx="9" />
              <path d="M6 24l4-12h4l-4 12zM13 24l6-17h4l-6 17z" fill="#4bdfac" />
              <path d="M20 24l3.5-10H27l-3.5 10z" fill="white" />
            </svg>
            ParallelTrade
          </div>
          <nav>
            {pages.map((s, i) => (
              <button key={s} aria-current={i === view ? 'page' : undefined} onClick={() => go(i)}>
                {icons[i]}
                {s}
              </button>
            ))}
          </nav>
          <div className="actions">
            <input
              ref={file}
              type="file"
              hidden
              multiple
              {...{ webkitdirectory: '' }}
              onChange={(e) => {
                load(Array.from(e.target.files || []))
                e.target.value = ''
              }}
            />
            <button
              aria-label="Import run"
              className="loadFolder"
              disabled={loading}
              onClick={() => file.current?.click()}
            >
              <Upload size={16} />
              {loading ? 'Reading…' : 'Import run'}
            </button>
            <button className="import" disabled={loading} onClick={() => setOpen(true)}>
              <Play size={15} fill="currentColor" />
              Run simulation
            </button>
          </div>
        </div>
      </header>
      {open && <Simulation close={() => setOpen(false)} done={receive} />}
      <main className="shell">
        <div className="between heading">
          <div>
            <h1>{pages[view]}</h1>
            {r.key && (
              <div className="meta">
                <CalendarDays />
                {date}
                <i />
                <Clock3 />
                {hm(c.start_ist)}–{hm(r.portfolio.at(-1)!.close_ist)} IST
                <i />
                {c.symbols} {c.symbols === '1' ? 'symbol' : 'symbols'}
                {r.source === 'Demo' && (
                  <>
                    <i />
                    Demo
                  </>
                )}
              </div>
            )}
          </div>
          <div className="runTools">
            <span className={'badge ' + (good ? 'ok' : 'warn')}>
              {good ? <CheckCircle2 /> : <TriangleAlert />}
              {r.state === 'Matched' ? 'Serial match' : r.state}
            </span>
            <label className="picker">
              <FolderOpen />
              <select aria-label="Select run" value={idx} onChange={(e) => change(+e.target.value)}>
                {['Simulation', 'Imported', 'Demo'].map(
                  (source) =>
                    runs.some((item) => item.source === source) && (
                      <optgroup
                        label={
                          source === 'Demo'
                            ? 'Synthetic examples'
                            : source === 'Simulation'
                              ? 'Latest simulation'
                              : 'Local folders'
                        }
                        key={source}
                      >
                        {runs.map(
                          (item, i) =>
                            item.source === source && (
                              <option key={i} value={i}>
                                {item.name}
                                {item.m.mode && !item.name.startsWith('Serial')
                                  ? ' · ' + label(item.m.mode)
                                  : ''}
                              </option>
                            ),
                        )}
                      </optgroup>
                    ),
                )}
              </select>
            </label>
          </div>
        </div>
        {batch && r.source === 'Simulation' && (
          <div className="resultLine between wrap" role="status">
            <span className="flex">
              <CheckCircle2 size={17} />
              <span>
                <b>{batch.file}</b> · {batch.count} {batch.count === 1 ? 'mode' : 'modes'} verified ·{' '}
                {Number(m.samples).toLocaleString()} bars{m.trace === '1' ? ' · Trace' : ''}
              </span>
            </span>
            <a href={batch.url} download="paralleltrade-results.zip">
              <Download size={15} />
              Save results
            </a>
          </div>
        )}
        {notice && (
          <div role="alert" className="banner between">
            {notice}
            <button aria-label="Dismiss" onClick={() => notify('')}>
              <X size={17} />
            </button>
          </div>
        )}
        {!good && (
          <div role="alert" className="banner">
            <b>{r.state} · Excluded from speedup</b>
            <br />
            {r.error || 'Import the matching untraced serial run to verify these results.'}
          </div>
        )}
        {r.key ? (
          <>
            {view === 1 && timed && (
              <div className="banner neutral">
                Showing the separate {label(m.mode)} timing run. The task trace is available under Task
                execution.
              </div>
            )}
            {view === 1 && !timed && !r.rank && good && (
              <div className="banner neutral">
                Selected run excluded from speedup ·{' '}
                {m.controlled === '1' ? 'Controlled scheduling experiment' : 'Task tracing enabled'}
              </div>
            )}
            {view === 0 ? (
              <Trading run={r} selected={selected} key={idx} pick={pick} tasks={() => go(2)} />
            ) : view === 1 ? (
              (good || r.state === 'Unverified') && <Performance run={timed ?? r} runs={runs} />
            ) : (
              <Tasks key={idx} pick={pick} run={r} index={selected} back={() => go(0)} />
            )}
          </>
        ) : (
          <div className="box empty">Choose a completed run to view results.</div>
        )}
        <footer className="between">
          <span>
            {r.source === 'Demo'
              ? 'Synthetic replay'
              : r.source === 'Simulation'
                ? 'C++ simulation'
                : 'Local replay'}{' '}
            · {r.manifest.run_id || r.name}
          </span>
          {engine && document.querySelector('meta[name=project-download]') && (
            <a href="/download">Download project</a>
          )}
          <span>Paper trading · INR · All times in IST</span>
        </footer>
      </main>
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
