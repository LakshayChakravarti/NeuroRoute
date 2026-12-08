export interface SystemStatus {
  status: 'ok'
  credentials_configured: boolean
  live_enabled: boolean
  models: Record<string, string | null>
}

export type Kind = 'FAST_MODEL' | 'ADVANCED_MODEL' | 'CALCULATOR' | 'RETRIEVAL' | 'VERIFIER'
export type Status = 'executed' | 'skipped' | 'failed'
export const nodeLabels: Record<Kind, string> = {
  FAST_MODEL: 'Fast model', ADVANCED_MODEL: 'Advanced model', CALCULATOR: 'Calculator',
  RETRIEVAL: 'Local retrieval', VERIFIER: 'Verifier',
}

export interface Usage {
  prompt_tokens: number | null
  output_tokens: number | null
  total_tokens: number | null
  cached_tokens: number | null
  thought_tokens: number | null
}

export interface Confidence {
  score: number
  method: 'heuristic' | 'verifier_model'
  explanation: string
  issues: string[]
  recommend_escalation: boolean
}

export interface PlanNode {
  id: string
  type: Kind
  order: number
  dependencies: string[]
  reason: string
  condition: { kind: 'always' } | { kind: 'below_confidence'; source_node_id: string }
}

export type PolicyName = 'speed' | 'balanced' | 'quality' | 'budget'
export interface RoutingPolicy {
  name: PolicyName
  label: string
  priority: string
  limits: { confidence_threshold: number; max_model_calls: number; max_escalations: number }
  verification: string
  escalation: string
}

export interface Trace {
  node_id: string
  node_type: Kind
  status: Status
  reason: string
  latency_ms: number
  model_id: string | null
  output: string | null
  error: string | null
  provider_status_code?: number | null
  usage: Usage | null
}

export interface Metrics {
  run_id: string
  total_latency_ms: number
  attempted_model_calls: number
  successful_model_calls: number
  model_ids: string[]
  reported_usage: Usage | null
  tool_invocations: Kind[]
  escalation_count: number
  selected_path: Kind[]
  confidence_score: number | null
  confidence_method: Confidence['method'] | null
  success: boolean
  estimated_cost_usd: number | null
  complexity_category: string | null
  recorded_at: string | null
}

export interface Execution {
  prompt: string
  assessment: {
    score: number
    category: 'SIMPLE' | 'MEDIUM' | 'COMPLEX'
    task_type: string
    requirements: string[]
    signals: Record<string, number>
    reasons: string[]
  }
  plan: {
    nodes: PlanNode[]
    limits: { confidence_threshold: number; max_model_calls: number; max_escalations: number }
    notes: string[]
    policy: RoutingPolicy | null
  }
  calculations: Record<string, string>
  retrieved_chunks: { source: string; chunk_id: string; text: string; relevance: number }[]
  traces: Trace[]
  confidence: Confidence | null
  escalations: {
    node_id: string
    original_model_id: string | null
    escalation_model_id: string | null
    reason: string
    confidence_before: Confidence
    confidence_after: Confidence | null
    latency_ms: number
    selected: boolean
  }[]
  final_response: string | null
  final_node_id: string | null
  warnings: string[]
  errors: string[]
  metrics: Metrics
}

export interface ArenaSide {
  answer: string | null
  metrics: Metrics
  errors: string[]
  grade: string | null
}

export interface ArenaResult {
  prompt: string
  fixed: ArenaSide
  adaptive: ArenaSide
  execution: Execution
  differences: {
    latency_percent: number | null
    reported_tokens_percent: number | null
    model_calls: number
    tool_invocations: number
  } | null
}

export interface RoutePreview {
  prompt: string
  assessment: Execution['assessment']
  plan: Execution['plan']
  alternatives: Execution['plan'][]
}

export interface ReplayCatalog {
  run_id: string
  detail: 'attempt_order_only'
  examples: { title: string; prompt: string; attempt: Benchmark['attempts'][number] & {
    timestamp: string; model_calls: number; successful_model_calls: number; escalations: number;
    tools: Kind[]; confidence: number | null; confidence_method: Confidence['method'] | null;
  } }[]
}

export type EventType =
  | 'execution_started' | 'complexity_assessed' | 'plan_generated' | 'node_started' | 'node_completed'
  | 'node_skipped' | 'node_failed' | 'confidence_evaluated' | 'escalation_triggered'
  | 'execution_completed' | 'execution_failed' | 'pipeline_started' | 'pipeline_finished'

export interface RunEvent {
  execution_id: string
  sequence: number
  timestamp: string
  type: EventType
  data: {
    policy?: RoutingPolicy
    assessment?: Execution['assessment']
    plan?: Execution['plan']
    trace?: Trace
    node_id?: string
    node_type?: Kind
    reason?: string
    confidence?: Confidence
    result?: Execution
    arena?: ArenaResult
    error?: string
    quota_limited?: boolean
    pipeline?: Mode
    side?: ArenaSide
  }
}

type Mode = 'fixed' | 'adaptive'
interface Pipeline {
  completed: number
  successful: number
  average_latency_ms: number | null
  median_latency_ms: number | null
  reported_tokens: number | null
  model_calls: number
  successful_model_calls: number
  failed_attempts: number
  estimated_cost_usd: number | null
  objective_passed: number
  objective_evaluated: number
}
interface Comparison { pairs: number; reduction_percent: number | null }
export interface Benchmark {
  run_id: string
  model_ids: Record<string, string>
  stable_checkpoint: string
  stable_tests_passed: number
  prompts: Record<string, string>
  summary: {
    complete: boolean
    completed_prompt_pairs: number
    planned_prompt_pairs: number
    pipeline: Record<Mode, Pipeline>
    non_retrieval: Record<Mode, Pipeline>
    latency: Comparison
    tokens: Comparison
    cost: Comparison
  }
  attempts: {
    prompt_id: string
    category: string
    mode: Mode
    attempt: number
    answer: string | null
    correctness: string
    evidence_cited: boolean | null
    model_ids: string[]
    path: Kind[]
    errors: string[]
    latency_ms: number
    reported_total_tokens: number | null
  }[]
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/${path}`, init)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : `API request failed (${response.status}).`)
  }
  return response.json() as Promise<T>
}

export const api = {
  system: () => request<SystemStatus>('system'),
  benchmark: () => request<Benchmark>('benchmark'),
  history: () => request<Metrics[]>('history'),
  policies: () => request<RoutingPolicy[]>('policies'),
  replay: () => request<ReplayCatalog>('replay'),
  preview: (prompt: string, policy: PolicyName, confidence_threshold: number) => request<RoutePreview>('preview', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt, policy, confidence_threshold }),
  }),
  run: (prompt: string, confidence_threshold: number) => request<Execution>('inference', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt, confidence_threshold }),
  }),
}

export function isQuotaLimited(error: string | null | undefined): boolean {
  return /\b(?:quota_exhausted|rate_limit|HTTP 429)\b|Gemini quota or rate limit/i.test(error || '')
}

export async function streamRun(
  endpoint: 'inference' | 'arena', prompt: string, policy: PolicyName,
  threshold: number | null, signal: AbortSignal, onEvent: (event: RunEvent) => void,
): Promise<RunEvent> {
  const response = await fetch(`/api/${endpoint}/stream`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, signal,
    body: JSON.stringify({ prompt, policy, confidence_threshold: threshold }),
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : `Request failed (${response.status}).`)
  }
  if (!response.body) throw new Error('The server did not provide an execution stream.')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let sequence = 0
  let executionId: string | null = null
  try {
    for (;;) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        if (!line.trim()) continue
        const event = JSON.parse(line) as RunEvent
        if (event.sequence !== sequence + 1 || (executionId && event.execution_id !== executionId)) {
          throw new Error('The execution stream lost its ordering.')
        }
        sequence = event.sequence
        executionId = event.execution_id
        onEvent(event)
        if (event.type === 'execution_completed' || event.type === 'execution_failed') return event
      }
      if (done) throw new Error('The execution stream ended before a final result arrived.')
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

export const number = (value: number | null | undefined) => value == null ? '—' : value.toLocaleString()
export const milliseconds = (value: number | null | undefined) =>
  value == null ? '—' : value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${value.toFixed(value < 1 ? 2 : 0)} ms`
export const cost = (value: number | null) => value == null ? '—' : `$${value.toFixed(6)}`
export const method = (value: Confidence['method']) => value === 'heuristic' ? 'Local heuristic' : 'Verifier model'
