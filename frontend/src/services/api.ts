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

export interface Trace {
  node_id: string
  node_type: Kind
  status: Status
  reason: string
  latency_ms: number
  model_id: string | null
  output: string | null
  error: string | null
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
  run: (prompt: string, confidence_threshold: number) => request<Execution>('inference', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt, confidence_threshold }),
  }),
}

export const number = (value: number | null | undefined) => value == null ? '—' : value.toLocaleString()
export const milliseconds = (value: number | null | undefined) =>
  value == null ? '—' : value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${value.toFixed(value < 1 ? 2 : 0)} ms`
export const cost = (value: number | null) => value == null ? '—' : `$${value.toFixed(6)}`
export const method = (value: Confidence['method']) => value === 'heuristic' ? 'Local heuristic' : 'Verifier model'
