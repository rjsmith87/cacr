import { useState, useEffect } from 'react'
import { shortLabel } from '../lib/modelLabels'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

// The 4 steps of the security pipeline, matching the Pipeline Cost table
// columns (Severity / Bug Type / CVE Detect / Fix).
const STEP_LABELS = ['Severity', 'Bug type', 'CVE detect', 'Fix']

function fmt(usd) {
  if (usd == null) return '—'
  return `$${Number(usd).toFixed(7)}`
}

// One billed model call in the scenario. `status` drives the colour and
// the plain-English tag so the reader can see at a glance which calls
// produced value and which were paid-for waste.
function CallRow({ step, label, model, cost, running, status }) {
  const tone = {
    failed: 'border-l-red-500 bg-red-50',
    wasted: 'border-l-amber-400 bg-amber-50/70',
    rerun: 'border-l-indigo-400 bg-indigo-50/60',
    ok: 'border-l-emerald-500 bg-emerald-50/60',
  }[status] || 'border-l-slate-300 bg-white'
  const tag = {
    failed: { t: 'wrong answer — but high confidence, so not caught here', c: 'text-red-700' },
    wasted: { t: 'ran fine, but built on a wrong step 1 — output is garbage', c: 'text-amber-700' },
    rerun: { t: 're-run on the bigger model', c: 'text-indigo-700' },
    ok: { t: 'first and only pass', c: 'text-emerald-700' },
  }[status]
  return (
    <div className={`border-l-4 ${tone} rounded-r px-3 py-2 flex items-center justify-between gap-3`}>
      <div className="min-w-0">
        <div className="text-xs font-medium text-slate-800">Step {step}: {label}</div>
        <div className="text-[11px] text-slate-500 font-mono truncate">{shortLabel(model)}</div>
        <div className={`text-[10px] ${tag.c} leading-tight mt-0.5`}>{tag.t}</div>
      </div>
      <div className="text-right shrink-0">
        <div className="text-xs font-mono font-semibold text-slate-900">{fmt(running)}</div>
        <div className="text-[10px] text-slate-400 font-mono">+{fmt(cost)}</div>
      </div>
    </div>
  )
}

function ScenarioColumn({ title, subtitle, rows, total, accent, divider }) {
  const accentCls = accent === 'red'
    ? 'border-red-200'
    : 'border-teal-200'
  return (
    <div className={`bg-white border ${accentCls} rounded-xl p-4 shadow-sm flex flex-col`}>
      <div className="mb-3">
        <h4 className="text-sm font-bold text-slate-900">{title}</h4>
        <p className="text-xs text-slate-500 mt-0.5 leading-snug">{subtitle}</p>
      </div>
      <div className="space-y-1.5 flex-1">
        {rows.map((r, i) => (
          <div key={i}>
            {divider != null && i === divider && (
              <div className="text-[11px] text-slate-500 italic py-1.5 px-1 leading-snug">
                ↓ The wrong step 1 surfaces at step 4 validation — the whole
                pipeline re-runs on a bigger model.
              </div>
            )}
            <CallRow {...r} />
          </div>
        ))}
      </div>
      <div className="mt-3 pt-3 border-t border-slate-200 flex items-baseline justify-between">
        <span className="text-xs uppercase tracking-wider text-slate-500 font-semibold">
          Total billed
        </span>
        <span className={`text-lg font-mono font-bold ${accent === 'red' ? 'text-red-700' : 'text-teal-700'}`}>
          {fmt(total)}
        </span>
      </div>
      <div className="text-[11px] text-slate-500 mt-1 text-right">
        {rows.length} calls billed · {rows.filter(r => r.status === 'ok' || r.status === 'rerun').length} steps of usable value
      </div>
    </div>
  )
}

export default function CascadeCostScenario() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetch(`${API}/api/pipeline-cost`)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.json()
      })
      .then(raw => {
        const rows = Array.isArray(raw) ? raw : raw?.strategies || []
        setData(rows)
        setLoading(false)
      })
      .catch(err => { setError(err.message); setLoading(false) })
  }, [])

  if (loading) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-6 text-sm text-slate-500 shadow-sm">
        Loading pipeline cost data…
      </div>
    )
  }
  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-sm text-red-700">
        Could not load pipeline data: {error}
      </div>
    )
  }

  const lite = data.find(r => r.strategy === 'all-lite')
  const haiku = data.find(r => r.strategy === 'all-haiku')
  if (!lite || !haiku) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-6 text-sm text-slate-500 shadow-sm">
        Pipeline strategy data unavailable.
      </div>
    )
  }

  // Per-step cost = observed 4-step pipeline total ÷ 4. These are real
  // measured costs (n=10 pipelines per strategy); the SCENARIO — a step-1
  // miss forcing a full re-run — is what's modeled.
  const c1 = (lite.total_cost_usd || 0) / 4
  const c2 = (haiku.total_cost_usd || 0) / 4
  const tier1 = 'gemini-2.5-flash-lite'
  const tier2 = 'claude-haiku-4-5'
  const liteStep1 = lite.step1_accuracy
  const haikuStep1 = haiku.step1_accuracy
  const n = lite.n ?? haiku.n ?? '—'

  // Naive: cheap pipeline fails at step 1 (silently — high confidence),
  // steps 2-4 run on a broken input, failure surfaces at validation,
  // whole thing re-runs on the bigger model.
  const naiveRows = []
  let run = 0
  for (let i = 0; i < 4; i++) {
    run += c1
    naiveRows.push({
      step: i + 1, label: STEP_LABELS[i], model: tier1, cost: c1,
      running: run, status: i === 0 ? 'failed' : 'wasted',
    })
  }
  for (let i = 0; i < 4; i++) {
    run += c2
    naiveRows.push({
      step: i + 1, label: STEP_LABELS[i], model: tier2, cost: c2,
      running: run, status: 'rerun',
    })
  }
  const naiveTotal = run

  // CACR: the cost-of-being-wrong model compares the expected wasted
  // first pass against the tier-2 premium and routes to tier 2 up front.
  const cacrRows = []
  run = 0
  for (let i = 0; i < 4; i++) {
    run += c2
    cacrRows.push({
      step: i + 1, label: STEP_LABELS[i], model: tier2, cost: c2,
      running: run, status: 'ok',
    })
  }
  const cacrTotal = run
  const delta = naiveTotal - cacrTotal

  return (
    <div>
      {/* Modeled-scenario disclosure — stated before any number is shown. */}
      <div className="bg-slate-900 text-slate-100 rounded-t-xl px-4 py-2.5 text-xs leading-snug">
        <span className="font-semibold text-white">Modeled scenario.</span>{' '}
        Per-step cost is the observed 4-step pipeline total (n={n} pipelines
        per strategy) divided by 4 — real measured costs. What's modeled is
        the <em>arrangement</em>: a step-1 miss forcing a full re-run. This is
        not a single observed pipeline run.
      </div>

      <div className="bg-white border-x border-b border-slate-200 rounded-b-xl p-5 shadow-sm">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <ScenarioColumn
            title="Naive routing — cheapest model first"
            subtitle="Picks Flash Lite, the cheapest passing model. Step 1 is wrong but confident, so nothing escalates. Steps 2–4 run on a broken input. The failure surfaces at validation; the pipeline re-runs on the bigger model."
            rows={naiveRows}
            total={naiveTotal}
            accent="red"
            divider={4}
          />
          <ScenarioColumn
            title="CACR routing — priced the risk first"
            subtitle="The cost-of-being-wrong model compares the expected cost of a wasted first pass against the tier-2 premium and routes to the bigger model up front — one pass, no re-run."
            rows={cacrRows}
            total={cacrTotal}
            accent="teal"
          />
        </div>

        <div className="mt-4 bg-teal-50 border border-teal-200 rounded-lg px-4 py-3">
          <p className="text-sm text-slate-800 leading-relaxed">
            In this modeled failure path, naive routing bills{' '}
            <span className="font-mono font-semibold">8 calls for 4 steps of value</span>{' '}
            and CACR bills <span className="font-mono font-semibold">4 for 4</span>.
            CACR avoids the wasted cheap first pass —{' '}
            <span className="font-mono font-semibold text-teal-700">{fmt(delta)}</span>{' '}
            per failed pipeline. The dollar gap is small here because the
            cheap pass is cheap; the point is the <em>structure</em> — one
            confident wrong answer at step 1 turns every call after it into
            paid-for waste.
          </p>
        </div>

        {/* Honesty block — the guardrails this view must not cross. */}
        <ul className="mt-4 space-y-1.5 text-xs text-slate-500 leading-relaxed">
          <li>
            <span className="font-semibold text-slate-600">Why a step-1 miss is realistic:</span>{' '}
            the cheap model's observed step-1 accuracy on this pipeline is{' '}
            <span className="font-mono">{liteStep1 != null ? liteStep1.toFixed(2) : '—'}</span>{' '}
            (n={n}) — it misses the first step most of the time.
          </li>
          <li>
            <span className="font-semibold text-slate-600">Escalation buys cost-predictability, not reliability:</span>{' '}
            the bigger model's step-1 accuracy here is only{' '}
            <span className="font-mono">{haikuStep1 != null ? haikuStep1.toFixed(2) : '—'}</span>{' '}
            (n={n}). No tier is reliable on this 4-step workload — that is
            itself a finding, not a result hidden by this view.
          </li>
          <li>
            <span className="font-semibold text-slate-600">The deployed router does not do this yet:</span>{' '}
            in the current pilot data Flash Lite clears the quality floor on
            every task, so the live router never escalates. This view shows
            what the cost-of-being-wrong model implies on a workload where
            escalation <em>would</em> be worth it.
          </li>
          <li>
            n=10 pipelines per strategy is a pilot measurement — directional,
            not definitive.
          </li>
        </ul>
      </div>
    </div>
  )
}
