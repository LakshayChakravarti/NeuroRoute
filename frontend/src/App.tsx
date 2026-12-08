import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { ArrowUpRight, Menu, Route, X } from 'lucide-react'
import { motion, useReducedMotion } from 'framer-motion'
import { navigation } from './components/ui'
import type { Page } from './components/ui'
import { Analytics, Benchmarks, Overview } from './pages/Observability'
import { Arena } from './pages/Arena'
import { Playground } from './pages/Playground'
import type { PlaygroundState } from './pages/Playground'
import { api, streamRun } from './services/api'
import type { Benchmark, Metrics, PolicyName, RoutePreview, RoutingPolicy, SystemStatus } from './services/api'

const Graph = lazy(() => import('./pages/Graph').then((module) => ({ default: module.Graph })))

function currentRoute() {
  return window.location.hash.slice(1) || window.location.pathname.slice(1)
}

export function App() {
  const [route, setRoute] = useState(currentRoute)
  const page: Page = route === 'replay' || route === 'route-preview' ? 'graph' : route === 'recorded-arena' ? 'arena'
    : navigation.find(({ path }) => path === route)?.path || 'overview'
  const [preview, setPreview] = useState<RoutePreview | null>(null)
  const [previewPending, setPreviewPending] = useState(false)
  const [previewError, setPreviewError] = useState<string | null>(null)
  const [mobileNav, setMobileNav] = useState(false)
  const [system, setSystem] = useState<SystemStatus | null>(null)
  const [benchmark, setBenchmark] = useState<Benchmark | null>(null)
  const [history, setHistory] = useState<Metrics[]>([])
  const [connected, setConnected] = useState<boolean | null>(null)
  const [benchmarkError, setBenchmarkError] = useState<string | null>(null)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [policies, setPolicies] = useState<RoutingPolicy[]>([])
  const activeRun = useRef<AbortController | null>(null)
  const [state, setState] = useState<PlaygroundState>({
    prompt: '', threshold: 0.7, policy: 'balanced', pending: false, error: null, result: null,
    events: [], started: null, submittedPrompt: '',
  })
  const reduced = useReducedMotion()

  useEffect(() => {
    const navigate = () => {
      setRoute(currentRoute())
      setMobileNav(false)
      window.scrollTo({ top: 0 })
    }
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])

  useEffect(() => {
    let active = true
    void api.system().then((data) => { if (active) { setSystem(data); setConnected(true) } })
      .catch(() => { if (active) setConnected(false) })
    void api.benchmark().then((data) => { if (active) setBenchmark(data) })
      .catch(() => { if (active) setBenchmarkError('Published evidence could not be loaded. Check the local API.') })
    void api.history().then((data) => { if (active) setHistory(data) })
      .catch(() => { if (active) setHistoryError('Execution history could not be loaded.') })
    void api.policies().then((data) => { if (active) setPolicies(data) }).catch(() => {})
    return () => { active = false; activeRun.current?.abort() }
  }, [])

  function selectPolicy(name: PolicyName) {
    const policy = policies.find((item) => item.name === name)
    if (policy) setState((old) => ({ ...old, policy: name, threshold: policy.limits.confidence_threshold }))
  }

  async function previewRoute() {
    if (previewPending || !state.prompt.trim()) return
    setPreviewPending(true)
    setPreviewError(null)
    setPreview(null)
    try {
      setPreview(await api.preview(state.prompt.trim(), state.policy, state.threshold))
    } catch (error) {
      setPreviewError(error instanceof Error ? error.message : 'The route preview failed.')
    } finally {
      setPreviewPending(false)
    }
  }

  async function runInference() {
    if (activeRun.current || !system?.live_enabled || !state.prompt.trim()) return
    const controller = new AbortController()
    activeRun.current = controller
    const prompt = state.prompt.trim()
    setState((previous) => ({
      ...previous, pending: true, error: null, events: [], started: Date.now(), result: null, submittedPrompt: prompt,
    }))
    try {
      const final = await streamRun('inference', prompt, state.policy, state.threshold, controller.signal, (event) =>
        setState((previous) => ({ ...previous, events: [...previous.events, event] })))
      const data = final.data.result
      if (!data) throw new Error(final.data.error || 'The execution did not return a result.')
      setState((previous) => ({ ...previous, result: data, pending: false }))
      setHistory((previous) => [...previous.filter((row) => row.run_id !== data.metrics.run_id), data.metrics].slice(-100))
    } catch (error) {
      if (!controller.signal.aborted) setState((previous) => ({ ...previous, pending: false,
        error: error instanceof Error ? error.message : 'The local inference request failed.' }))
    } finally {
      activeRun.current = null
    }
  }

  const status = connected === null ? 'Connecting' : !connected ? 'API offline' : system?.live_enabled ? 'Live inference' :
    system?.credentials_configured ? 'Read-only mode' : 'Gemini key missing'
  const current = navigation.find((item) => item.path === page)!
  return <div className="app-shell">
    <a className="skip" href="#main-content" onClick={(event) => {
      event.preventDefault()
      document.getElementById('main-content')?.focus()
    }}>Skip to content</a>
    <aside className={`sidebar ${mobileNav ? 'is-open' : ''}`}>
      <a className="brand" href="#overview" onClick={() => setMobileNav(false)}>
        <span className="brand-icon"><Route size={23} strokeWidth={2.5} /></span>
        <span>NeuroRoute<small>Inference workspace</small></span>
      </a>
      <nav aria-label="Workspace">{navigation.map(({ path, title, icon: Icon }) =>
        <a href={`#${path}`} key={path} aria-current={path === page ? 'page' : undefined} onClick={() => setMobileNav(false)}>
          <Icon size={19} /><span>{title}</span>{path === page && <ArrowUpRight className="nav-arrow" size={15} />}
        </a>)}</nav>
      <div className="side-footer"><span className="status-dot" data-state={system?.live_enabled ? 'live' : connected === false ? 'offline' : 'idle'} />{status}</div>
    </aside>
    <div className="main-shell">
      <header className="topbar">
        <button className="menu-button" type="button" onClick={() => setMobileNav((open) => !open)}
          aria-expanded={mobileNav} aria-label={mobileNav ? 'Close menu' : 'Open menu'}>{mobileNav ? <X size={21} /> : <Menu size={21} />}</button>
        <span className="breadcrumb">Workspace <span>/</span> <b>{current.title}</b></span>
        <span role="status" className="top-status"><span className="status-dot"
          data-state={system?.live_enabled ? 'live' : connected === false ? 'offline' : 'idle'} />{status}</span>
      </header>
      <main id="main-content" tabIndex={-1}>
        <motion.div className="page" key={page} initial={reduced ? false : { opacity: 0, y: 7 }}
          animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
          {page === 'overview' && <Overview system={system} benchmark={benchmark} history={history} benchmarkError={benchmarkError} />}
          {page === 'playground' && <Playground system={system} state={state} policies={policies} setPolicy={selectPolicy}
            setPrompt={(prompt) => setState((old) => ({ ...old, prompt }))}
            setThreshold={(threshold) => setState((old) => ({ ...old, threshold }))}
            onRun={runInference} onPreview={previewRoute} preview={preview} previewPending={previewPending} previewError={previewError} />}
          {page === 'graph' && <Suspense fallback={<p role="status">Loading execution graph…</p>}>
            <Graph result={state.result} events={state.events} prompt={state.submittedPrompt} pending={state.pending}
              preview={preview} mode={route === 'replay' || route === 'route-preview' ? route : 'graph'} />
          </Suspense>}
          {page === 'arena' && <Arena system={system} benchmark={benchmark} policies={policies} playgroundPending={state.pending}
            recordedOnly={route === 'recorded-arena'} />}
          {page === 'analytics' && <Analytics history={history} error={historyError} />}
          {page === 'benchmark' && <Benchmarks benchmark={benchmark} error={benchmarkError} />}
        </motion.div>
      </main>
    </div>
  </div>
}
