import { useRef, useState, useEffect } from 'react'
import { ThemeButton, useTheme } from './theme'
import { createRoot } from 'react-dom/client'
import {
  CalendarDays,
  ChartNoAxesColumn,
  CheckCircle2,
  Clock3,
  FolderOpen,
  ChevronDown,
  ChartCandlestick,
  LayoutDashboard,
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
import { Simulation, engine, replayMarket, type Batch } from './simulation'
const pages = ['Trading results', 'Performance', 'Task execution']
const icons = [<LayoutDashboard />, <ChartNoAxesColumn />, <Layers />]
function first(r: Run) {
  return Math.max(
    0,
    r.decisions.findIndex((d) => d.signal === 'BUY'),
  )
}
function App() {
  const theme = useTheme()
  const [runs, update] = useState(examples),
    [idx, select] = useState(0),
    [view, show] = useState(0)
  const [selected, pick] = useState(first(examples[0])),
    [notice, notify] = useState(''),
    [loading, busy] = useState(false)
  const [open, setOpen] = useState(false)
  const [starting, setStarting] = useState(
    !!document.querySelector('meta[name=real-session]') && !new URLSearchParams(location.search).has('demo')
  )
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
  useEffect(() => {
    if (!starting) return
    replayMarket().then(receive).catch(e => notify('Real replay unavailable. Showing synthetic examples. '+e.message))
      .finally(()=>setStarting(false))
  }, [])
  if (starting) return <div className="shell box empty">Verifying the NSE session against serial execution…</div>
  return (
    <>
      <header>
        <div className="shell top">
          <div className="brand">
            <svg width="32" height="32" viewBox="0 0 32 32">
              <rect width="32" height="32" fill="#355af2" rx="10" />
              <path d="M6 23L11 10H15.5L10.5 23Z" fill="#bed9ff"/>
              <path d="M12.5 23L19 6.5H23.5L17 23Z" fill="white"/>
              <path d="M19 23L22.5 14H27L23.5 23Z" fill="#89f3e4"/>
            </svg>
            {document.querySelector('meta[name=real-session]') ?
              <a href="/" style={{color:'inherit',fontWeight:730}}>Parallel<em>Trade</em></a> :
              <span>Parallel<em>Trade</em></span>}
          </div>
          <nav aria-label="Dashboard">
            {pages.map((s, i) => (
              <button key={s} aria-current={i === view ? 'page' : undefined} onClick={() => go(i)}>
                {icons[i]}
                {s}
              </button>
            ))}
          </nav>
          <div className="actions">
            <ThemeButton {...theme} />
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
        {document.querySelector('meta[name=real-session]') && <p><a href="/">← Markets</a> · Execution lab · NSE minute replay from Upstox. Runs marked Demo use synthetic data.</p>}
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
                <ChartCandlestick />
                {c.symbols} {c.symbols === '1' ? 'symbol' : 'symbols'}
                {r.source === 'Demo' && (
                  <span className="demoTag">Demo</span>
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
              <ChevronDown className="chevron" size={15}/>
            </label>
          </div>
        </div>
        {batch && r.source === 'Simulation' && (
          <div className="resultLine between wrap" role="status">
            <span className="flex">
              <CheckCircle2 size={17} />
              <span>
                <b>{batch.file}</b> · {batch.count} {batch.count === 1 ? 'mode' : 'modes'} verified ·{' '}
                {Number(m.samples).toLocaleString()} bars{r.c.strategy === 'robust31' ? ' · Robust 31' : ''}{m.trace === '1' ? ' · Trace' : ''}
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
