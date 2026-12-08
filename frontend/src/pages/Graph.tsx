import { useMemo, useState } from 'react'
import { Background, Controls, Handle, MarkerType, Position, ReactFlow } from '@xyflow/react'
import type { Edge, Node, NodeProps } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { BrainCircuit, Calculator, Database, GitBranch, MessageSquare, Route, ShieldCheck, Workflow, Zap } from 'lucide-react'
import { useReducedMotion } from 'framer-motion'
import { Card, Empty, Jump, PageHeader } from '../components/ui'
import { milliseconds, nodeLabels, number } from '../services/api'
import type { Execution, Kind, PlanNode, Trace } from '../services/api'

type Stage = Kind | 'input' | 'analysis' | 'plan' | 'response' | 'escalation'
type FlowData = {
  stage: Stage
  label: string
  caption: string
  detail: string
  trace?: Trace
  node?: PlanNode
}
type FlowNode = Node<FlowData, 'trace'>

const styles = {
  input: ['white', MessageSquare], analysis: ['lavender', BrainCircuit], plan: ['sky', Workflow],
  response: ['lime', ShieldCheck], escalation: ['coral', GitBranch], FAST_MODEL: ['lime', Zap],
  ADVANCED_MODEL: ['lavender', BrainCircuit], CALCULATOR: ['sky', Calculator], RETRIEVAL: ['sky', Database],
  VERIFIER: ['lavender', ShieldCheck],
} as const

function TraceNode({ data, selected }: NodeProps<FlowNode>) {
  const [tone, Icon] = styles[data.stage]
  const status = data.trace?.status
  const outcomeTone = data.stage === 'response' && data.caption === 'No answer' ? 'coral' : tone
  return <div className={`flow-node tone-${outcomeTone} ${status || ''} ${selected ? 'selected' : ''}`}>
    {data.stage !== 'input' && <Handle type="target" position={Position.Top} />}
    <Icon size={19} /><div><strong>{data.label}</strong><small>{data.caption}</small>
      {data.trace?.model_id && <small>{data.trace.model_id}</small>}</div>
    {status && <span className={`trace-dot ${status}`} title={status} />}
    {data.stage !== 'response' && <Handle type="source" position={Position.Bottom} />}
  </div>
}

const nodeTypes = { trace: TraceNode }

function buildFlow(result: Execution, animate: boolean) {
  const nodes: FlowNode[] = []
  const edges: Edge[] = []
  const depth = new Map<string, number>()
  const widths = new Map<number, number>()
  function add(id: string, level: number, data: FlowData) {
    const column = widths.get(level) || 0
    widths.set(level, column + 1)
    depth.set(id, level)
    nodes.push({ id, type: 'trace', position: { x: column * 252, y: level * 110 }, data, draggable: false })
  }
  function edge(source: string, target: string, conditional = false, taken = true) {
    const color = conditional ? '#b85b2d' : '#181818'
    edges.push({
      id: `${source}:${target}`, source, target, type: 'smoothstep',
      animated: conditional && taken && animate, markerEnd: { type: MarkerType.ArrowClosed, color },
      style: { stroke: color, strokeWidth: 2, strokeDasharray: conditional ? '6 4' : undefined },
    })
  }
  add('input', 0, { stage: 'input', label: 'Input', caption: `${result.prompt.length} characters`, detail: result.prompt })
  add('analysis', 1, { stage: 'analysis', label: 'Complexity analysis', caption: `${result.assessment.score}/100 · ${result.assessment.category}`,
    detail: result.assessment.reasons.join(' ') })
  add('plan', 2, { stage: 'plan', label: 'Dynamic plan', caption: `${result.plan.nodes.length} planned nodes`,
    detail: `Threshold ${result.plan.limits.confidence_threshold.toFixed(2)} · ${result.plan.limits.max_model_calls} model attempts · ${result.plan.limits.max_escalations} escalations` })
  edge('input', 'analysis')
  edge('analysis', 'plan')
  for (const node of result.plan.nodes) {
    const id = `task:${node.id}`
    const parents = node.dependencies.length ? node.dependencies.map((key) => `task:${key}`) : ['plan']
    const trace = result.traces.find((item) => item.node_id === node.id)
    const conditional = node.condition.kind === 'below_confidence'
    const level = Math.max(...parents.map((parent) => depth.get(parent) ?? 2)) + 1
    add(id, level, {
      stage: conditional ? 'escalation' : node.type,
      label: conditional ? `Escalation · ${nodeLabels[node.type]}` : nodeLabels[node.type],
      caption: `${trace?.status || 'skipped'} · ${trace?.status === 'skipped' ? 'not run' : milliseconds(trace?.latency_ms)}`,
      detail: node.reason, trace, node,
    })
    for (const parent of parents) edge(parent, id, conditional, trace?.status === 'executed')
  }
  add('response', Math.max(...depth.values()) + 1, { stage: 'response', label: 'Final response',
    caption: result.final_response ? 'Answer returned' : 'No answer', detail: result.final_response || 'No answer was produced.' })
  if (result.final_node_id) {
    edge(`task:${result.final_node_id}`, 'response')
    for (const node of result.plan.nodes) {
      if (node.type === 'VERIFIER' && node.dependencies.includes(result.final_node_id)
        && result.traces.some((trace) => trace.node_id === node.id && trace.status === 'executed')) edge(`task:${node.id}`, 'response')
    }
  } else {
    const nonterminal = new Set(result.plan.nodes.flatMap((node) => node.dependencies))
    result.plan.nodes.filter((node) => !nonterminal.has(node.id)).forEach((node) => edge(`task:${node.id}`, 'response'))
  }
  for (const node of nodes) node.position.x -= ((widths.get(depth.get(node.id)!) || 1) - 1) * 126
  return { nodes, edges }
}

export function Graph({ result }: { result: Execution | null }) {
  const [selected, setSelected] = useState('plan')
  const reduced = useReducedMotion()
  const flow = useMemo(() => result ? buildFlow(result, !reduced) : null, [result, reduced])
  const item = flow?.nodes.find((node) => node.id === selected)?.data
  return <>
    <PageHeader title="Execution Graph" description="The validated plan and actual outcomes from the latest Playground run." />
    {!flow || !result ? <Empty title="No execution to inspect" action={<Jump to="playground" accent>Open Playground</Jump>}>
      Run a prompt in Playground to see the selected models, tools, and dependencies.
    </Empty> : <div className="grid graph-layout">
      <Card className="graph-card"><div className="graph-caption"><span><Route size={17} /> Execution #{result.metrics.run_id.slice(0, 8)}</span>
        <span>Dashed edges indicate escalation</span></div>
        <div className="flow" aria-label="Execution graph. Select a node for details.">
          <ReactFlow<FlowNode, Edge> key={result.metrics.run_id} nodes={flow.nodes} edges={flow.edges} nodeTypes={nodeTypes}
            onNodeClick={(_, node) => setSelected(node.id)} fitView fitViewOptions={{ padding: 0.16 }}
            minZoom={0.2} maxZoom={2} nodesConnectable={false} proOptions={{ hideAttribution: true }}>
            <Background color="#c9c1b1" gap={21} size={1.8} /><Controls showInteractive={false} />
          </ReactFlow>
        </div></Card>
      <Card><div className="card-heading"><h2>Node inspector</h2>{item?.trace && <span className={`pill pill-${item.trace.status}`}>{item.trace.status}</span>}</div>
        <label className="inspector-label">Selected node
          <select value={selected} onChange={(event) => setSelected(event.target.value)}>
            {flow.nodes.map((node) => <option key={node.id} value={node.id}>{node.data.label}</option>)}
          </select>
        </label>
        {item && <><h3>{item.label}</h3><p>{item.detail}</p>
          {item.node?.condition.kind === 'below_confidence' && <p className="notice">Runs when {item.node.condition.source_node_id} confidence is below {result.plan.limits.confidence_threshold.toFixed(2)}.</p>}
          {item.trace && <>
            <dl className="inspector"><dt>Latency</dt><dd>{item.trace.status === 'skipped' ? 'Not run' : milliseconds(item.trace.latency_ms)}</dd>
              <dt>Model</dt><dd>{item.trace.model_id || '—'}</dd>
              <dt>Input tokens</dt><dd>{number(item.trace.usage?.prompt_tokens)}</dd>
              <dt>Output tokens</dt><dd>{number(item.trace.usage?.output_tokens)}</dd>
              <dt>Total tokens</dt><dd>{number(item.trace.usage?.total_tokens)}</dd></dl>
            <p>{item.trace.reason}</p>
            {item.trace.error && <p className="notice danger">{item.trace.error}</p>}
            {item.trace.output && <details className="disclosure"><summary>Node output</summary><pre>{item.trace.output}</pre></details>}
          </>}
        </>}
      </Card>
    </div>}
  </>
}
