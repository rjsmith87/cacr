import { useState, useEffect, useRef, useCallback } from 'react'

// ── Canvas layout constants (px in viewBox coords) ────────────────────
// Wider than v2 so 8 dense nodes + an infrastructure row have room to
// breathe; edge labels live in their own clear bands (y=105 above the
// routing nodes, y=540 above the infrastructure row).
const VIEW_W = 1440
const VIEW_H = 720
const TOP_Y = 190
const CASC_Y = 395
const INFRA_Y = 590
const RECT_W = 190
const RECT_H = 90
const DIAMOND_R = 80
const INFRA_H = 64

// ── Routing pipeline nodes ────────────────────────────────────────────
// All labels use real file / function / field names from the codebase.
// The numeric values are illustrative (a concrete trace); the *flow* is
// what's shown, not a measured run — see the page disclaimer.
const NODES = [
  {
    id: 'task', n: 1, cx: 125, cy: TOP_Y, shape: 'rect',
    title: 'POST /api/route/run',
    lines: ['{ task_type, task,', '  escalation_threshold }', 'rate-limit 15/min/IP'],
    file: 'api/main.py', fn: 'route_run()',
    detail: 'Flask endpoint. Validates task_type ∈ {CodeReview, SecurityVuln, CodeSummarization, TextToSQL}, length-bounds the snippet, then calls route_and_run() with the payload.',
  },
  {
    id: 'complexity', n: 2, cx: 360, cy: TOP_Y, shape: 'rect',
    title: 'complexity.py',
    lines: ['cf_count · nesting_depth', 'imports · has_recursion', '→ easy | medium | hard'],
    file: 'router/complexity.py', fn: 'infer_complexity(code)',
    detail: 'Regex-based static analysis (not AST). Counts control-flow keywords, imports, measures indent-based nesting depth, and runs a def-name DFS for recursion. Free signal — no model called yet.',
  },
  {
    id: 'confidence', n: 3, cx: 575, cy: TOP_Y, shape: 'rect',
    title: 'SLM call',
    lines: [
      'confidence_score: 8/10',
      '(self-reported)',
      { text: '(logprob planned)', small: true },
    ],
    file: 'router/cascade_router.py', fn: 'CascadeAwareRouter.run_step()',
    detail: 'The router\'s pick is called via adapter.generate_structured(). Confidence is parsed from a "confidence: N" line in the model output — self-reported only. Native logprob extraction is planned (it would replace the second confidence-probe call and roughly halve benchmark cost), but it is not yet wired through the adapters.',
  },
  {
    id: 'cost', n: 4, cx: 775, cy: TOP_Y, shape: 'diamond',
    title: 'cost model',
    lines: ['E[cost] = P(fail)', '× retry_cost × depth'],
    file: 'router/cost_model.py', fn: 'compute_expected_cost()',
    detail: 'The thesis. If confidence is below escalation_threshold, the cost model decides: stay cheap (risk a re-run) vs. go bigger now. Honest note: in current pilot data Flash Lite clears the 0.70 floor on every task, so this branch rarely fires yet — the live router almost always takes the cheap path.',
  },
  {
    id: 'cascade', n: 5, cx: 695, cy: CASC_Y, shape: 'rect',
    title: 'cascade cost',
    lines: ['P(fail)=0.6 · depth=4', 'retry=$0.00003', '→ E[retry] ≈ $0.000072'],
    file: 'router/cost_model.py', fn: 'compute_expected_cost(input, output, mean_score, …)',
    detail: 'On the low-confidence branch: P(fail) = 1 − mean_score (from the benchmark), retry_cost ≈ per-call cost of one fallback model call, cascade_depth = how many downstream steps a wrong answer poisons. The product is the expected wasted spend if we stay cheap.',
  },
  {
    id: 'routing', n: 6, cx: 950, cy: CASC_Y, shape: 'rect',
    title: 'policy.py',
    lines: ['LookupTableRouter', '.route(task)', 'if E[retry] > Δ → escalate'],
    file: 'router/policy.py', fn: 'LookupTableRouter.route(task)',
    detail: 'Picks the cheapest model with mean_score ≥ MIN_ACCEPTABLE_SCORE (0.70). If the expected retry risk on the cheap pick exceeds the frontier-model premium, escalate up front; otherwise stay cheap. When no model clears the floor, routes to the cheapest (paying more for a marginal score buys nothing).',
  },
  {
    id: 'model', n: 7, cx: 1075, cy: TOP_Y, shape: 'rect',
    title: 'selected model',
    lines: [],
    file: 'models/', fn: 'adapter.generate_structured(prompt)',
    detail: 'Live HTTPS call to whichever provider SDK the router picked. Records token counts, latency, raw output. The model label cycles here to make the point that CACR is model-agnostic — actual per-request selection is the router\'s job (cheapest passing the 0.70 floor; escalated when cascade risk on the cheap pick exceeds the frontier premium).',
  },
  {
    id: 'result', n: 8, cx: 1295, cy: TOP_Y, shape: 'rect',
    title: 'LiveRouteResponse',
    lines: ['{ score: 0.93,', '  cost: $0.0000299,', '  cascaded: false }'],
    file: 'router/live_router.py', fn: 'route_and_run() → LiveRouteResponse',
    detail: 'A dataclass with response text, model_used, cost_estimate, latency_ms, cascaded, below_threshold, plus the full trace of any escalation. Serialised as JSON back to the caller.',
  },
]

// ── Step 7 model rotation ─────────────────────────────────────────────
// Cycles the "selected model" node through CACR's 8 supported models so
// the diagram doesn't read as promoting any one of them. The actual
// per-request choice is the router's, not this cycle.
const MODEL_ROTATION = [
  { name: 'gemini-2.5-flash-lite', tier: 'SLM',      price: '$0.10 / $0.40 per MTok',
    file: 'models/gemini_flash_lite_adapter.py', fn: 'GeminiFlashLite.generate_structured(prompt)' },
  { name: 'claude-haiku-4-5',      tier: 'SLM',      price: '$1.00 / $5.00 per MTok',
    file: 'models/anthropic_adapter.py',         fn: 'ClaudeHaiku.generate_structured(prompt)' },
  { name: 'gpt-4o-mini',           tier: 'SLM',      price: '$0.15 / $0.60 per MTok',
    file: 'models/openai_adapter.py',            fn: 'GPT4oMini.generate_structured(prompt)' },
  { name: 'gemini-2.5-flash',      tier: 'SLM',      price: '$0.30 / $2.50 per MTok',
    file: 'models/gemini_adapter.py',            fn: 'GeminiFlash.generate_structured(prompt)' },
  { name: 'claude-opus-4-7',       tier: 'frontier', price: '$15.00 / $75.00 per MTok',
    file: 'models/claude_opus_adapter.py',       fn: 'ClaudeOpus.generate_structured(prompt)' },
  { name: 'gpt-5',                 tier: 'frontier', price: '$1.25 / $10.00 per MTok',
    file: 'models/gpt5_adapter.py',              fn: 'GPT5.generate_structured(prompt)' },
  { name: 'gemini-2.5-pro',        tier: 'frontier', price: '$1.25 / $10.00 per MTok',
    file: 'models/gemini_pro_adapter.py',        fn: 'GeminiPro.generate_structured(prompt)' },
  { name: 'o3',                    tier: 'frontier', price: '$2.00 / $8.00 per MTok',
    file: 'models/o3_adapter.py',                fn: 'O3.generate_structured(prompt)' },
]

// ── Infrastructure layer (visually secondary, dashed borders) ─────────
const INFRA = [
  {
    id: 'dashboard', cx: 130, cy: INFRA_Y, w: 200,
    title: 'React Dashboard',
    lines: ['dashboard/ · React 19', 'Vite · Recharts · Tailwind 4', 'Render static site'],
    detail: 'The browser-facing app. Reads aggregated data from the Flask API (capability matrix, calibration scatter, per-call replay, cost matrix) and renders the views you\'re looking at. Deployed as a static site on Render with a clearCache deploy step.',
  },
  {
    id: 'flask', cx: 400, cy: INFRA_Y, w: 200,
    title: 'Flask API',
    lines: ['api/main.py', 'gunicorn · gthread · 180s', 'Render web service'],
    detail: 'Hosts the routing pipeline above plus 14 endpoints: live routing (/api/route/run, /api/cascade-compare), data reads (/api/capability-matrix, /api/calibration, /api/results/replay, …) and explanations (/api/explain with prompt-injection defences).',
  },
  {
    id: 'bq', cx: 670, cy: INFRA_Y, w: 200,
    title: 'BigQuery',
    lines: ['cacr_results', 'benchmark_calls · _summaries', 'pipeline_results'],
    detail: 'GCP BigQuery dataset cacr_results. Per-call rows are streamed via results/bq_writer.py with idempotent dedup by (run_ts, task, model, example_idx). The Flask API reads aggregations to serve the dashboard; runner.py writes new benchmark runs.',
  },
  {
    id: 'apis', cx: 1075, cy: INFRA_Y, w: 230,
    title: 'Model APIs',
    lines: ['Anthropic · Google AI · OpenAI', '8 adapters · models/', '+ Baseten (planned)'],
    detail: 'The eight model adapters in models/ each wrap a provider\'s SDK (anthropic, google-genai, openai). Baseten is planned for self-hosted open models (Phi-3, Qwen, Llama 70B) once that pipeline is wired up; not yet implemented.',
  },
  {
    id: 'ci', cx: 1320, cy: INFRA_Y, w: 180,
    title: 'GitHub Actions',
    lines: ['python-ci.yml', 'ui-tests.yml', 'pytest + Playwright'],
    detail: '.github/workflows/python-ci.yml runs pytest on push/PR to main; ui-tests.yml runs Playwright E2E on the dashboard. Plus runner.py — the batch benchmark process — writes its results to BigQuery, separate from the live request path.',
  },
]

// ── Particle paths (offset-path d-strings match SVG coords) ───────────
const GREEN_D = `M125,${TOP_Y} L360,${TOP_Y} L575,${TOP_Y} L775,${TOP_Y} L1075,${TOP_Y} L1295,${TOP_Y}`
const CASCADE_D = `M125,${TOP_Y} L360,${TOP_Y} L575,${TOP_Y} L775,${TOP_Y} L695,${CASC_Y} L950,${CASC_Y} L1075,${TOP_Y} L1295,${TOP_Y}`
const DUR = { green: 8.5, amber: 11.5, red: 11.5 }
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
  const stroke = selected ? '#2dd4bf' : '#64748b'
  if (node.shape === 'diamond') {
    const r = DIAMOND_R
    const { cx, cy } = node
    return (
      <g onClick={onClick} style={{ cursor: 'pointer' }}>
        <polygon
          points={`${cx},${cy - r} ${cx + r},${cy} ${cx},${cy + r} ${cx - r},${cy}`}
          fill="#0f2e2b" stroke={selected ? '#2dd4bf' : '#14b8a6'}
          strokeWidth={selected ? 3 : 2.5}
        />
        <text x={cx} y={cy - 26} textAnchor="middle" fill="#5eead4"
          fontSize="11" fontWeight="700" fontFamily="ui-monospace, monospace">
          {node.title}
        </text>
        {node.lines.map((l, i) => (
          <text key={i} x={cx} y={cy - 7 + i * 13} textAnchor="middle"
            fill="#a7f3d0" fontSize="10" fontFamily="ui-monospace, monospace">{l}</text>
        ))}
        <text x={cx} y={cy + 42} textAnchor="middle" fill="#99f6e4" fontSize="9">
          the thesis
        </text>
      </g>
    )
  }
  const { cx, cy } = node
  return (
    <g onClick={onClick} style={{ cursor: 'pointer' }}>
      <rect x={cx - RECT_W / 2} y={cy - RECT_H / 2}
        width={RECT_W} height={RECT_H} rx={10}
        fill="#1e293b" stroke={stroke} strokeWidth={selected ? 2.5 : 1.5} />
      <text x={cx} y={cy - 26} textAnchor="middle" fill="#e2e8f0"
        fontSize="11" fontWeight="700" fontFamily="ui-monospace, monospace">
        {node.title}
      </text>
      {node.lines.map((l, i) => {
        const isObj = l !== null && typeof l === 'object'
        const text = isObj ? l.text : l
        const small = isObj && l.small
        return (
          <text key={i} x={cx} y={cy - 9 + i * 12} textAnchor="middle"
            fill={small ? '#64748b' : '#94a3b8'}
            fontSize={small ? 8.5 : 10}
            fontFamily="ui-monospace, monospace">{text}</text>
        )
      })}
      <text x={cx} y={cy + RECT_H / 2 - 8} textAnchor="middle" fill="#64748b"
        fontSize="9">step {node.n}</text>
    </g>
  )
}

function InfraNode({ node, selected, onClick }) {
  const stroke = selected ? '#94a3b8' : '#475569'
  const { cx, cy, w } = node
  return (
    <g onClick={onClick} style={{ cursor: 'pointer' }}>
      <rect x={cx - w / 2} y={cy - INFRA_H / 2} width={w} height={INFRA_H} rx={9}
        fill="#0b1220" stroke={stroke} strokeWidth={selected ? 2 : 1.25}
        strokeDasharray="5 4" />
      <text x={cx} y={cy - 18} textAnchor="middle" fill="#cbd5e1"
        fontSize="11" fontWeight="600" fontFamily="ui-monospace, monospace">
        {node.title}
      </text>
      {node.lines.map((l, i) => (
        <text key={i} x={cx} y={cy - 3 + i * 11} textAnchor="middle"
          fill="#64748b" fontSize="9" fontFamily="ui-monospace, monospace">{l}</text>
      ))}
    </g>
  )
}

function EdgeLabel({ x, y, children, fill = '#94a3b8' }) {
  return (
    <text x={x} y={y} textAnchor="middle" fill={fill}
      fontSize="9.5" fontFamily="ui-monospace, monospace">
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
  const [modelIdx, setModelIdx] = useState(0)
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

  // Cycle the "selected model" label every ~2.4s (paused with the rest of
  // the animation). Drives the point that CACR is model-agnostic.
  useEffect(() => {
    if (speed === 0) return
    const iv = setInterval(
      () => setModelIdx(i => (i + 1) % MODEL_ROTATION.length),
      2400 / speed,
    )
    return () => clearInterval(iv)
  }, [speed])

  const onParticleEnd = useCallback((id, kind) => {
    setParticles(p => p.filter(x => x.id !== id))
    setStats(s => ({ ...s, [KINDS[kind].stat]: s[KINDS[kind].stat] + 1 }))
  }, [])

  const currentModel = MODEL_ROTATION[modelIdx]
  const renderNodes = NODES.map(n => n.id !== 'model' ? n : {
    ...n,
    lines: [
      currentModel.name,
      currentModel.price,
      `${currentModel.tier} · chosen by task + risk`,
    ],
    file: currentModel.file,
    fn: currentModel.fn,
  })

  const selNode = selected.kind === 'routing'
    ? renderNodes.find(n => n.id === selected.id)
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
          Bottom half (dashed): the infrastructure those steps actually run on.
          Click any node for source-file detail.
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
        <div className="relative mx-auto" style={{ width: VIEW_W, height: VIEW_H }}>
          <svg width={VIEW_W} height={VIEW_H} viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}>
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

            {/* Section labels + divider */}
            <text x={28} y={32} fill="#5eead4" fontSize="11" fontWeight="700"
              fontFamily="ui-monospace, monospace" letterSpacing="1.2">
              ROUTING PIPELINE
            </text>
            <line x1={28} y1={485} x2={VIEW_W - 28} y2={485} stroke="#1e293b"
              strokeWidth={1} strokeDasharray="6 6" />
            <text x={28} y={510} fill="#94a3b8" fontSize="11" fontWeight="700"
              fontFamily="ui-monospace, monospace" letterSpacing="1.2">
              INFRASTRUCTURE
            </text>

            {/* Routing connection lines (glowing) */}
            <g fill="none" filter="url(#cacr-glow)" strokeLinecap="round">
              <path d={`M125,${TOP_Y} L775,${TOP_Y}`} stroke="#0d9488" strokeWidth="2.5" />
              <path d={`M775,${TOP_Y} L1075,${TOP_Y}`} stroke="#10b981" strokeWidth="2.5" />
              <path d={`M775,${TOP_Y} L695,${CASC_Y} L950,${CASC_Y} L1075,${TOP_Y}`}
                stroke="#d97706" strokeWidth="2.5" />
              <path d={`M1075,${TOP_Y} L1295,${TOP_Y}`} stroke="#0d9488" strokeWidth="2.5" />
            </g>

            {/* Routing edge labels — clear row above all node tops (y=145+) */}
            <EdgeLabel x={242.5} y={105}>{'{ code }'}</EdgeLabel>
            <EdgeLabel x={467.5} y={105}>complexity = medium</EdgeLabel>
            <EdgeLabel x={682.5} y={105}>confidence · score</EdgeLabel>
            <EdgeLabel x={917.5} y={105} fill="#34d399">risk &lt; threshold</EdgeLabel>
            <EdgeLabel x={1185} y={105}>JSON return</EdgeLabel>

            {/* Cascade-detour labels — placed in safe gaps, never on lines */}
            <EdgeLabel x={665} y={335} fill="#fbbf24">risk &gt; threshold</EdgeLabel>
            <EdgeLabel x={822.5} y={462} fill="#fbbf24">cascade_risk = $0.000072</EdgeLabel>
            <EdgeLabel x={1020} y={320} fill="#fbbf24">→ escalate</EdgeLabel>

            {/* Routing nodes */}
            {renderNodes.map(n => (
              <RoutingNode key={n.id} node={n}
                selected={selected.kind === 'routing' && selected.id === n.id}
                onClick={() => setSelected({ kind: 'routing', id: n.id })} />
            ))}

            {/* Cross-layer link: model-call node down to apis infra */}
            <line x1={1075} y1={TOP_Y + RECT_H / 2 + 4}
              x2={1075} y2={INFRA_Y - INFRA_H / 2 - 4}
              stroke="#475569" strokeWidth="1.25" strokeDasharray="4 4"
              markerEnd="url(#arr)" />
            <text x={1090} y={418} fill="#64748b" fontSize="9.5"
              fontFamily="ui-monospace, monospace">HTTPS</text>

            {/* Infra arrows — straight between adjacent nodes */}
            <g stroke="#475569" strokeWidth="1.25" strokeDasharray="4 4" fill="none">
              <line x1={232} y1={INFRA_Y} x2={296} y2={INFRA_Y} markerEnd="url(#arr)" />
              <line x1={502} y1={INFRA_Y} x2={566} y2={INFRA_Y} markerEnd="url(#arr)" />
            </g>
            <EdgeLabel x={264} y={540}>fetch /api/*</EdgeLabel>
            <EdgeLabel x={534} y={540}>read · write</EdgeLabel>

            {/* Flask → Model APIs — curves UNDER the row, bypasses BigQuery */}
            <path d={`M 500,${INFRA_Y + 10} Q 730,${INFRA_Y + 90} 960,${INFRA_Y + 10}`}
              fill="none" stroke="#475569" strokeWidth="1.25"
              strokeDasharray="4 4" markerEnd="url(#arr)" />
            <EdgeLabel x={730} y={INFRA_Y + 105} fill="#94a3b8">live HTTP</EdgeLabel>

            {/* User entry marker */}
            <circle cx={20} cy={INFRA_Y} r={5} fill="#475569" />
            <text x={20} y={INFRA_Y + 18} textAnchor="middle" fill="#94a3b8"
              fontSize="9" fontFamily="ui-monospace, monospace">user</text>
            <line x1={26} y1={INFRA_Y} x2={32} y2={INFRA_Y}
              stroke="#475569" strokeWidth="1.25" markerEnd="url(#arr)" />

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
