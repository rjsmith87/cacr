import { useState, useEffect } from 'react'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

// The 4 steps of the security pipeline (matches the Pipeline Cost columns).
const STEP_LABELS = ['Severity', 'Bug type', 'CVE detect', 'Fix']

function fmt(usd) {
  if (usd == null) return '—'
  return `$${Number(usd).toFixed(7)}`
}

// One pipeline step, drawn as a coloured block. status drives the colour:
// ok = produced value, wrong = the confident mistake, wasted = ran on a
// broken input so its output is worthless.
function StepBox({ label, status }) {
  const cfg = {
    ok: { box: 'border-emerald-300 bg-emerald-50', txt: 'text-emerald-800', badge: 'bg-emerald-500', mark: '✓' },
    wrong: { box: 'border-red-400 bg-red-50', txt: 'text-red-800', badge: 'bg-red-500', mark: '✕' },
    wasted: { box: 'border-amber-200 bg-amber-50', txt: 'text-amber-700', badge: 'bg-amber-400', mark: '–' },
  }[status]
  return (
    <div className={`flex-1 min-w-0 rounded-lg border ${cfg.box} px-1 py-2 flex flex-col items-center gap-1`}>
      <span className={`h-5 w-5 rounded-full ${cfg.badge} text-white text-[11px] font-bold flex items-center justify-center`}>
        {cfg.mark}
      </span>
      <span className={`text-[10px] font-medium ${cfg.txt} text-center leading-tight truncate w-full`}>
        {label}
      </span>
    </div>
  )
}

function Pipeline({ label, steps }) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1">{label}</div>
      <div className="flex items-stretch gap-1.5">
        {steps.map((s, i) => <StepBox key={i} {...s} />)}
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
        setData(Array.isArray(raw) ? raw : raw?.strategies || [])
        setLoading(false)
      })
      .catch(err => { setError(err.message); setLoading(false) })
  }, [])

  if (loading) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-8 text-sm text-slate-500 shadow-sm">
        Loading pipeline cost data…
      </div>
    )
  }
  if (error || !data) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-sm text-red-700">
        Could not load pipeline data{error ? `: ${error}` : ''}.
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

  // Per-step cost = observed 4-step pipeline total ÷ 4 (real measured
  // costs). The scenario arrangement is modeled — see Methodology.
  const c1 = (lite.total_cost_usd || 0) / 4
  const c2 = (haiku.total_cost_usd || 0) / 4
  const naiveTotal = 4 * c1 + 4 * c2
  const cacrTotal = 4 * c2

  const naivePass1 = STEP_LABELS.map((label, i) => ({
    label, status: i === 0 ? 'wrong' : 'wasted',
  }))
  const okSteps = STEP_LABELS.map(label => ({ label, status: 'ok' }))

  return (
    <div>
      <div className="flex items-center justify-end mb-2">
        <span className="text-[10px] uppercase tracking-wider text-slate-400 border border-slate-200 rounded-full px-2 py-0.5">
          Modeled scenario · empirical per-step costs
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Naive routing — two passes */}
        <div className="bg-white border-2 border-red-200 rounded-xl p-4 shadow-sm flex flex-col">
          <div className="flex items-baseline justify-between mb-3">
            <h3 className="text-sm font-bold text-slate-900">Naive routing</h3>
            <span className="text-[11px] text-slate-500">cheapest model, retry on failure</span>
          </div>
          <div className="space-y-2 flex-1">
            <Pipeline label="Pass 1 · Flash Lite" steps={naivePass1} />
            <div className="text-[10px] text-red-600 font-medium pl-0.5">
              ↓ wrong step 1 caught at validation — the whole pipeline re-runs
            </div>
            <Pipeline label="Pass 2 · Haiku (re-run)" steps={okSteps} />
          </div>
          <div className="mt-3 pt-3 border-t border-slate-200 flex items-end justify-between">
            <div>
              <div className="text-2xl font-bold text-red-700 leading-none">8 calls</div>
              <div className="text-[11px] text-slate-500 mt-0.5">billed · only 4 of value</div>
            </div>
            <div className="text-right">
              <div className="font-mono text-sm font-bold text-slate-900">{fmt(naiveTotal)}</div>
              <div className="text-[11px] text-slate-500">total cost</div>
            </div>
          </div>
        </div>

        {/* CACR routing — one pass */}
        <div className="bg-white border-2 border-teal-200 rounded-xl p-4 shadow-sm flex flex-col">
          <div className="flex items-baseline justify-between mb-3">
            <h3 className="text-sm font-bold text-slate-900">CACR routing</h3>
            <span className="text-[11px] text-slate-500">priced the risk, routed to tier 2</span>
          </div>
          <div className="flex-1 flex flex-col justify-center">
            <Pipeline label="One pass · Haiku (chosen up front)" steps={okSteps} />
          </div>
          <div className="mt-3 pt-3 border-t border-slate-200 flex items-end justify-between">
            <div>
              <div className="text-2xl font-bold text-teal-700 leading-none">4 calls</div>
              <div className="text-[11px] text-slate-500 mt-0.5">billed · all 4 of value</div>
            </div>
            <div className="text-right">
              <div className="font-mono text-sm font-bold text-slate-900">{fmt(cacrTotal)}</div>
              <div className="text-[11px] text-slate-500">total cost</div>
            </div>
          </div>
        </div>
      </div>

      <p className="text-sm text-slate-700 mt-3 leading-relaxed">
        A confident wrong answer at step 1 turned 4 cheap calls into waste and forced a
        full re-run. CACR prices that risk before routing.
      </p>
    </div>
  )
}
