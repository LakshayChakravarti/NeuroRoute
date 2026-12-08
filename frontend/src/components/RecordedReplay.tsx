import { useEffect, useState } from 'react'
import { ListOrdered, RotateCcw, StepForward } from 'lucide-react'
import { Answer, Card, Jump } from './ui'
import { api, method, milliseconds, nodeLabels, number } from '../services/api'
import type { ReplayCatalog } from '../services/api'

export function RecordedReplay() {
  const [catalog, setCatalog] = useState<ReplayCatalog | null>(null)
  const [failed, setFailed] = useState(false)
  const [selected, setSelected] = useState('')
  const [step, setStep] = useState(0)
  useEffect(() => {
    let active = true
    void api.replay().then((data) => { if (active) setCatalog(data) })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [])

  const example = catalog?.examples.find(({ attempt }) => attempt.prompt_id === selected) ?? catalog?.examples[0]
  const row = example?.attempt
  const count = row?.path.length ?? 0
  return <>
    <Card tone="lavender" className="replay-banner">
      <div className="card-heading"><h2>Recorded execution — not a live API call.</h2><ListOrdered size={22} /></div>
      <p>The published CSV preserves the attempted node order and run totals. Inspect one step at a time. Per-node timing and tool outputs are unavailable in this evidence.</p>
    </Card>
    {!row || !example ? <div role={failed ? 'alert' : 'status'} className="notice">
      {failed ? 'Recorded evidence could not be loaded.' : catalog ? 'No examples are available.' : 'Loading recorded examples…'}
    </div> : <div className="grid workspace">
      <Card><h2>Recorded path</h2>
        <label className="inspector-label">Example
          <select value={row.prompt_id} onChange={(event) => { setSelected(event.target.value); setStep(0) }}>
            {catalog!.examples.map((item) => <option value={item.attempt.prompt_id} key={item.attempt.prompt_id}>{item.title}</option>)}
          </select>
        </label>
        <p>{example.prompt}</p>
        <div className="replay-actions">
          <button className="button" type="button" onClick={() => setStep(0)} disabled={step === 0}><RotateCcw size={16} /> Restart</button>
          <button className="button button-accent" type="button" onClick={() => setStep((value) => Math.min(value + 1, count))}
            disabled={step === count}><StepForward size={16} /> Step forward</button>
        </div>
        <p role="status" className="mono">{step} / {count} recorded steps revealed</p>
        <ol className="live-steps">{row.path.map((kind, index) => <li key={`${index}-${kind}`}>
          <code>{index + 1}</code><b>{index < step ? nodeLabels[kind] : 'Recorded step'}</b>
          <span className="pill">{index < step ? 'Revealed' : 'Hidden'}</span>
        </li>)}</ol>
        <p className="muted">Published run {catalog!.run_id.slice(0, 8)} · attempt {row.attempt}</p>
      </Card>
      <Card><h2>Recorded outcome</h2>
        {step < count ? <p>Step through the recorded path to reveal the final answer and measured totals.</p> : <>
          <dl className="inspector">
            <dt>Run latency</dt><dd>{milliseconds(row.latency_ms)}</dd>
            <dt>Reported tokens</dt><dd>{number(row.reported_total_tokens)}</dd>
            <dt>Model calls</dt><dd>{row.successful_model_calls}/{row.model_calls}</dd>
            <dt>Reported model IDs</dt><dd>{row.model_ids.join(' · ') || '—'}</dd>
            {row.confidence_method && row.confidence != null && <><dt>Confidence</dt>
              <dd>{row.confidence.toFixed(2)} · {method(row.confidence_method)}</dd></>}
          </dl>
          {row.answer && <Answer text={row.answer} />}
        </>}
        <p><Jump to="benchmark">Open benchmark evidence</Jump></p>
      </Card>
    </div>}
  </>
}
