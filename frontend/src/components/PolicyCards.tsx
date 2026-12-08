import { Coins, Scale, ShieldCheck, Zap } from 'lucide-react'
import type { PolicyName, RoutingPolicy } from '../services/api'

const identity = {
  speed: ['lime', Zap], balanced: ['lavender', Scale], quality: ['sky', ShieldCheck], budget: ['coral', Coins],
} as const

export function PolicyCards({ policies, selected, onSelect, disabled }: {
  policies: RoutingPolicy[]; selected: PolicyName; onSelect: (name: PolicyName) => void; disabled: boolean
}) {
  return <fieldset className="policy-field" disabled={disabled}>
    <legend>Routing strategy</legend>
    <div className="policy-grid">{policies.map((policy) => {
      const [tone, Icon] = identity[policy.name]
      return <label className={`policy-card tone-${tone} ${selected === policy.name ? 'policy-selected' : ''}`} key={policy.name}>
        <span><Icon size={17} /><b>{policy.label}</b><input type="radio" name="strategy" value={policy.name}
          checked={selected === policy.name} onChange={() => onSelect(policy.name)} /></span>
        <small>{policy.priority}</small>
        <code>{policy.limits.max_model_calls} model {policy.limits.max_model_calls === 1 ? 'call' : 'calls'} · {policy.limits.confidence_threshold.toFixed(2)} threshold</code>
        <small>Verification: {policy.verification}</small><small>Escalation: {policy.escalation}</small>
      </label>
    })}</div>
  </fieldset>
}
