import { Jump } from './ui'

export function QuotaNotice() {
  return <aside className="notice quota-notice" role="status">
    <b>Gemini usage limit reached</b>
    <p>Preview a route or inspect a recorded run while live inference is unavailable.</p>
    <div className="quota-links">
      <Jump to="playground">Preview Route</Jump>
      <a className="button" href="#replay">Recorded Replay</a>
      <Jump to="benchmark">Published Benchmark</Jump>
      <a className="button" href="#recorded-arena">Recorded Arena</a>
    </div>
  </aside>
}
