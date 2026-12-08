import { useEffect, useState } from 'react'
import { CheckCircle2, Circle, GitBranch, LoaderCircle, XCircle } from 'lucide-react'
import { Card, Jump } from './ui'
import { method, milliseconds, nodeLabels, number } from '../services/api'
import type { RunEvent } from '../services/api'

export function LiveTimeline({ events, pending, started }: {
  events: RunEvent[]; pending: boolean; started: number | null
}) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!pending) return
    setNow(Date.now())
    const timer = window.setInterval(() => setNow(Date.now()), 200)
    return () => window.clearInterval(timer)
  }, [pending])
  if (!started) return null
  const assessment = events.find((event) => event.type === 'complexity_assessed')?.data.assessment
  const plan = events.find((event) => event.type === 'plan_generated')?.data.plan
  const confidence = [...events].reverse().find((event) => event.type === 'confidence_evaluated')?.data.confidence
  const latest = events.at(-1)
  const result = latest?.data.result
  const openNodes = new Set(events.filter((event) => event.type === 'node_started').map((event) => event.data.node_id))
  for (const event of events) if (event.data.trace) openNodes.delete(event.data.trace.node_id)
  const active = pending ? plan?.nodes.find((node) => openNodes.has(node.id)) : undefined
  const stage = active ? nodeLabels[active.type] : pending ? (plan ? 'Following the plan' : 'Assessing the prompt')
    : latest?.type === 'execution_completed' ? 'Execution complete'
      : latest?.type === 'execution_failed' ? 'Execution failed' : 'Stream ended'
  return <Card className="live-timeline">
    <div className="card-heading"><h2>Execution timeline</h2><Jump to="graph">Inspect graph</Jump></div>
    <p className="timeline-stage">{pending && <LoaderCircle size={17} className="spinner" />}
      <b role="status">{stage}</b><code>{result ? milliseconds(result.metrics.total_latency_ms)
        : pending ? `${(Math.max(now - started, 0) / 1000).toFixed(1)} s` : '—'}</code></p>
    {assessment && <p>{assessment.category} · Complexity <b>{assessment.score}/100</b></p>}
    {plan && <ol className="live-steps">{plan.nodes.map((node) => {
      const trace = events.find((event) => event.data.trace?.node_id === node.id)?.data.trace
      const isActive = active?.id === node.id
      const status = trace?.status ?? (isActive ? 'running' : pending ? 'planned' : 'unreported')
      const Icon = isActive ? LoaderCircle : trace?.status === 'executed' ? CheckCircle2 : trace?.status === 'failed' ? XCircle : Circle
      return <li key={node.id} className={isActive ? 'live-active' : ''}>
        <Icon size={19} className={isActive ? 'spinner' : ''} />
        <div><b>{nodeLabels[node.type]}</b><small>{trace?.error || trace?.reason || node.reason}</small>
          {trace?.model_id && <code>{trace.model_id}</code>}</div>
        <span className={`pill pill-${status}`}>{status}</span>
        {trace && trace.status !== 'skipped' && <code>{milliseconds(trace.latency_ms)} · {number(trace.usage?.total_tokens)} tokens</code>}
      </li>
    })}</ol>}
    {confidence && <p><b>{confidence.score.toFixed(2)}</b> · {method(confidence.method)} · approximate assessment</p>}
    {events.filter((event) => event.type === 'escalation_triggered').map((event) =>
      <p className="notice escalation-note" key={event.sequence}><GitBranch size={17} />{event.data.reason}</p>)}
  </Card>
}
