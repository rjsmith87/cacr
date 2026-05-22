import { useState, useEffect, useRef, useCallback } from 'react'

// ── Geometry (SVG coordinate space, fixed 1000 x 420) ─────────────────
// Top lane y=150: Task -> Complexity -> Confidence -> Cost model (diamond)
//   -> [green branch] -> Model call -> Result
// Bottom lane y=320: Cascade cost -> Routing decision (the low-confidence
//   branch out of the cost-model diamond, rejoining at Model call).
const NODES = [
  { id: 'task', n: 1, title: 'Task arrives', caption: 'Code snippet submitted',
    cx: 78, cy: 150, shape: 'rect',
    detail: 'A code snippet — or a natural-language question — is submitted to the router. Nothing has been sent to a model yet.' },
  { id: 'complexity', n: 2, title: 'Complexity', caption: 'Static analysis: easy / medium / hard',
    cx: 246, cy: 150, shape: 'rect',
    detail: 'router/complexity.py runs static analysis to tag the task easy, medium or hard before any model is called — a free, deterministic signal.' },
  { id: 'confidence', n: 3, title: 'Confidence', caption: 'Answer + confidence score',
    cx: 420, cy: 150, shape: 'rect',
    detail: 'The chosen model returns an answer plus a self-reported confidence score (1-10). Self-reported confidence is uncalibrated; logprob-based confidence is the planned upgrade.' },
  { id: 'cost', n: 4, title: 'Cost model', caption: 'What does being wrong cost?',
    cx: 590, cy: 150, shape: 'diamond',
    detail: 'The thesis. Instead of "is this model cheap?", CACR asks "what does a wrong answer cost here?" High confidence -> accept the cheap answer. Low confidence -> price the retry risk before deciding. Honest note: in the current pilot data Gemini Flash Lite clears the quality floor on every task, so this branch rarely fires yet — the live router almost always takes the cheap path. See the Cost of Being Wrong tab.' },
  { id: 'cascade', n: 5, title: 'Cascade cost', caption: 'retry x P(fail) x depth',
    cx: 505, cy: 320, shape: 'rect',
    detail: 'On the low-confidence branch: expected retry cost = retry_cost x P(failure) x pipeline_depth. P(failure) comes from the benchmark; pipeline_depth is how many downstream steps a wrong answer would poison.' },
  { id: 'routing', n: 6, title: 'Routing', caption: 'Escalate or stay cheap?',
    cx: 695, cy: 320, shape: 'rect',
    detail: 'If the expected retry cost exceeds the frontier-model premium, escalate now — cheaper to go big than to risk the re-run. Otherwise try the cheap model: the retry risk is acceptable.' },
  { id: 'model', n: 7, title: 'Model call', caption: 'Chosen model runs',
    cx: 778, cy: 150, shape: 'rect',
    detail: 'The selected model is called. Its cost and latency are recorded for the cost model to learn from.' },
  { id: 'result', n: 8, title: 'Result', caption: 'Answer, cost, correctness',
    cx: 928, cy: 150, shape: 'rect',
    detail: 'The answer is returned with its cost and — when a gold label exists — whether it was correct.' },
]

// Particle paths (offset-path d-strings) through node centres.
const GREEN_D = 'M78,150 L246,150 L420,150 L590,150 L778,150 L928,150'
const CASCADE_D = 'M78,150 L246,150 L420,150 L590,150 L505,320 L695,320 L778,150 L928,150'
// Durations tuned so dots move at ~constant speed on both paths (1x).
const DUR = { green: 7.0, amber: 10.1, red: 10.1 }

const KINDS = {
  green: { color: '#34d399', stat: 'cheap', d: GREEN_D },
  amber: { color: '#fbbf24', stat: 'frontier', d: CASCADE_D },
  red: { color: '#f87171', stat: 'cascade', d: CASCADE_D },
}

// Outcome split — illustrative, the *designed* mix, not measured traffic.
function pickKind() {
  const r = Math.random()
  if (r < 0.75) return 'green'
  if (r < 0.90) return 'amber'
  return 'red'
}

function nodeOf(id) {
  return NODES.find(n => n.id === id)
}

// ── One pipeline node ─────────────────────────────────────────────────
function NodeShape({ node, selected, onClick }) {
  const { cx, cy, shape } = node
  const stroke = selected ? '#2dd4bf' : '#475569'
  if (shape === 'diamond') {
    const r = 66
    return (
      <g onClick={onClick} style={{ cursor: 'pointer' }}>
        <polygon
          points={`${cx},${cy - r} ${cx + r},${cy} ${cx},${cy + r} ${cx - r},${cy}`}
          fill="#0f2e2b" stroke={selected ? '#2dd4bf' : '#14b8a6'}
          strokeWidth={selected ? 3 : 2.5}
        />
        <text x={cx} y={cy - 6} textAnchor="middle" fill="#5eead4"
          fontSize="13" fontWeight="700">Cost</text>
        <text x={cx} y={cy + 11} textAnchor="middle" fill="#5eead4"
          fontSize="13" fontWeight="700">model</text>
        <text x={cx} y={cy + 26} textAnchor="middle" fill="#99f6e4" fontSize="9">
          the thesis
        </text>
      </g>
    )
  }
  const w = 128, h = 54
  return (
    <g onClick={onClick} style={{ cursor: 'pointer' }}>
      <rect x={cx - w / 2} y={cy - h / 2} width={w} height={h} rx={11}
        fill="#1e293b" stroke={stroke} strokeWidth={selected ? 2.5 : 1.5} />
      <text x={cx} y={cy - 3} textAnchor="middle" fill="#e2e8f0"
        fontSize="13" fontWeight="600">{node.title}</text>
      <text x={cx} y={cy + 14} textAnchor="middle" fill="#64748b" fontSize="9">
        step {node.n}
      </text>
    </g>
  )
}

export default function HowItWorks() {
  // speed: 1 | 2 | 0 (paused)
  const [speed, setSpeed] = useState(1)
  const [particles, setParticles] = useState([])  // {id, kind, dur}
  const [stats, setStats] = useState({ cheap: 0, frontier: 0, cascade: 0 })
  const [selected, setSelected] = useState('cost')
  const idRef = useRef(0)

  // Continuous spawn — interval scales with speed; paused at speed 0.
  useEffect(() => {
    if (speed === 0) return
    const tick = () => {
      const kind = pickKind()
      idRef.current += 1
      const id = idRef.current
      setParticles(p => [...p.slice(-40), { id, kind, dur: DUR[kind] / speed }])
    }
    tick()
    const iv = setInterval(tick, 620 / speed)
    return () => clearInterval(iv)
  }, [speed])

  const onParticleEnd = useCallback((id, kind) => {
    setParticles(p => p.filter(x => x.id !== id))
    setStats(s => {
      const key = KINDS[kind].stat
      return { ...s, [key]: s[key] + 1 }
    })
  }, [])

  const selNode = nodeOf(selected)

  return (
    <div>
      <div className="mb-5">
        <div className="flex items-center gap-2 text-xs uppercase tracking-wider text-teal-700 font-semibold mb-2">
          <span className="inline-block w-1.5 h-1.5 rounded-full bg-teal-500" />
          The routing pipeline
        </div>
        <h2 className="text-3xl font-bold text-slate-900 tracking-tight">How It Works</h2>
        <p className="text-slate-600 mt-2 max-w-3xl leading-relaxed">
          A request flows left to right through CACR's router. The decision diamond is
          the thesis: route on the <em>cost of being wrong</em>, not the sticker price.
          Click any stage for detail.
        </p>
        <p className="text-xs text-slate-500 mt-2 max-w-3xl leading-relaxed">
          Illustrative — this is the flow CACR is <em>designed</em> to run. The dot mix
          (~75% cheap / 15% frontier / 10% cascade) is the intended outcome split, not
          measured traffic; in current pilot data the router almost always takes the
          cheap path.
        </p>
      </div>

      {/* ── Diagram ───────────────────────────────────────────────── */}
      <div className="bg-slate-900 rounded-xl border border-slate-800 shadow-sm overflow-x-auto">
        <style>{`
          @keyframes cacr-flow { from { offset-distance: 0%; } to { offset-distance: 100%; } }
          .cacr-particle {
            position: absolute; top: 0; left: 0; width: 13px; height: 13px;
            border-radius: 50%; offset-rotate: 0deg; offset-anchor: 50% 50%;
            animation-name: cacr-flow; animation-timing-function: linear;
            animation-iteration-count: 1; animation-fill-mode: forwards;
          }
        `}</style>
        <div className="relative mx-auto" style={{ width: 1000, height: 420 }}>
          <svg width={1000} height={420} viewBox="0 0 1000 420">
            <defs>
              <filter id="cacr-glow" x="-60%" y="-60%" width="220%" height="220%">
                <feGaussianBlur stdDeviation="3.2" result="b" />
                <feMerge>
                  <feMergeNode in="b" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>

            {/* Connection lines — glowing circuit traces */}
            <g fill="none" filter="url(#cacr-glow)" strokeLinecap="round">
              <path d="M78,150 L590,150" stroke="#0d9488" strokeWidth="2.5" />
              <path d="M590,150 L778,150" stroke="#10b981" strokeWidth="2.5" />
              <path d="M590,150 L505,320 L695,320 L778,150" stroke="#d97706" strokeWidth="2.5" />
              <path d="M778,150 L928,150" stroke="#0d9488" strokeWidth="2.5" />
            </g>
            {/* Branch labels */}
            <text x={648} y={138} fill="#34d399" fontSize="10" fontWeight="600">
              high confidence
            </text>
            <text x={600} y={250} fill="#fbbf24" fontSize="10" fontWeight="600"
              transform="rotate(63 600 250)">low confidence</text>

            {/* Nodes */}
            {NODES.map(node => (
              <g key={node.id}>
                <NodeShape node={node} selected={selected === node.id}
                  onClick={() => setSelected(node.id)} />
                {node.shape === 'rect' && (
                  <text x={node.cx} y={node.cy + 42} textAnchor="middle"
                    fill="#94a3b8" fontSize="10">{node.caption}</text>
                )}
              </g>
            ))}
            <text x={590} y={252} textAnchor="middle" fill="#94a3b8" fontSize="10">
              {nodeOf('cost').caption}
            </text>
          </svg>

          {/* Flowing particles */}
          {particles.map(p => (
            <div
              key={p.id}
              className="cacr-particle"
              onAnimationEnd={() => onParticleEnd(p.id, p.kind)}
              style={{
                offsetPath: `path('${KINDS[p.kind].d}')`,
                animationDuration: `${p.dur}s`,
                animationPlayState: speed === 0 ? 'paused' : 'running',
                background: KINDS[p.kind].color,
                boxShadow: `0 0 9px 2px ${KINDS[p.kind].color}`,
              }}
            />
          ))}
        </div>
      </div>

      {/* ── Controls ──────────────────────────────────────────────── */}
      <div className="flex flex-wrap items-center gap-3 mt-4">
        <span className="text-xs uppercase tracking-wider text-slate-500 font-semibold">Speed</span>
        {[{ v: 1, l: '1x' }, { v: 2, l: '2x' }, { v: 0, l: 'Pause' }].map(o => (
          <button
            key={o.l}
            type="button"
            onClick={() => setSpeed(o.v)}
            className={`px-3 py-1.5 rounded-lg text-sm font-semibold transition-colors ${
              speed === o.v
                ? 'bg-teal-600 text-white'
                : 'bg-white text-slate-600 border border-slate-300 hover:border-teal-400'
            }`}
          >
            {o.l}
          </button>
        ))}
        <div className="flex items-center gap-4 ml-auto text-xs">
          <Legend color="#34d399" label="cheap model" />
          <Legend color="#fbbf24" label="routed to frontier" />
          <Legend color="#f87171" label="cascade failure caught" />
        </div>
      </div>

      {/* ── Live stats ────────────────────────────────────────────── */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-4">
        <StatCard label="Requests routed cheap" value={stats.cheap} color="text-emerald-600" />
        <StatCard label="Routed to frontier" value={stats.frontier} color="text-amber-600" />
        <StatCard label="Cascade failures caught" value={stats.cascade} color="text-red-600" />
      </div>
      <p className="text-xs text-slate-500 mt-2">
        Counts the animated dots above as they finish — an illustration of the designed
        outcome split, not live traffic telemetry.
      </p>

      {/* ── Node detail ───────────────────────────────────────────── */}
      {selNode && (
        <div className="mt-5 bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="flex items-center gap-2 mb-1.5">
            <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-teal-600 text-white text-xs font-bold">
              {selNode.n}
            </span>
            <h3 className="text-lg font-bold text-slate-900">{selNode.title}</h3>
            <span className="text-sm text-slate-500">— {selNode.caption}</span>
          </div>
          <p className="text-sm text-slate-600 leading-relaxed">{selNode.detail}</p>
        </div>
      )}
    </div>
  )
}

function Legend({ color, label }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-slate-500">
      <span className="inline-block w-2.5 h-2.5 rounded-full" style={{ background: color }} />
      {label}
    </span>
  )
}

function StatCard({ label, value, color }) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl px-5 py-4 shadow-sm">
      <div className="text-xs uppercase tracking-wider text-slate-500 font-semibold">{label}</div>
      <div className={`text-3xl font-mono font-bold mt-1 tabular-nums ${color}`}>{value}</div>
    </div>
  )
}
