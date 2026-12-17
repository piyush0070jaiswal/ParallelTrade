import { useEffect, useRef, useState } from 'react'
import { AlertCircle, CloudUpload, Download, FileSpreadsheet, LoaderCircle, Play, X } from 'lucide-react'
import { strFromU8, unzipSync } from 'fflate'
import { parse, verify, templates, type Run, label } from './data'

export const engine = document.querySelector<HTMLMetaElement>('meta[name=engine]')?.content
const local = ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname)
const presets = {
  'two_symbols.csv': 'Two symbols',
  'competing_cash.csv': 'Competing cash',
  'burst500.csv': '500 symbols',
  'day.csv': 'Full day',
}
export type Batch = { runs: Run[]; file: string; url: string; count: number; selected: number }

// The server compares all four business CSVs before creating the archive. Share the
// parsed serial records across those identical runs, keeping each run's own measurements.
async function decode(blob: Blob, file: string, mode: string, trace: boolean): Promise<Batch> {
  const files = unzipSync(new Uint8Array(await blob.arrayBuffer()), {
    filter: ({ name }) =>
      name.includes('/') &&
      (name.startsWith('serial/') || !/^.+\/(decisions|ledger|trades|portfolio)\.csv$/.test(name)),
  })
  const folders = new Map<string, Record<string, string>>()
  for (const [path, content] of Object.entries(files)) {
    const [folder, key] = path.split('/')
    if (!folders.has(folder)) folders.set(folder, {})
    folders.get(folder)![key] = strFromU8(content)
  }
  const ref = folders.get('serial')
  if (!ref) throw Error('Serial reference missing from the engine response.')
  const records = Object.fromEntries(
    ['decisions', 'trades', 'ledger', 'portfolio'].map((k) => [k + '.csv', ref[k + '.csv']]),
  )
  const parsed: Run[] = []
  let selected = -1
  for (const [name, folder] of folders) {
    if (!folder['comparison.txt']?.startsWith('MATCH '))
      throw Error('Engine comparison failed for ' + name)
    if (name === mode + (trace ? '-trace' : '')) selected = parsed.length
    const title = name.endsWith('-trace')
      ? 'Task trace'
      : name === 'serial'
        ? 'Serial reference'
        : 'Timed run'
    const r = parse(title, { ...records, ...folder }, 'Simulation', parsed[0])
    if (!r.key) throw Error(r.error)
    parsed.push(r)
  }
  const runs = verify(parsed)
  if (selected < 0 || runs.some((r) => r.error || r.state === 'Unverified'))
    throw Error('Incomplete engine response.')
  return {
    runs,
    file,
    selected,
    url: URL.createObjectURL(blob),
    count: runs.filter((r) => r.rank).length,
  }
}
export function Simulation({ close, done }: { close: () => void; done: (b: Batch) => void }) {
  const dialog = useRef<HTMLDialogElement>(null),
    fileInput = useRef<HTMLInputElement>(null)
  const [file, choose] = useState<File | null>(null),
    [cash, setCash] = useState('100000'),
    [mode, setMode] = useState('adaptive')
  const [trace, setTrace] = useState(true),
    [compare, setCompare] = useState(true),
    [steal, setSteal] = useState(true)
  const [running, setRunning] = useState(false),
    [error, setError] = useState(''),
    [drag, highlight] = useState(false)
  const [workers, setWorkers] = useState('4'),
    [capacity, setCapacity] = useState('4096')
  const controller = useRef<AbortController | null>(null)
  useEffect(() => {
    dialog.current?.showModal()
    return () => controller.current?.abort()
  }, [])
  const accept = (f?: File) => {
    highlight(false)
    if (!f) return
    if (!/\.csv$/i.test(f.name) || !f.size || f.size > 20 * 1024 ** 2) {
      setError('Select a nonempty CSV file up to 20 MiB.')
      choose(null)
      return
    }
    setError('')
    choose(f)
  }
  const simulate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!engine || running) return
    if (!file) {
      setError('Choose a CSV or use a sample first.')
      return
    }
    if (!/^\d+(\.\d{1,2})?$/.test(cash)) {
      setError('Enter starting cash in rupees with up to two decimals.')
      return
    }
    const [whole, frac = ''] = cash.split('.')
    const paise = (BigInt(whole) * 100n + BigInt(frac.padEnd(2, '0'))).toString()
    const params = new URLSearchParams({
      mode,
      workers: parallel ? workers : '1',
      capacity: parallel ? capacity : '4096',
      cash: paise,
      all: compare ? '1' : '0',
      trace: trace ? '1' : '0',
      steal: steal ? '1' : '0',
    })
    setRunning(true)
    setError('')
    controller.current = new AbortController()
    try {
      const response = await fetch('/api/simulate?' + params, {
        method: 'POST',
        headers: { 'Content-Type': 'text/csv', 'X-ParallelTrade': engine },
        body: file,
        signal: controller.current.signal,
      })
      if (!response.ok) throw Error((await response.json()).error || 'Simulation failed.')
      if (!response.headers.get('Content-Type')?.startsWith('application/zip'))
        throw Error('Reload this dashboard to reconnect to the engine.')
      const result = await decode(await response.blob(), file.name, mode, trace)
      if (!controller.current.signal.aborted) done(result)
      else URL.revokeObjectURL(result.url)
    } catch (reason) {
      if (!controller.current.signal.aborted)
        setError(
          reason instanceof TypeError
            ? 'Connection lost. Check that the dashboard server is running.'
            : String((reason as Error).message),
        )
    } finally {
      setRunning(false)
    }
  }
  const parallel = mode !== 'serial' || compare
  return (
    <dialog className="simulation" ref={dialog} onCancel={close} aria-labelledby="simulation-title">
      <form onSubmit={simulate}>
        <div className="between">
          <h2 id="simulation-title">Run simulation</h2>
          <button type="button" className="closeDialog" aria-label="Close simulation" onClick={close}>
            <X size={19} />
          </button>
        </div>
        {!engine ? (
          <div className="setup">
            <p>
              This HTML file can inspect saved runs. Start the C++ engine from the trading folder to run
              new simulations.
            </p>
            <pre>python3 dashboard.py</pre>
            <p>
              Open <a href="http://127.0.0.1:3000/">127.0.0.1:3000</a> after the build finishes. On
              Windows use <code>py dashboard.py</code>.
            </p>
          </div>
        ) : (
          <>
            <p className="engineStatus">
              <i />
              {local ? 'Local C++ engine' : 'Cloud C++ engine'} · Paper trading
            </p>
            <fieldset disabled={running}>
              <input
                type="file"
                accept=".csv,text/csv"
                hidden
                ref={fileInput}
                onChange={(e) => {
                  accept(e.target.files?.[0])
                  e.target.value = ''
                }}
              />
              <button
                type="button"
                className={'drop ' + (drag ? 'active' : '')}
                onClick={() => fileInput.current?.click()}
                onDragOver={(e) => {
                  e.preventDefault()
                  highlight(true)
                }}
                onDragLeave={() => highlight(false)}
                onDrop={(e) => {
                  e.preventDefault()
                  if (!running) accept(e.dataTransfer.files[0])
                }}
              >
                {file ? <FileSpreadsheet /> : <CloudUpload />}
                <b>{file?.name || 'Choose a CSV or drop it here'}</b>
                <small>
                  {file
                    ? Math.ceil(file.size / 1024).toLocaleString() + ' KB · Click to replace'
                    : 'One day of minute bars · Up to 20 MiB'}
                </small>
              </button>
              <div className="sampleLine between wrap">
                <select
                  aria-label="Use a sample"
                  value=""
                  onChange={(e) => {
                    const name = e.target.value
                    if (name) {
                      accept(new File([templates[name]], name))
                      setCash(name === 'competing_cash.csv' ? '1600' : '100000')
                    }
                  }}
                >
                  <option value="">Use a sample</option>
                  {Object.entries(presets).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
                <a href="/template.csv" download="market-template.csv">
                  <Download size={14} />
                  CSV template
                </a>
              </div>
              <details>
                <summary>CSV format and units</summary>
                <p>
                  Use one bar per symbol per minute, with no gaps. The template uses integer paise and
                  IST timestamps such as 2026-12-15T09:15:00+05:30.
                </p>
                <code>start_ist,symbol,open_p,high_p,low_p,close_p,volume</code>
                <p>
                  For prices in rupees, use these columns and timestamps such as 2026-12-15 09:15 in IST.
                </p>
                <code>timestamp,symbol,open,high,low,close,volume</code>
              </details>
              <div className="fields">
                <label>
                  Execution mode
                  <select value={mode} onChange={(e) => setMode(e.target.value)}>
                    {['adaptive', 'dag', 'partition', 'pool', 'serial'].map((x) => (
                      <option value={x} key={x}>
                        {label(x)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Starting cash (₹)
                  <input
                    inputMode="decimal"
                    required
                    maxLength={22}
                    value={cash}
                    onChange={(e) => setCash(e.target.value)}
                  />
                </label>
                {parallel && (
                  <>
                    <label>
                      Workers
                      <input
                        type="number"
                        min="1"
                        max="64"
                        required
                        value={workers}
                        onChange={(e) => setWorkers(e.target.value)}
                      />
                    </label>
                    <label>
                      Queue capacity
                      <input
                        type="number"
                        min="1"
                        max="65536"
                        required
                        value={capacity}
                        onChange={(e) => setCapacity(e.target.value)}
                      />
                    </label>
                  </>
                )}
              </div>
              <label className="option">
                <input
                  type="checkbox"
                  checked={compare}
                  onChange={(e) => setCompare(e.target.checked)}
                />
                Compare all five modes
              </label>
              <label className="option">
                <input type="checkbox" checked={trace} onChange={(e) => setTrace(e.target.checked)} />
                Capture task trace for {label(mode)}
              </label>
              {(compare || mode === 'adaptive') && (
                <label className="option">
                  <input type="checkbox" checked={steal} onChange={(e) => setSteal(e.target.checked)} />
                  Enable work stealing in Adaptive
                </label>
              )}
            </fieldset>
            <p>
              {local
                ? 'The CSV stays on this computer.'
                : 'The CSV goes to your cloud workspace for this run.'}{' '}
              Temporary files are removed after processing. Save your results before running again.
            </p>
            {error && (
              <div className="formError" role="alert">
                <AlertCircle size={16} />
                {error}
              </div>
            )}
            <button className="import start" type="submit" disabled={running}>
              {running ? (
                <>
                  <LoaderCircle className="spin" size={16} />
                  Running C++ simulation…
                </>
              ) : (
                <>
                  <Play size={15} fill="currentColor" />
                  Start simulation
                </>
              )}
            </button>
          </>
        )}
      </form>
    </dialog>
  )
}
