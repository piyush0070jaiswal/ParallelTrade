import { useState } from 'react'
import { label, scaling, breakout } from './data'
import { Switch } from './trading'

// This is an archived campaign. Keep it separate from the selected replay's measurements.
export function Scaling() {
  const [scenario, setScenario] = useState('Breakout')
  const batch = scenario === 'Batch'
  const focused = scenario === 'Breakout'
  const rows = focused ? breakout.filter(r => r.workload === 'day') : scaling.filter((r) =>
    batch ? r.mode === 'batch' :
      r.mode !== 'batch' && r.strategy === (scenario === 'Robust 31' ? 'robust31' : 'breakout'))
  rows.sort((a,b) => Number(b.mode === "serial") - Number(a.mode === "serial") || +a.workers - +b.workers)
  const max = Math.max(...rows.map((r) => +r.median_ms))
  const fastest = Math.min(...rows.map((r) => +r.median_ms))
  return (
    <section className="box scaling">
      <div className="between wrap">
        <h2>Offline scaling · saved results</h2>
        <Switch items={['Breakout', 'Robust 31', 'Batch']} value={scenario} set={setScenario} />
      </div>
      <p>500 symbols · 375 minutes · {focused ? '32 trials · v0.8' : '9 trials · v0.7'} · four CPU cores · synthetic prices</p>
      <p>{batch
        ? 'Eight breakout portfolios per trial. The baseline runs all eight sequentially.'
        : 'One portfolio per trial. Each mode uses identical signals and cash rules.'}
        {' '}Time includes worker setup and excludes file I/O. Shorter bars are faster.</p>
      <div className="scaleRow scaleHead">
        <span>Mode · workers</span><span>Median</span><span>Speedup</span><span>Wins</span>
      </div>
      {rows.map(r => {
        const reference = batch ? r.workers === '1' : r.mode === 'serial'
        return <div className={'scaleRow' + (reference ? ' baseline' : +r.median_ms === fastest ? ' fastest' : '')} key={r.mode + r.workers}>
          <span>{label(r.mode)} · {r.workers}</span>
          <span className="scaleTime">
            <i style={{width: (+r.median_ms / max * 100) + '%'}} />
            <b>{(+r.median_ms).toFixed(1)} ms</b>
          </span>
          <strong className={+r.speedup > 1 ? 'positive' : ''}>
            {reference ? 'Base' : (+r.speedup).toFixed(2) + '×'}
          </strong>
          <span>{reference ? '—' : (r.wins ?? r.faster_trials) + '/' + r.repeats}</span>
        </div>
      })}
      {focused && <p><b>Try the full day</b> · Run simulation → Use a sample → Breakout benchmark.
        The smaller 500-symbol sample has only six minutes and runs faster in Serial than with two or four workers.</p>}
      <p className="scaleNote">Wins count trials faster than the baseline in that round. Every run matched serial
        decisions, ledger entries and portfolio balances.</p>
    </section>
  )
}
