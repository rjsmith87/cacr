import { useState, useEffect, useRef, useCallback } from 'react'

// ── Routing pipeline nodes ────────────────────────────────────────────
// All labels use real file names, real function names, real field names
// from the codebase (router/complexity.py, router/cost_model.py, etc.).
// The data lines on each node are concrete examples — the *flow* through
// the system is what's illustrated, not a particular observed trace.
const NODES = [
  {
    id: 'task', n: 1, shape: 'rect', cx: 110, cy: 160,
    title: 'POST /api/route/run',
    lines: ['{ task_type, task,', '  escalation_threshold }', 'rate-limit 15/min/IP'],
    file: 'api/main.py', fn: 'route_run()',
    detail: 'Flask endpoint. Validates task_type ∈ {CodeReview, SecurityVuln, CodeSummarization, TextToSQL}, length-bounds the snippet, then calls route_and_run() with the payload.',
  },
  {
    id: 'complexity', n: 2, shape: 'rect', cx: 310, cy: 160,
    title: 'complexity.py',
    lines: ['cf_count, nesting_depth,', 'import_count, has_recursion', '→ easy | medium | hard'],
    file: 'router/complexity.py', fn: 'infer_complexity(code)',
    detail: 'Regex-based static analysis (not AST). Counts control-flow keywords, imports, measures indent-based nesting depth, and runs a def-name DFS for recursion. Free signal — no model called yet.',
  },
  {
    id: 'confidence', n: 3, shape: 'rect', cx: 510, cy: 160,
    title: 'SLM call',
    lines: ['model: flash-lite', 'confidence_score: 8/10', 'logprob_mean: −0.09'],
    file: 'router/cascade_router.py', fn: 'CascadeAwareRouter.run_step()',
    detail: 'Cheapest model passing the 0.70 floor is called via adapter.generate_structured(). Returns text + (for OpenAI / Gemini adapters) a logprob_mean. Self-reported confidence is parsed from a "confidence: N" line in the output.',
  },
  {
    id: 'cost', n: 4, shape: 'diamond', cx: 695, cy: 160,
    title: 'cost model',
    lines: ['E[cost] = P(fail)', '× retry_cost', '× cascade_depth'],
    file: 'router/cost_model.py', fn: 'compute_expected_cost()',
    detail: 'The thesis. If confidence is below escalation_threshold, the cost model decides: stay cheap (risk a re-run) vs. go bigger now. Honest note: in current pilot data Flash Lite clears the 0.70 floor on every task, so this branch rarely fires yet — the live router almost always takes the cheap path.',
  },
  {
    id: 'cascade', n: 5, shape: 'rect', cx: 620, cy: 345,
    title: 'cascade cost',
    lines: ['P(fail)=0.6  retry=$0.00003', 'depth=4', '→ E[retry] ≈ $0.000072'],
    file: 'router/cost_model.py', fn: 'compute_expected_cost(input, output, mean_score, …)',
    detail: 'On the low-confidence branch: P(fail) = 1 − mean_score (from the benchmark), retry_cost ≈ per-call cost of one fallback model call, cascade_depth = how many downstream steps a wrong answer poisons. The product is the expected wasted spend if we stay cheap.',
  },
  {
    id: 'routing', n: 6, shape: 'rect', cx: 830, cy: 345,
    title: 'policy.py',
    lines: ['LookupTableRouter.route()', 'if E[retry] > Δfrontier:', '   escalate'],
    file: 'router/policy.py', fn: 'LookupTableRouter.route(task)',
    detail: 'Picks the cheapest model with mean_score ≥ MIN_ACCEPTABLE_SCORE (0.70). If the expected retry risk on the cheap pick exceeds the frontier-model premium, escalate up front; otherwise stay cheap. When no model clears the floor, routes to the cheapest (paying more for a marginal score buys nothing).',
  },
  {
    id: 'model', n: 7, shape: 'rect', cx: 920, cy: 160,
    title: 'gemini-2.5-flash-lite',
    lines: ['$0.10 in / $0.40 out per MTok', 'adapter.generate_structured()'],
    file: 'models/gemini_flash_lite_adapter.py', fn: 'GeminiFlashLite.generate_structured(prompt)',
    detail: 'Live HTTPS call to the chosen provider\'s SDK. Records token counts, latency, raw output. The model shown is the typical pick in current data; the adapter abstracts the 8 supported models behind a common interface.',
  },
  {
    id: 'result', n: 8, shape: 'rect', cx: 1135, cy: 160,
    title: 'LiveRouteResponse',
    lines: ['{ score: 0.93,', '  cost_estimate: $0.0000299,', '  cascaded: false }'],
    file: 'router/live_router.py', fn: 'route_and_run() → LiveRouteResponse',
    detail: 'A dataclass with response text, model_used, cost_estimate, latency_ms, cascaded, below_threshold, plus the full trace of any escalation (initial_model, escalation_model, …). Serialised as JSON back to the caller.',
  },
]

// ── Infrastructure layer (visually secondary) ─────────────────────────
const INFRA = [
  {
    id: 'dashboard', cx: 130, cy: 560, w: 200,
    title: 'React Dashboard',
    lines: ['dashboard/ · React 19', 'Vite · Recharts · Tailwind 4', 'Render static site'],
    detail: 'The browser-facing app. Reads aggregated data from the Flask API (capability matrix, calibration scatter, per-call replay, cost matrix) and renders the views you\'re looking at. Deployed as a static site on Render with a clearCache deploy step for index.html cache busting.',
  },
  {
    id: 'flask', cx: 390, cy: 560, w: 200,
    title: 'Flask API',
    lines: ['api/main.py', 'gunicorn (gthread, 180s)', 'Render web service'],
    detail: 'Hosts the routing pipeline above plus 14 endpoints: live routing (/api/route/run, /api/cascade-compare), data reads (/api/capability-matrix, /api/calibration, /api/results/replay, …) and explanations (/api/explain with prompt-injection defences). Standard plan (2 GB) so cascade-compare doesn\'t OOM.',
  },
  {
    id: 'bq', cx: 640, cy: 560, w: 200,
    title: 'BigQuery',
    lines: ['cacr_results.benchmark_calls', 'benchmark_summaries', 'pipeline_results'],
    detail: 'GCP BigQuery dataset cacr_results. Per-call rows are streamed via results/bq_writer.py with idempotent dedup by (run_ts, task, model, example_idx). The Flask API reads aggregations to serve the dashboard; runner.py writes new benchmark runs.',
  },
  {
    id: 'apis', cx: 910, cy: 560, w: 230,
    title: 'Model APIs',
    lines: ['Anthropic · Google AI · OpenAI', 'Haiku, Opus / Flash, Flash Lite, Pro', 'GPT-5, o3, 4o-mini  +Baseten (planned)'],
    detail: 'The eight model adapters in models/ each wrap a provider\'s SDK (anthropic, google-genai, openai). Baseten is planned for self-hosted open models (Phi-3, Qwen, Llama 70B) once that pipeline is wired up; not yet implemented.',
  },
  {
    id: 'ci', cx: 1145, cy: 560, w: 160,
    title: 'GitHub Actions',
    lines: ['python-ci.yml', 'ui-tests.yml', 'pytest + Playwright'],
    detail: '.github/workflows/python-ci.yml runs pytest on push/PR to main; ui-tests.yml runs Playwright E2E on the dashboard. Plus runner.py — the batch benchmark process — writes its results to BigQuery, separate from the live request path.',
  },
]

// ── Particle paths (offset-path coords match the SVG coords above) ────
const GREEN_D = 'M110,160 L310,160 L510,160 L695,160 L920,160 L1135,160'
const CASCADE_D = 'M110,160 L310,160 L510,160 L695,160 L620,345 L830,345 L920,160 L1135,160'
const DUR = { green: 8.0, amber: 11.2, red: 11.2 }
const KINDS = {
  green: { color: '#34d399', stat: 'cheap', d: GREEN_D },
  amber: { color: '#fbbf24', stat: 'frontier', d: CASCADE_D },
  red: { color: '#f87171', stat: 'cascade', d: CASCADE_D },
}

function pickKind() {
  const r = Math.random()
  if (r < 0.75) return 'green'
  if (r < 0.90) return 'amber'
  return 'red'
}

// ── SVG building blocks ───────────────────────────────────────────────
function RoutingNode({ node, selected, onClick }) {
  const sel = selected ? '#2dd4bf' : '#64748b'
  if (node.shape === 'diamond') {
    const r = 78
    return (
      <g onClick={onClick} style={{ cursor: 'pointer' }}>
        <polygon
          points={`${node.cx},${node.cy - r} ${node.cx + r},${node.cy} ${node.cx},${node.cy + r} ${node.cx - r},${node.cy}`}
          fill="#0f2e2b" stroke={selected ? '#2dd4bf' : '#14b8a6'}
          strokeWidth={selected ? 3 : 2.5}
        />
        <text x={node.cx} y={node.cy - 22} textAnchor="middle" fill="#5eead4"
          fontSize="11" fontWeight="700" fontFamily="ui-monospace, monospace">
          {node.title}
        </text>
        {node.lines.map((l, i) => (
          <text key={i} x={node.cx} y={node.cy - 4 + i * 13} textAnchor="middle"
            fill="#a7f3d0" fontSize="11" fontFamily="ui-monospace, monospace">{l}</text>
        ))}
        <text x={node.cx} y={node.cy + 38} textAnchor="middle" fill="#99f6e4" fontSize="9">
          the thesis
        </text>
      </g>
    )
  }
  const w = 168, h = 84
  return (
    <g onClick={onClick} style={{ cursor: 'pointer' }}>
      <rect x={node.cx - w / 2} y={node.cy - h / 2} width={w} height={h} rx={10}
        fill="#1e293b" stroke={sel} strokeWidth={selected ? 2.5 : 1.5} />
      <text x={node.cx} y={node.cy - 22} textAnchor="middle" fill="#e2e8f0"
        fontSize="12" fontWeight="700" fontFamily="ui-monospace, monospace">
        {node.title}
      </text>
      {node.lines.map((l, i) => (
        <text key={i} x={node.cx} y={node.cy - 5 + i * 13} textAnchor="middle"
          fill="#94a3b8" fontSize="10.5" fontFamily="ui-monospace, monospace">{l}</text>
      ))}
      <text x={node.cx} y={node.cy + h / 2 - 6} textAnchor="middle" fill="#64748b"
        fontSize="9">step {node.n}</text>
    </g>
  )
}

function InfraNode({ node, selected, onClick }) {
  const stroke = selected ? '#94a3b8' : '#475569'
  const h = 62
  return (
    <g onClick={onClick} style={{ cursor: 'pointer' }}>
      <rect x={node.cx - node.w / 2} y={node.cy - h / 2} width={node.w} height={h} rx={9}
        fill="#0b1220" stroke={stroke} strokeWidth={selected ? 2 : 1.25}
        strokeDasharray="5 4" />
      <text x={node.cx} y={node.cy - 16} textAnchor="middle" fill="#cbd5e1"
        fontSize="11" fontWeight="600" fontFamily="ui-monospace, monospace">
        {node.title}
      </text>
      {node.lines.map((l, i) => (
        <text key={i} x={node.cx} y={node.cy - 1 + i * 11} textAnchor="middle"
          fill="#64748b" fontSize="9" fontFamily="ui-monospace, monospace">{l}</text>
      ))}
    </g>
  )
}

function EdgeLabel({ x, y, children, fill = '#94a3b8', rotate }) {
  const transform = rotate ? `rotate(${rotate} ${x} ${y})` : undefined
  return (
    <text x={x} y={y} textAnchor="middle" fill={fill}
      fontSize="10" fontFamily="ui-monospace, monospace" transform={transform}>
      {children}
    </text>
  )
}

// ── Component ─────────────────────────────────────────────────────────
export default function HowItWorks() {
  const [speed, setSpeed] = useState(1)
  const [particles, setParticles] = useState([])
  const [stats, setStats] = useState({ cheap: 0, frontier: 0, cascade: 0 })
  const [selected, setSelected] = useState({ kind: 'routing', id: 'cost' })
  const idRef = useRef(0)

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
    setStats(s => ({ ...s, [KINDS[kind].stat]: s[KINDS[kind].stat] + 1 }))
  }, [])

  const selNode = selected.kind === 'routing'
    ? NODES.find(n => n.id === selected.id)
    : INFRA.find(n => n.id === selected.id)

  return (
    <div>
      <div className="mb-5">
        <div className="flex items-center gap-2 text-xs uppercase tracking-wider text-teal-700 font-semibold mb-2">
          <span className="inline-block w-1.5 h-1.5 rounded-full bg-teal-500" />
          The routing pipeline
        </div>
        <h2 className="text-3xl font-bold text-slate-900 tracking-tight">How It Works</h2>
        <p className="text-slate-600 mt-2 max-w-3xl leading-relaxed">
          Top half: the request path through CACR's router, end to end.
          Bottom half (dashed): the infrastructure those steps actually run on —
          Flask API on Render, BigQuery for measurements, the dashboard you're in,
          and the model APIs the router calls. Click any node for source-file detail.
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
        <div className="relative mx-auto" style={{ width: 1240, height: 640 }}>
          <svg width={1240} height={640} viewBox="0 0 1240 640">
            <defs>
              <filter id="cacr-glow" x="-60%" y="-60%" width="220%" height="220%">
                <feGaussianBlur stdDeviation="3" result="b" />
                <feMerge>
                  <feMergeNode in="b" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
              <marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6"
                markerHeight="6" orient="auto">
                <path d="M0,0 L8,4 L0,8 z" fill="#475569" />
              </marker>
            </defs>

            {/* Section dividers / labels */}
            <text x={28} y={36} fill="#5eead4" fontSize="11" fontWeight="700"
              fontFamily="ui-monospace, monospace" letterSpacing="1">
              ROUTING PIPELINE
            </text>
            <line x1={28} y1={460} x2={1212} y2={460} stroke="#1e293b"
              strokeWidth={1} strokeDasharray="6 6" />
            <text x={28} y={486} fill="#94a3b8" fontSize="11" fontWeight="700"
              fontFamily="ui-monospace, monospace" letterSpacing="1">
              INFRASTRUCTURE
            </text>

            {/* Routing connection lines (glowing) */}
            <g fill="none" filter="url(#cacr-glow)" strokeLinecap="round">
              <path d="M110,160 L695,160" stroke="#0d9488" strokeWidth="2.5" />
              <path d="M695,160 L920,160" stroke="#10b981" strokeWidth="2.5" />
              <path d="M695,160 L620,345 L830,345 L920,160" stroke="#d97706" strokeWidth="2.5" />
              <path d="M920,160 L1135,160" stroke="#0d9488" strokeWidth="2.5" />
            </g>

            {/* Routing edge labels (what passes between stages) */}
            <EdgeLabel x={210} y={148}>{`{ code }`}</EdgeLabel>
            <EdgeLabel x={410} y={148}>complexity = medium</EdgeLabel>
            <EdgeLabel x={603} y={148}>confidence=0.87 · score=0.90</EdgeLabel>
            <EdgeLabel x={808} y={148} fill="#34d399">risk &lt; threshold</EdgeLabel>
            <EdgeLabel x={1028} y={148}>JSON</EdgeLabel>
            <EdgeLabel x={650} y={250} fill="#fbbf24" rotate={-67}>risk &gt; threshold</EdgeLabel>
            <EdgeLabel x={725} y={335} fill="#fbbf24">cascade_risk = $0.000072</EdgeLabel>
            <EdgeLabel x={895} y={250} fill="#fbbf24" rotate={64}>escalate</EdgeLabel>

            {/* Routing nodes */}
            {NODES.map(n => (
              <RoutingNode key={n.id} node={n}
                selected={selected.kind === 'routing' && selected.id === n.id}
                onClick={() => setSelected({ kind: 'routing', id: n.id })} />
            ))}

            {/* Cross-layer link: Model-call node down to Model APIs */}
            <line x1={920} y1={202} x2={920} y2={528} stroke="#475569"
              strokeWidth="1.25" strokeDasharray="4 4" markerEnd="url(#arr)" />
            <text x={930} y={350} fill="#64748b" fontSize="10"
              fontFamily="ui-monospace, monospace">HTTPS</text>

            {/* Infra connection lines (dashed, dim) */}
            <g stroke="#475569" strokeWidth="1.25" strokeDasharray="4 4" fill="none">
              <line x1={230} y1={560} x2={290} y2={560} markerEnd="url(#arr)" />
              <line x1={490} y1={560} x2={540} y2={560} markerEnd="url(#arr)" />
              <line x1={740} y1={560} x2={795} y2={560} markerEnd="url(#arr)" />
              <line x1={1025} y1={560} x2={1065} y2={560} markerEnd="url(#arr)" />
            </g>
            <EdgeLabel x={260} y={552}>fetch /api/*</EdgeLabel>
            <EdgeLabel x={515} y={552}>SELECT / INSERT</EdgeLabel>
            <EdgeLabel x={767} y={552}>response</EdgeLabel>
            <EdgeLabel x={1045} y={552}>CI</EdgeLabel>

            {/* User entry marker */}
            <circle cx={28} cy={560} r={5} fill="#475569" />
            <text x={42} y={564} fill="#94a3b8" fontSize="10"
              fontFamily="ui-monospace, monospace">user</text>
            <line x1={36} y1={560} x2={28} y2={560} stroke="#475569" strokeWidth="1.25"
              strokeDasharray="4 4" />
            <line x1={36} y1={560} x2={30} y2={560} stroke="#475569" strokeWidth="1.25" />
            <line x1={68} y1={560} x2={28} y2={560} stroke="transparent" />
            <line x1={45} y1={560} x2={30} y2={560} stroke="#475569" strokeWidth="1.25"
              markerEnd="url(#arr)" />

            {/* Infra nodes */}
            {INFRA.map(n => (
              <InfraNode key={n.id} node={n}
                selected={selected.kind === 'infra' && selected.id === n.id}
                onClick={() => setSelected({ kind: 'infra', id: n.id })} />
            ))}
          </svg>

          {/* Flowing particles (routing layer only) */}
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
          <div className="flex items-center gap-2 mb-1.5 flex-wrap">
            {selNode.n != null && (
              <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-teal-600 text-white text-xs font-bold">
                {selNode.n}
              </span>
            )}
            <h3 className="text-lg font-bold text-slate-900">{selNode.title}</h3>
            {selNode.file && (
              <code className="text-xs text-indigo-700 bg-slate-100 px-2 py-0.5 rounded">
                {selNode.file}
                {selNode.fn && <> · <span className="text-slate-500">{selNode.fn}</span></>}
              </code>
            )}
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
