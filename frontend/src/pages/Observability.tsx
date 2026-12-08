import { useState } from 'react'
import { ArrowDownRight, Braces, CheckCircle2, Database, Download, FlaskConical, GitBranch, Timer } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Answer, Card, Empty, Jump, ModelList, PageHeader, RouteArt, Stat } from '../components/ui'
import { cost, milliseconds, nodeLabels, number } from '../services/api'
import type { Benchmark, Metrics, SystemStatus } from '../services/api'

function ComparisonBars({ benchmark, metric = 'average_latency_ms' }: {
  benchmark: Benchmark; metric?: 'average_latency_ms' | 'reported_tokens' | 'model_calls'
}) {
  const percent = metric === 'average_latency_ms'
  const data = (['fixed', 'adaptive'] as const).map((mode) => ({
    name: mode === 'fixed' ? 'Fixed' : 'Adaptive',
    value: benchmark.summary.pipeline[mode][metric],
  }))
  return <div className="chart" role="img" aria-label={percent ? 'Mean latency by pipeline' : 'Reported usage by pipeline'}>
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} layout="vertical" margin={{ left: 0, right: 20, top: 7, bottom: 0 }}>
        <CartesianGrid stroke="#dcd7c9" horizontal={false} strokeDasharray="4 4" />
        <XAxis type="number" tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: '#494841' }}
          tickFormatter={(value: number) => percent ? `${(value / 1000).toFixed(0)}s` : number(value)} />
        <YAxis dataKey="name" type="category" width={68} tickLine={false} axisLine={false} tick={{ fontSize: 13, fill: '#181818' }} />
        <Tooltip cursor={{ fill: '#f4efe4' }} formatter={(value) => percent ? milliseconds(Number(value)) : number(Number(value))}
          contentStyle={{ border: '2px solid #181818', borderRadius: 9, color: '#181818' }} />
        <Bar dataKey="value" name={percent ? 'Mean latency' : metric === 'model_calls' ? 'Model calls' : 'Reported tokens'}
          barSize={27} radius={[0, 5, 5, 0]} stroke="#181818" strokeWidth={1.5} isAnimationActive={false}>
          <Cell fill="#B9A2F5" /><Cell fill="#D4F76A" />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  </div>
}

const percentage = (value: number | null) => value === null ? '—' : `${value.toFixed(1)}%`

export function Overview({ system, benchmark, history, benchmarkError }: {
  system: SystemStatus | null; benchmark: Benchmark | null; history: Metrics[]; benchmarkError: string | null
}) {
  const summary = benchmark?.summary
  const publishedModels = !system?.credentials_configured ? benchmark?.model_ids : undefined
  return <>
    <section className="hero">
      <div className="hero-copy">
        <h1>Think smarter.<br /><em>Compute selectively.</em></h1>
        <p>Adaptive intelligence that routes computation where it matters.</p>
        <Jump to="playground" accent>Open Playground</Jump>
      </div>
      <RouteArt />
    </section>
    <div className="section-heading"><h2>Published benchmark</h2><Jump to="benchmark">Inspect evidence</Jump></div>
    {summary && benchmark ? <div className="grid four">
      <Stat title="Mean latency reduction" value={percentage(summary.latency.reduction_percent)}
        detail={`${summary.latency.pairs} matched pairs`} tone="lime" icon={<Timer size={20} />} />
      <Stat title="Reported token reduction" value={percentage(summary.tokens.reduction_percent)}
        detail={`${summary.tokens.pairs} pairs with complete token totals`} tone="lavender" icon={<Braces size={20} />} />
      <Stat title="Objective checks passed" value={`${summary.pipeline.adaptive.objective_passed}/${summary.pipeline.adaptive.objective_evaluated}`}
        detail="Adaptive pipeline" tone="sky" icon={<CheckCircle2 size={20} />} />
      <Stat title="Automated tests passed" value={benchmark.stable_tests_passed}
        detail={`Stable checkpoint ${benchmark.stable_checkpoint}`} tone="coral" icon={<FlaskConical size={20} />} />
    </div> : <div className="notice">{benchmarkError || 'Loading published evidence…'}</div>}
    <div className="grid overview-details">
      {benchmark && <Card><div className="card-heading"><h2>Mean latency</h2><Timer size={22} /></div>
        <ComparisonBars benchmark={benchmark} />
        <div className="chart-values"><span>Fixed <b>{milliseconds(summary?.pipeline.fixed.average_latency_ms)}</b></span>
          <span>Adaptive <b>{milliseconds(summary?.pipeline.adaptive.average_latency_ms)}</b></span></div>
      </Card>}
      <Card><div className="card-heading"><h2>{publishedModels ? 'Published model roles' : 'Model roles'}</h2><Database size={20} /></div>
        <ModelList system={system} published={publishedModels} /><p className="muted">Roles describe routing responsibilities.</p></Card>
    </div>
    <div className="grid two">
      <Card><h2>Execution architecture</h2>
        <div className="architecture-flow">{['Assess', 'Plan', 'Execute', 'Evaluate'].map((step) => <span key={step}>{step}</span>)}</div>
        <p>Local analysis builds a validated plan. The executor follows its dependencies, captures trace outcomes, and gates refinement on confidence and budget.</p>
        <Jump to="graph">Execution Graph</Jump>
      </Card>
      <Card tone="sky"><h2>How to read these results</h2>
        {summary ? <>
          <p>Retrieval drove the mean latency difference. Across non-retrieval prompts, mean latency was {milliseconds(summary.non_retrieval.fixed.average_latency_ms)} fixed and {milliseconds(summary.non_retrieval.adaptive.average_latency_ms)} adaptive.</p>
          <p className="muted">Both complex prompts ran longer adaptively. The benchmark is preliminary and pricing was unavailable.</p>
        </> : <p>Benchmark observations appear when published evidence is available.</p>}
      </Card>
    </div>
    {history.length > 0 && <HistoryTable heading="Recent recorded executions" records={history.slice(-4).reverse()} />}
  </>
}

function HistoryTable({ records, heading }: { records: Metrics[]; heading: string }) {
  return <Card><h2>{heading}</h2><div className="table-wrap"><table>
    <thead><tr><th>Run</th><th>Status</th><th>Complexity</th><th>Latency</th><th>Calls</th><th>Reported tokens</th><th>Estimated cost</th></tr></thead>
    <tbody>{records.map((row) => <tr key={row.run_id}>
      <td><code title={row.run_id}>{row.run_id.slice(0, 8)}</code></td><td>{row.success ? 'Answer returned' : 'Failed'}</td>
      <td>{row.complexity_category || '—'}</td><td>{milliseconds(row.total_latency_ms)}</td>
      <td>{row.attempted_model_calls}</td><td>{number(row.reported_usage?.total_tokens)}</td><td>{cost(row.estimated_cost_usd)}</td>
    </tr>)}</tbody>
  </table></div></Card>
}

export function Analytics({ history, error }: { history: Metrics[]; error: string | null }) {
  const measured = history.filter((item) => item.reported_usage?.total_tokens != null)
  const total = measured.reduce((sum, item) => sum + (item.reported_usage?.total_tokens ?? 0), 0)
  const data = history.map((item, index) => ({ run: index + 1, latency: item.total_latency_ms, tokens: item.reported_usage?.total_tokens }))
  return <><PageHeader title="Analytics" description="Measured local executions and provider-reported usage." />
    {error && <div role="alert" className="notice danger">{error}</div>}
    {history.length === 0 ? <Empty title="No execution history">Run a prompt to collect latency, model calls, and reported token usage.</Empty> :
      <><div className="grid four">
        <Stat title="Recorded runs" value={history.length} tone="lime" />
        <Stat title="Average latency" value={milliseconds(history.reduce((a, b) => a + b.total_latency_ms, 0) / history.length)} tone="lavender" />
        <Stat title="Reported tokens" value={measured.length ? number(total) : '—'} detail={`${measured.length}/${history.length} runs reported totals`} tone="sky" />
        <Stat title="Escalations" value={history.reduce((sum, item) => sum + item.escalation_count, 0)} tone="coral" />
      </div><div className="grid two">{(['latency', 'tokens'] as const).map((key) => <Card key={key}>
        <h2>{key === 'latency' ? 'Latency by execution' : 'Reported tokens by execution'}</h2>
        {key === 'tokens' && measured.length === 0 ? <p>No provider token totals were recorded.</p> : <div className="chart tall">
          <ResponsiveContainer width="100%" height="100%"><LineChart data={data}>
            <CartesianGrid stroke="#ddd7c9" strokeDasharray="4 4" /><XAxis dataKey="run" /><YAxis width={56} />
            <Tooltip formatter={(value) => key === 'latency' ? milliseconds(Number(value)) : number(Number(value))} />
            <Line dataKey={key} stroke={key === 'latency' ? '#542ea4' : '#126044'} strokeWidth={3} isAnimationActive={false} />
          </LineChart></ResponsiveContainer></div>}
      </Card>)}</div><HistoryTable records={[...history].reverse()} heading="Execution history" /></>}
  </>
}

export function Benchmarks({ benchmark, error }: { benchmark: Benchmark | null; error: string | null }) {
  const [selected, setSelected] = useState('')
  const id = benchmark && (selected || Object.keys(benchmark.prompts)[0])
  return <><PageHeader title="Benchmark" description="Fixed and adaptive pipelines evaluated on identical prompts."
    action={benchmark && <a className="button" href="/api/benchmark.csv"><Download size={17} /> Download CSV</a>} />
    {!benchmark ? <div role={error ? 'alert' : 'status'} className="notice">{error || 'Loading published evidence…'}</div> : <>
      <div className="grid two">
        <Card tone="lavender"><h2>Fixed inference</h2><p>One direct request to the configured Advanced role.</p></Card>
        <Card tone="lime"><h2>Adaptive inference</h2><p>The validated plan can select local tools, different model roles, and verification.</p></Card>
      </div>
      <Card><div className="card-heading"><h2>{benchmark.summary.completed_prompt_pairs}/{benchmark.summary.planned_prompt_pairs} completed pairs</h2>
        <span className="pill">Published evidence</span></div>
        <div className="table-wrap"><table><thead><tr><th>Pipeline</th><th>Mean</th><th>Median</th><th>Reported tokens</th>
          <th>Model calls</th><th>Objective checks</th><th>Cost</th></tr></thead><tbody>
          {(['fixed', 'adaptive'] as const).map((mode) => {
            const item = benchmark.summary.pipeline[mode]
            return <tr key={mode}><th>{mode}</th><td>{milliseconds(item.average_latency_ms)}</td><td>{milliseconds(item.median_latency_ms)}</td>
              <td>{number(item.reported_tokens)}</td><td>{item.model_calls}</td><td>{item.objective_passed}/{item.objective_evaluated}</td>
              <td>{cost(item.estimated_cost_usd)}</td></tr>
          })}
        </tbody></table></div>
        <p className="muted">Token totals above include all attempts. The matched-pair reduction of {percentage(benchmark.summary.tokens.reduction_percent)} covers {benchmark.summary.tokens.pairs} pairs with complete usage. Fixed had no local document access.</p>
      </Card>
      <div className="grid two"><Card><h2>Mean latency</h2><ComparisonBars benchmark={benchmark} /></Card>
        <Card><h2>Reported tokens</h2><ComparisonBars benchmark={benchmark} metric="reported_tokens" /></Card></div>
      <Card><div className="card-heading"><h2>Response review</h2>
        <label>Prompt <select value={id || ''} onChange={(event) => setSelected(event.target.value)}>
          {Object.keys(benchmark.prompts).map((key) => <option key={key} value={key}>{key.replaceAll('_', ' ')}</option>)}
        </select></label></div>
        {id && <p>{benchmark.prompts[id]}</p>}
        <div className="grid two">{(['fixed', 'adaptive'] as const).map((mode) => {
          const attempts = benchmark.attempts.filter((item) => item.prompt_id === id && item.mode === mode)
          const result = attempts.at(-1)
          return <div className="comparison-pane" key={mode}><h3>{mode}</h3>{result ? <>
            <div className="pill">{result.correctness === 'indeterminate' ? 'Human review' : `Objective: ${result.correctness}`}</div>
            <p className="mono">{result.path.map((kind) => nodeLabels[kind]).join(' → ')}</p>
            <p className="mono">{result.model_ids.join(', ')}</p>
            {attempts.flatMap((attempt) => attempt.errors.map((error) => <p className="notice danger" key={`${attempt.attempt}-${error}`}>{error}</p>))}
            {result.answer && <Answer text={result.answer} />}
          </> : <p>No recorded answer.</p>}</div>
        })}</div>
      </Card>
    </>}</>
}

export function Arena() {
  return <><PageHeader title="Inference Arena" description="A workspace for inspecting fixed and adaptive executions side by side." />
    <div className="grid two"><Card tone="lavender"><ArrowDownRight size={30} /><h2>Fixed pipeline</h2><p>Direct Advanced model execution.</p></Card>
      <Card tone="lime"><GitBranch size={30} /><h2>Adaptive pipeline</h2><p>Plan-driven model and tool execution.</p></Card></div>
    <Empty title="Live comparison is planned" action={<Jump to="benchmark" accent>Explore published comparisons</Jump>}>
      The Arena foundation is ready for the next implementation phase. Recorded Gemini responses and measured comparisons are available in Benchmark.
    </Empty>
  </>
}
