import { useEffect, useRef, useState } from 'react'
import { ArrowLeftRight, FlaskConical, LoaderCircle } from 'lucide-react'
import { Answer, Card, Jump, PageHeader } from '../components/ui'
import { PolicyCards } from '../components/PolicyCards'
import { QuotaNotice } from '../components/QuotaNotice'
import { isQuotaLimited, method, milliseconds, nodeLabels, number, streamRun } from '../services/api'
import type { ArenaResult, ArenaSide, Benchmark, PolicyName, RoutingPolicy, SystemStatus } from '../services/api'

function Panel({ name, side, status, result }: {
  name: 'fixed' | 'adaptive'; side?: ArenaSide; status?: string; result: ArenaResult | null
}) {
  return <Card tone={name === 'fixed' ? 'coral' : 'lime'} className="arena-panel">
    <div className="card-heading"><h2>{name === 'fixed' ? 'Fixed inference' : 'Adaptive inference'}</h2>
      <span className="pill">{side ? side.metrics.success ? side.errors.length ? 'Partial' : 'Completed' : 'Failed' : status || 'Waiting'}</span>
    </div>
    {status === 'Running' && !side && <p role="status"><LoaderCircle className="spinner" size={17} /> Calling the pipeline…</p>}
    {side && <>
      <div className="arena-stats">
        <span><small>Latency</small><b>{milliseconds(side.metrics.total_latency_ms)}</b></span>
        <span><small>Reported tokens</small><b>{number(side.metrics.reported_usage?.total_tokens)}</b></span>
        <span><small>Model calls</small><b>{side.metrics.attempted_model_calls}</b></span>
      </div>
      <p className="mono">{side.metrics.model_ids.join(' · ') || 'Model ID unavailable'}</p>
      <p>{side.metrics.selected_path.map((kind) => nodeLabels[kind]).join(' → ') || 'No executed path'}</p>
      {name === 'adaptive' && <p>{side.metrics.tool_invocations.length} tool calls · {side.metrics.escalation_count} escalations
        {side.metrics.confidence_score != null && side.metrics.confidence_method &&
          ` · ${side.metrics.confidence_score.toFixed(2)} ${method(side.metrics.confidence_method).toLowerCase()}`}</p>}
      {name === 'adaptive' && result?.execution.plan.policy && <p><b>{result.execution.plan.policy.label}</b> · Threshold {result.execution.plan.limits.confidence_threshold.toFixed(2)}</p>}
      {name === 'adaptive' && result?.execution.warnings.map((warning) => <p className="notice" key={warning}>{warning}</p>)}
      {side.grade && <p><b>Objective check:</b> {side.grade}</p>}
      {side.errors.map((error) => <p className="notice danger" key={error}>{error}</p>)}
      {side.answer && <div className="arena-answer"><Answer text={side.answer} /></div>}
    </>}
  </Card>
}

function difference(value: number | null, suffix: string) {
  if (value === null) return 'Unavailable'
  if (value === 0) return 'Tie'
  return `${value < 0 ? 'Adaptive' : 'Fixed'} · ${Math.abs(value).toLocaleString(undefined, { maximumFractionDigits: 1 })}${suffix}`
}

export function Arena({ system, benchmark, policies, playgroundPending, recordedOnly }: {
  system: SystemStatus | null; benchmark: Benchmark | null; policies: RoutingPolicy[]; playgroundPending: boolean; recordedOnly: boolean
}) {
  const [prompt, setPrompt] = useState('')
  const [policy, setPolicy] = useState<PolicyName>('balanced')
  const [sides, setSides] = useState<Partial<Record<'fixed' | 'adaptive', ArenaSide>>>({})
  const [active, setActive] = useState<'fixed' | 'adaptive' | null>(null)
  const [result, setResult] = useState<ArenaResult | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [quotaLimited, setQuotaLimited] = useState(false)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => { controller.current?.abort() }, [])

  async function run() {
    if (!system?.live_enabled || playgroundPending || controller.current || !prompt.trim()) return
    const request = new AbortController()
    controller.current = request
    setPending(true)
    setError(null)
    setQuotaLimited(false)
    setSides({})
    setActive(null)
    setResult(null)
    try {
      const terminal = await streamRun('arena', prompt, policy, null, request.signal, (event) => {
        const { pipeline, side } = event.data
        if (!pipeline) return
        if (event.type === 'pipeline_started') setActive(pipeline)
        if (event.type === 'pipeline_finished' && side) setSides((old) => ({ ...old, [pipeline]: side }))
      })
      if (terminal.data.arena) setResult(terminal.data.arena)
      else setError(terminal.data.error || 'The comparison did not finish.')
      setQuotaLimited(terminal.data.quota_limited === true)
    } catch (failure) {
      if (!request.signal.aborted) setError(failure instanceof Error ? failure.message : 'The comparison failed.')
    } finally {
      controller.current = null
      if (!request.signal.aborted) {
        setPending(false)
        setActive(null)
      }
    }
  }

  const examples = ['capital', 'arithmetic', 'leave'].filter((key) => benchmark?.prompts[key])
  const recorded = benchmark?.attempts.filter((row) => row.prompt_id === 'arithmetic' && !row.errors.length)
  return <>
    <PageHeader title="Inference Arena" description="One prompt, two inference paths. Fixed runs first, then Adaptive." />
    {!recordedOnly && <><Card><form onSubmit={(event) => { event.preventDefault(); void run() }}>
      <div className="card-heading"><h2>Comparison prompt</h2><ArrowLeftRight size={23} /></div>
      <div className="chips">{examples.map((key) => <button type="button" key={key} disabled={pending}
        onClick={() => setPrompt(benchmark!.prompts[key])}>{key.replaceAll('_', ' ')}</button>)}</div>
      <label className="sr-only" htmlFor="arena-prompt">Comparison prompt</label>
      <textarea id="arena-prompt" rows={4} value={prompt} maxLength={10000}
        placeholder="Give both pipelines the same task…" onChange={(event) => setPrompt(event.target.value)} readOnly={pending} required />
      {policies.length > 0 && <PolicyCards policies={policies} selected={policy} onSelect={setPolicy} disabled={pending} />}
      <button type="submit" className="button button-accent"
        disabled={pending || playgroundPending || !system?.live_enabled || !prompt.trim()}>
        {pending ? <LoaderCircle size={17} className="spinner" /> : <FlaskConical size={17} />}
        {pending ? 'Comparing…' : 'Run comparison'}
      </button>
      {!system?.live_enabled && <p className="notice">Live comparison requires the local API opt-in and a configured Gemini key.</p>}
      {error && <p role="alert" className="notice danger">{error}</p>}
    </form></Card>
    {(quotaLimited || isQuotaLimited(error) || Object.values(sides).some((side) => side.errors.some(isQuotaLimited))) && <QuotaNotice />}
    {(pending || Object.keys(sides).length > 0) && <div className="grid two">
      <Panel name="fixed" side={sides.fixed} status={active === 'fixed' && pending ? 'Running' : undefined} result={result} />
      <Panel name="adaptive" side={sides.adaptive} status={active === 'adaptive' && pending ? 'Running' : undefined} result={result} />
    </div>}
    {result && <Card>
      <h2>Measured differences</h2>
      {result.differences ? <>
        <div className="arena-stats">
          <span><small>Lower latency</small><b>{difference(result.differences.latency_percent, '%')}</b></span>
          <span><small>Fewer reported tokens</small><b>{difference(result.differences.reported_tokens_percent, '%')}</b></span>
          <span><small>Fewer model calls</small><b>{difference(result.differences.model_calls, ' fewer')}</b></span>
          <span><small>Additional tool calls</small><b>{result.differences.tool_invocations === 0 ? 'Tie'
            : result.differences.tool_invocations > 0 ? `Adaptive +${result.differences.tool_invocations}`
              : `Fixed +${-result.differences.tool_invocations}`}</b></span>
        </div>
        <p className="muted">Percentages use Fixed as the baseline. Review answer quality in the response panels.</p>
      </> : <p>Comparison metrics require two completed executions. The recorded outcomes are shown above.</p>}
    </Card>}</>}
    {(recordedOnly || (!result && !pending)) && recorded?.length ? <Card>
      <div className="card-heading"><h2>Recorded arithmetic comparison</h2><span className="pill">Published evidence</span></div>
      <p>{benchmark?.prompts.arithmetic}</p>
      <p className="muted">Recorded execution — not a live API call.</p>
      <div className="grid two">{(['fixed', 'adaptive'] as const).map((mode) => {
        const row = recorded.find((attempt) => attempt.mode === mode)
        return row && <div className="comparison-pane" key={mode}><h3>{mode}</h3>
          <p>{milliseconds(row.latency_ms)} · {number(row.reported_total_tokens)} reported tokens</p>
          {row.answer && <Answer text={row.answer} />}
        </div>
      })}</div>
      <p><Jump to="benchmark">Inspect published comparisons</Jump></p>
    </Card> : recordedOnly ? <p role="status">Published comparison unavailable.</p> : null}
    {recordedOnly && <Jump to="arena">Open live Arena</Jump>}
  </>
}
