import { ArrowUpRight, AudioLines, BrainCircuit, CircleDot, FlaskConical, GitFork, Layers3, RadioTower, Route, Waypoints } from 'lucide-react'
import { motion, useReducedMotion } from 'framer-motion'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { ReactNode } from 'react'
import type { SystemStatus } from '../services/api'

export type Tone = 'white' | 'lime' | 'lavender' | 'coral' | 'sky'

export function PageHeader({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{action}</div>
}

export function Card({ children, className = '', tone = 'white' }: { children: ReactNode; className?: string; tone?: Tone }) {
  return <section className={`card tone-${tone} ${className}`}>{children}</section>
}

export function Stat({ title, value, detail, tone = 'white', icon }: {
  title: string; value: ReactNode; detail?: string; tone?: Tone; icon?: ReactNode
}) {
  const reduced = useReducedMotion()
  return <Card className="stat" tone={tone}>
    <div className="stat-label">{title}{icon}</div>
    <motion.strong initial={reduced ? false : { y: 6, opacity: 0 }} animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 0.25 }}>{value}</motion.strong>
    {detail && <small>{detail}</small>}
  </Card>
}

export function Empty({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return <Card className="empty">
    <Route aria-hidden size={32} /><h2>{title}</h2><p>{children}</p>{action}
  </Card>
}

export function Answer({ text }: { text: string }) {
  return <div className="answer">
    <Markdown remarkPlugins={[remarkGfm]} skipHtml disallowedElements={['img']}
      components={{ a: ({ children, href }) => <a href={href} target="_blank" rel="noreferrer">{children}</a> }}>
      {text}
    </Markdown>
  </div>
}

export function ModelList({ system, published }: { system: SystemStatus | null; published?: Record<string, string> }) {
  return <div className="model-list">{(['fast', 'advanced', 'verifier'] as const).map((role, index) =>
    <div className="model-row" key={role}>
      <span className={`icon-tile tone-${(['lime', 'lavender', 'sky'] as const)[index]}`}>
        {index === 0 ? <RadioTower size={17} /> : index === 1 ? <Layers3 size={17} /> : <CircleDot size={17} />}
      </span>
      <div><b>{role}</b><code>{published?.[role] ?? (system
        ? system.models[role] || (system.credentials_configured ? 'Auto-discovery on run' : 'Unavailable')
        : 'Waiting for API')}</code></div>
    </div>
  )}</div>
}

export function RouteArt() {
  return <svg viewBox="0 0 530 340" className="route-art" role="img" aria-label="Abstract branching route">
    <defs>
      <pattern id="route-dots" width="21" height="21" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="1.25" fill="#181818" opacity=".19"/></pattern>
    </defs>
    <rect width="530" height="340" fill="url(#route-dots)" />
    <circle cx="302" cy="167" r="121" fill="#B9A2F5" stroke="#181818" strokeWidth="2.5"/>
    <circle cx="302" cy="167" r="98" fill="none" stroke="#181818" strokeDasharray="5 8" strokeWidth="1.7"/>
    <path d="M70 174h111m132 0h146M299 144V83m0 128v57" fill="none" stroke="#181818" strokeWidth="12" strokeLinecap="round"/>
    <path d="M70 174h111m132 0h146M299 144V83m0 128v57" fill="none" stroke="#F8F5EB" strokeWidth="5" strokeLinecap="round"/>
    <rect x="53" y="146" width="52" height="52" rx="11" fill="#A7D8FF" stroke="#181818" strokeWidth="3" transform="rotate(-12 79 172)"/>
    <path d="M69 172h20m-8-8 8 8-8 8" stroke="#181818" strokeWidth="3" fill="none" strokeLinecap="round"/>
    <rect x="181" y="127" width="147" height="99" rx="19" fill="#181818"/>
    <rect x="174" y="120" width="147" height="99" rx="18" fill="#D4F76A" stroke="#181818" strokeWidth="3"/>
    <path d="M247 142c17 14 25 18 25 30a25 25 0 0 1-50 0c0-12 10-19 25-30Z" fill="#F8F5EB" stroke="#181818" strokeWidth="3"/>
    <path d="M247 159v22m-7-7 7 7 8-7" fill="none" stroke="#181818" strokeWidth="3" strokeLinecap="round"/>
    <rect x="276" y="51" width="46" height="43" rx="10" fill="#FF9278" stroke="#181818" strokeWidth="3"/>
    <path d="M289 72h20m-10-10v20" stroke="#181818" strokeWidth="3" strokeLinecap="round"/>
    <rect x="276" y="256" width="47" height="46" rx="10" fill="#A7D8FF" stroke="#181818" strokeWidth="3"/>
    <path d="m288 279 8 8 15-17" stroke="#181818" strokeWidth="3" fill="none" strokeLinecap="round"/>
    <rect x="424" y="143" width="69" height="57" rx="12" fill="#FFFFFF" stroke="#181818" strokeWidth="3" transform="rotate(8 458 171)"/>
    <circle cx="446" cy="171" r="4" fill="#181818"/><circle cx="457" cy="171" r="4" fill="#181818"/><circle cx="468" cy="171" r="4" fill="#181818"/>
    <path d="M420 70v22m-11-11h22M135 249v18m-9-9h18M413 256l14 14m0-14-14 14" stroke="#181818" strokeWidth="3" strokeLinecap="round"/>
  </svg>
}

export const navigation = [
  { path: 'overview', title: 'Overview', icon: Layers3 },
  { path: 'playground', title: 'Playground', icon: AudioLines },
  { path: 'graph', title: 'Execution Graph', icon: GitFork },
  { path: 'arena', title: 'Inference Arena', icon: FlaskConical },
  { path: 'analytics', title: 'Analytics', icon: BrainCircuit },
  { path: 'benchmark', title: 'Benchmark', icon: Waypoints },
] as const
export type Page = typeof navigation[number]['path']

export function Jump({ to, children, accent = false }: { to: Page; children: ReactNode; accent?: boolean }) {
  return <a className={`button ${accent ? 'button-accent' : ''}`} href={`#${to}`}>{children}<ArrowUpRight size={17} /></a>
}
