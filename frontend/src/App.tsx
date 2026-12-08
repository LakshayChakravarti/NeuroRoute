import { lazy, Suspense, useEffect, useState } from 'react'
import { ArrowUpRight, Menu, Route, X } from 'lucide-react'
import { motion, useReducedMotion } from 'framer-motion'
import { navigation } from './components/ui'
import type { Page } from './components/ui'
import { Analytics, Arena, Benchmarks, Overview } from './pages/Observability'
import { Playground } from './pages/Playground'
import type { PlaygroundState } from './pages/Playground'
import { api } from './services/api'
import type { Benchmark, Metrics, SystemStatus } from './services/api'

const Graph = lazy(() => import('./pages/Graph').then((module) => ({ default: module.Graph })))

function currentPage(): Page {
  return navigation.find(({ path }) => `#${path}` === window.location.hash)?.path || 'overview'
}

export function App() {
  const [page, setPage] = useState(currentPage)
  const [mobileNav, setMobileNav] = useState(false)
  const [system, setSystem] = useState<SystemStatus | null>(null)
  const [benchmark, setBenchmark] = useState<Benchmark | null>(null)
  const [history, setHistory] = useState<Metrics[]>([])
  const [connected, setConnected] = useState<boolean | null>(null)
  const [benchmarkError, setBenchmarkError] = useState<string | null>(null)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [state, setState] = useState<PlaygroundState>({ prompt: '', threshold: 0.7, pending: false, error: null, result: null })
  const reduced = useReducedMotion()

  useEffect(() => {
    const navigate = () => {
      setPage(currentPage())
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
    return () => { active = false }
  }, [])

  async function runInference() {
    if (state.pending || !system?.live_enabled || !state.prompt.trim()) return
    setState((previous) => ({ ...previous, pending: true, error: null }))
    try {
      const data = await api.run(state.prompt, state.threshold)
      setState((previous) => ({ ...previous, result: data, pending: false }))
      setHistory((previous) => [...previous.filter((row) => row.run_id !== data.metrics.run_id), data.metrics].slice(-100))
    } catch (error) {
      setState((previous) => ({ ...previous, pending: false,
        error: error instanceof Error ? error.message : 'The local inference request failed.' }))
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
          {page === 'playground' && <Playground system={system} state={state}
            setPrompt={(prompt) => setState((old) => ({ ...old, prompt }))}
            setThreshold={(threshold) => setState((old) => ({ ...old, threshold }))}
            onRun={runInference} />}
          {page === 'graph' && <Suspense fallback={<p role="status">Loading execution graph…</p>}><Graph result={state.result} /></Suspense>}
          {page === 'arena' && <Arena />}
          {page === 'analytics' && <Analytics history={history} error={historyError} />}
          {page === 'benchmark' && <Benchmarks benchmark={benchmark} error={benchmarkError} />}
        </motion.div>
      </main>
    </div>
  </div>
}
