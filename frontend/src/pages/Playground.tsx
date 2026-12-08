import { ArrowRight, Calculator, Check, CircleHelp, Database, Gauge, LoaderCircle, Play } from 'lucide-react'
import type { FormEvent } from 'react'
import { Answer, Card, Jump, ModelList, PageHeader, Stat } from '../components/ui'
import { LiveTimeline } from '../components/LiveTimeline'
import { PolicyCards } from '../components/PolicyCards'
import { QuotaNotice } from '../components/QuotaNotice'
import { cost, isQuotaLimited, method, milliseconds, nodeLabels, number } from '../services/api'
import type { Execution, PolicyName, RoutePreview, RoutingPolicy, RunEvent, SystemStatus } from '../services/api'

const examples = [
  { name: 'Factual', prompt: 'What is the capital of Japan?' },
  { name: 'Calculator', prompt: 'Calculate (18 + 6) * 3.' },
  { name: 'Local retrieval', prompt: 'How many annual leave days do full-time employees receive according to the employee handbook?' },
  { name: 'Reasoning', prompt: 'Compare three database migration strategies under constraints of downtime, cost and rollback risk. First explain assumptions, then rank them in a table and justify your recommendation.' },
  { name: 'Escalation', prompt: 'Compare rail and road freight for a small warehouse.', threshold: 0.9 },
]
const maxSignal: Record<string, number> = {
  length: 15, structure: 10, reasoning: 30, task_type: 10, mathematics: 12, retrieval: 14,
  ambiguity: 12, risk: 25, constraints: 12, dependencies: 10,
}

export interface PlaygroundState {
  prompt: string
  threshold: number
  policy: PolicyName
  pending: boolean
  error: string | null
  result: Execution | null
  events: RunEvent[]
  started: number | null
  submittedPrompt: string
}

export function Playground({ system, state, policies, setPolicy, setPrompt, setThreshold, onRun, onPreview, preview, previewPending, previewError }: {
  system: SystemStatus | null
  state: PlaygroundState
  policies: RoutingPolicy[]
  setPolicy: (name: PolicyName) => void
  setPrompt: (value: string) => void
  setThreshold: (value: number) => void
  onRun: () => void
  onPreview: () => void
  preview: RoutePreview | null
  previewPending: boolean
  previewError: string | null
}) {
  const { prompt, threshold, pending, error, result } = state
  function submit(event: FormEvent) {
    event.preventDefault()
    if (system?.live_enabled && prompt.trim() && !pending) onRun()
  }
  return <>
    <PageHeader title="Playground" description="Run a prompt and inspect the decisions behind the answer." />
    <div className="grid workspace">
      <Card><form onSubmit={submit}>
        <div className="card-heading"><h2>Compose a prompt</h2>
          <span className="pill">{policies.find((policy) => policy.name === state.policy)?.label || 'Balanced'}</span></div>
        <div className="chips" aria-label="Example prompts">{examples.map((example) => <button key={example.name} type="button" disabled={pending}
          onClick={() => { setPrompt(example.prompt); if (example.threshold !== undefined) setThreshold(example.threshold) }}>
          {example.name}</button>)}</div>
        <label className="sr-only" htmlFor="prompt">Prompt</label>
        <textarea id="prompt" value={prompt} onChange={(event) => setPrompt(event.target.value)} maxLength={10000} readOnly={pending}
          placeholder="Ask a question or give NeuroRoute a task…" rows={4} required />
        <div className="threshold">
          <label htmlFor="threshold">Confidence threshold</label><output htmlFor="threshold" className="mono">{threshold.toFixed(2)}</output>
          <input id="threshold" type="range" min={0} max={1} step={0.01} value={threshold} disabled={pending}
            onChange={(event) => setThreshold(Number(event.target.value))} />
        </div>
        <div className="compose-footer"><button type="submit" className="button button-accent"
          disabled={!system?.live_enabled || pending || !prompt.trim()}>
          {pending ? <LoaderCircle className="spinner" size={17} /> : <Play size={17} />}
          {pending ? 'Running inference…' : 'Run inference'}</button>
          <button type="button" className={`button ${system?.live_enabled ? '' : 'button-accent'}`}
            disabled={previewPending || !prompt.trim()} onClick={onPreview}>
            {previewPending ? 'Planning…' : 'Preview Route'}</button>
          <small className="mono">{prompt.length.toLocaleString()} / 10,000</small>
        </div>
        {!system?.live_enabled && <p className="notice">{!system ? 'Connect the local FastAPI server to check configuration.'
          : system.credentials_configured ? 'Read-only mode. Set NEUROROUTE_V2_LIVE=1 when starting the local API to enable inference.'
            : 'Gemini credentials are unavailable. Set GEMINI_API_KEY on the server to enable inference.'}</p>}
        {error && <p role="alert" className="notice danger">{error}</p>}
        {previewError && <p role="alert" className="notice danger">{previewError}</p>}
      </form></Card>
      <Card tone="sky"><div className="card-heading"><h2>Configuration</h2><Gauge size={24} /></div><ModelList system={system} />
        <div className="tool-tags"><span><Calculator size={16} /> Calculator</span><span><Database size={16} /> Local retrieval</span></div>
        <small>Tool selection follows the execution plan.</small></Card>
    </div>
    {policies.length > 0 && <PolicyCards policies={policies} selected={state.policy} onSelect={setPolicy} disabled={pending} />}
    {(isQuotaLimited(error) || result?.errors.some(isQuotaLimited) || result?.traces.some((item) => item.provider_status_code === 429)) && <QuotaNotice />}
    {preview && <Card tone="sky">
      <div className="card-heading"><h2>Route Preview</h2><a href="#route-preview" className="button">Inspect planned graph</a></div>
      <p className="muted">Planning only · No provider calls or tools executed</p>
      <details className="disclosure"><summary>Previewed prompt</summary><p>{preview.prompt}</p></details>
      <p><b>{preview.assessment.score} / 100 · {preview.assessment.category}</b> · {preview.assessment.task_type.replaceAll('_', ' ')}</p>
      <ul>{preview.assessment.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
      <div className="signals">{Object.entries(preview.assessment.signals).map(([name, points]) =>
        <div key={name}><span>{name.replaceAll('_', ' ')}</span><progress value={points} max={maxSignal[name] ?? Math.max(points, 1)} /><code>{points}</code></div>)}</div>
      {preview.plan.notes.map((note) => <p className="notice" key={note}>{note}</p>)}
      <h3>Same prompt, four policies</h3>
      <p>Alternatives use their default thresholds. The selected policy uses the threshold submitted in Playground.</p>
      <div className="preview-table"><table><thead><tr><th>Policy</th><th>Planned nodes</th><th>Model / escalation limits</th><th>Threshold</th></tr></thead>
        <tbody>{preview.alternatives.map((plan) => <tr key={plan.policy?.name}>
          <th scope="row">{plan.policy?.label}{plan.policy?.name === preview.plan.policy?.name ? ' (selected)' : ''}</th>
          <td>{plan.nodes.map((node) => nodeLabels[node.type] + (node.condition.kind === 'below_confidence' ? ' (conditional)' : '')).join(', ')}</td>
          <td>{plan.limits.max_model_calls} / {plan.limits.max_escalations}</td><td>{plan.limits.confidence_threshold.toFixed(2)}</td>
        </tr>)}</tbody></table></div>
    </Card>}
    <LiveTimeline events={state.events} pending={pending} started={state.started} />
    {result && <RunResult result={result} />}
  </>
}

function RunResult({ result }: { result: Execution }) {
  const { assessment, plan, metrics, confidence } = result
  return <>
    <div className="section-heading"><h2>Latest execution</h2><Jump to="graph">Inspect graph</Jump></div>
    <div className="grid four">
      <Stat title="Latency" value={milliseconds(metrics.total_latency_ms)} tone="lime" />
      <Stat title="Reported tokens" value={number(metrics.reported_usage?.total_tokens)} tone="lavender" />
      <Stat title="Model calls" value={metrics.attempted_model_calls} detail={`${metrics.successful_model_calls} successful`} tone="sky" />
      <Stat title="Escalations" value={metrics.escalation_count} detail={`Estimated cost: ${cost(metrics.estimated_cost_usd)}`} tone="coral" />
    </div>
    <div className="grid workspace">
      <Card><div className="card-heading"><h2>Final response</h2><span className="pill">{metrics.success ? 'Answer returned' : 'Failed'}</span></div>
        <details className="disclosure"><summary>Submitted prompt</summary><p>{result.prompt}</p></details>
        {result.final_response ? <Answer text={result.final_response} /> : <p>No answer was returned for this run.</p>}
        {result.errors.map((error) => <p key={error} className="notice danger">{error}</p>)}
        {result.warnings.map((warning) => <p key={warning} className="notice">{warning}</p>)}
      </Card>
      <Card><div className="card-heading"><h2>Complexity</h2><span className="pill tone-lavender">{assessment.category}</span></div>
        <p className="muted">Local heuristic · {plan.policy?.label || 'Default routing'}</p>
        <div className="score-layout"><div className="gauge" style={{ '--angle': `${assessment.score}%` } as React.CSSProperties}>
          <span><strong>{assessment.score}</strong><small> / 100</small></span>
        </div><div><b>{assessment.task_type.replaceAll('_', ' ')}</b>
          <p className="muted">{assessment.requirements.join(', ') || 'No additional requirements'}</p></div></div>
        <div className="signals">{Object.entries(assessment.signals).map(([name, points]) =>
          <div key={name}><span>{name.replaceAll('_', ' ')}</span><progress value={points} max={maxSignal[name] ?? Math.max(points, 1)} /><code>{points}</code></div>)}</div>
        <ul>{assessment.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
      </Card>
    </div>
    <div className="grid workspace">
      <Card><div className="card-heading"><h2>Execution plan</h2><span className="mono">#{metrics.run_id.slice(0, 8)}</span></div>
        <ol className="plan-list">{plan.nodes.map((node) => {
          const trace = result.traces.find((item) => item.node_id === node.id)
          return <li key={node.id}><span className={`trace-dot ${trace?.status || 'skipped'}`} />
            <div><b>{nodeLabels[node.type]}{node.condition.kind === 'below_confidence' ? ' · Conditional' : ''}</b>
              <small>{node.reason}</small>{trace?.model_id && <code>{trace.model_id}</code>}</div>
            <span className="pill">{trace?.status || 'skipped'}</span>
          </li>
        })}</ol>
        <p className="muted">Budget: {plan.limits.max_model_calls} model attempts · {plan.limits.max_escalations} escalation</p>
        <p className="mono">{metrics.selected_path.map((kind) => nodeLabels[kind]).join(' → ') || 'No executed path'}</p>
      </Card>
      <Card tone="lavender"><div className="card-heading"><h2>Confidence</h2><CircleHelp size={22} /></div>
        {confidence ? <>
          <div className="confidence-score">{confidence.score.toFixed(2)} <span>{method(confidence.method)}</span></div>
          <p>{confidence.explanation}</p>
          {confidence.issues.length > 0 && <ul>{confidence.issues.map((item) => <li key={item}>{item}</li>)}</ul>}
          <small>Approximate assessment · threshold {plan.limits.confidence_threshold.toFixed(2)}</small>
          <p>{confidence.recommend_escalation ? 'Below threshold' : 'At or above threshold'}</p>
        </> : <p>Confidence was unavailable.</p>}
        {result.escalations.map((step) => <p className="escalation-note" key={step.node_id}><ArrowRight size={17} />
          {step.reason} {step.confidence_before.score.toFixed(2)} → {step.confidence_after?.score.toFixed(2) || 'unavailable'}.</p>)}
      </Card>
    </div>
    {(Object.keys(result.calculations).length > 0 || result.retrieved_chunks.length > 0) && <Card><h2>Tool outputs</h2>
      {Object.entries(result.calculations).map(([expression, value]) =>
        <p className="result-equation" key={expression}><Check size={16} /><code>{expression} = {value}</code></p>)}
      {result.retrieved_chunks.map((chunk) => <details className="disclosure" key={chunk.chunk_id}>
        <summary>{chunk.chunk_id} · relevance {chunk.relevance.toFixed(2)}</summary><p>{chunk.text}</p>
      </details>)}
    </Card>}
  </>
}
