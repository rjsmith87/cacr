import { useEffect, useMemo, useState } from 'react'
import ELI5Panel from './ELI5Panel'
import { modelColor, shortLabel } from '../lib/modelLabels'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

// Mirrors router/policy.py — the global accuracy floor a model must
// clear before the router will recommend it without a warning.
const MIN_ACCEPTABLE_SCORE = 0.70

const TASK_LABELS = {
  CodeReview: 'Code Review',
  SecurityVuln: 'Security Vuln',
  CodeSummarization: 'Code Summary',
}

function fmt$(v) {
  if (v == null || Number.isNaN(v)) return '—'
  const n = Number(v)
  if (n === 0) return '$0'
  const abs = Math.abs(n)
  if (abs >= 1000) return `$${n.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
  if (abs >= 100) return `$${n.toFixed(0)}`
  if (abs >= 1) return `$${n.toFixed(2)}`
  if (abs >= 0.01) return `$${n.toFixed(4)}`
  return `$${n.toFixed(6)}`
}

function fmtScore(v) {
  if (v == null || Number.isNaN(v)) return '—'
  return Number(v).toFixed(2)
}

// Per-strategy monthly cost rollup from the cost matrix. Kept as its own
// component so the Cost of Being Wrong tab can render the cascade
// visualization above the fold without waiting on this fetch.
export default function EconomicsAtScale() {
  const [matrix, setMatrix] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [monthlyVolume, setMonthlyVolume] = useState(10000)

  useEffect(() => {
    fetch(`${API}/api/cost-matrix`)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.json()
      })
      .then(raw => {
        const rows = (Array.isArray(raw) ? raw : []).map(r => ({
          ...r,
          mean_score: Number(r.mean_score || 0),
          expected_cost_usd: Number(r.expected_cost_usd || 0),
          cost_per_token: Number(r.cost_per_token || 0),
        }))
        setMatrix(rows)
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false))
  }, [])

  const analysis = useMemo(() => {
    if (!matrix || matrix.length === 0) return null

    const tasks = [...new Set(matrix.map(r => r.task))].sort()
    const models = [...new Set(matrix.map(r => r.model))]
    const perTaskVolume = monthlyVolume / tasks.length

    const buildStrategy = (label, picks, kind, model = null) => {
      const taskCosts = {}
      const taskScores = {}
      let total = 0
      let scoreSum = 0
      let passing = 0
      picks.forEach(({ task, row }) => {
        const cost = (row?.expected_cost_usd || 0) * perTaskVolume
        taskCosts[task] = cost
        taskScores[task] = row?.mean_score ?? null
        total += cost
        scoreSum += row?.mean_score || 0
        if (row && row.mean_score >= MIN_ACCEPTABLE_SCORE) passing += 1
      })
      return {
        kind, label, model, total,
        meanScore: scoreSum / Math.max(1, tasks.length),
        taskCosts, taskScores, picks,
        passingTasks: passing,
        taskCount: tasks.length,
      }
    }

    const naiveStrategies = models.map(m => {
      const picks = tasks.map(t => ({
        task: t,
        row: matrix.find(r => r.task === t && r.model === m),
      }))
      return buildStrategy(`Always ${shortLabel(m)}`, picks, 'naive', m)
    })

    // CACR routing: per task pick the cheapest passing model (>= 0.70);
    // if nothing passes, pick the cheapest model overall — mirrors
    // LookupTableRouter.route()'s all-fail path.
    const cacrPicks = tasks.map(t => {
      const rows = matrix.filter(r => r.task === t)
      const passing = rows.filter(r => r.mean_score >= MIN_ACCEPTABLE_SCORE)
      const pool = passing.length ? passing : rows
      const row = pool.reduce((best, r) => r.expected_cost_usd < best.expected_cost_usd ? r : best, pool[0])
      return { task: t, row, passing: passing.length > 0 }
    })
    const cacrStrategy = buildStrategy('CACR routing', cacrPicks, 'cacr')

    const allStrategies = [...naiveStrategies, cacrStrategy].sort((a, b) => a.total - b.total)
    const cheapestNaive = naiveStrategies.reduce((best, s) => s.total < best.total ? s : best)
    const mostExpensiveNaive = naiveStrategies.reduce((worst, s) => s.total > worst.total ? s : worst)

    const dominated = naiveStrategies
      .map(s => {
        const dominator = naiveStrategies.find(other =>
          other !== s && other.total < s.total && other.meanScore > s.meanScore
        )
        return dominator ? { strategy: s, dominator } : null
      })
      .filter(Boolean)
      .sort((a, b) => b.strategy.total - a.strategy.total)

    return {
      tasks, models, perTaskVolume,
      strategies: allStrategies,
      naiveStrategies,
      cacr: cacrStrategy,
      cheapestNaive,
      mostExpensiveNaive,
      dominated,
    }
  }, [matrix, monthlyVolume])

  if (loading) {
    return <p className="text-sm text-slate-500 py-4">Loading the cost matrix…</p>
  }
  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-lg px-4 py-3 text-red-700 text-sm">
        Failed to load cost matrix: {error}
      </div>
    )
  }
  if (!analysis) {
    return <p className="text-sm text-slate-500 py-4">No cost matrix data available.</p>
  }

  const { tasks, strategies, cacr, cheapestNaive, mostExpensiveNaive, dominated } = analysis
  const cacrVsMostExpensive = mostExpensiveNaive.total - cacr.total
  const cacrVsCheapest = cacr.total - cheapestNaive.total

  return (
    <div className="pt-2">
      {/* Volume control */}
      <div className="mb-5 bg-slate-50 border border-slate-200 rounded-xl p-4">
        <div className="flex items-baseline justify-between mb-2">
          <label className="text-sm font-medium text-slate-700">Monthly task volume</label>
          <div className="text-sm text-slate-500">
            <span className="font-mono font-bold text-slate-900">{monthlyVolume.toLocaleString()}</span>{' '}
            tasks
          </div>
        </div>
        <input
          type="range" min={100} max={1000000} step={100}
          value={monthlyVolume}
          onChange={(e) => setMonthlyVolume(Number(e.target.value))}
          className="w-full accent-teal-600"
        />
        <div className="flex justify-between text-xs text-slate-400 mt-1">
          <span>100</span><span>10K</span><span>100K</span><span>1M</span>
        </div>
        <p className="text-xs text-slate-500 mt-2">
          Split evenly across {tasks.length} task types (n=30 each); dollar amounts rescale linearly with volume.
        </p>
      </div>

      {/* Spotlight cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-5">
        <SpotlightCard title="Most expensive naive" strategy={mostExpensiveNaive} accent="red" />
        <SpotlightCard title="Cheapest naive" strategy={cheapestNaive} accent="amber" />
        <SpotlightCard title="CACR routing" strategy={cacr} accent="teal" />
      </div>

      {/* Headline comparison */}
      <div className="mb-5 grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs uppercase tracking-wider text-slate-500 font-semibold mb-2">
            CACR vs always-most-expensive
          </div>
          <div className="text-3xl font-mono font-bold text-emerald-700">
            {fmt$(cacrVsMostExpensive)}<span className="text-sm text-slate-500 font-sans"> saved / mo</span>
          </div>
          <p className="text-xs text-slate-600 mt-2">
            Close avg score ({fmtScore(cacr.meanScore)} vs {fmtScore(mostExpensiveNaive.meanScore)})
            at a fraction of the cost, on this workload.
          </p>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs uppercase tracking-wider text-slate-500 font-semibold mb-2">
            CACR vs always-cheapest
          </div>
          <div className="text-3xl font-mono font-bold text-slate-900">
            {cacrVsCheapest >= 0 ? '+' : '-'}{fmt$(Math.abs(cacrVsCheapest))}
            <span className="text-sm text-slate-500 font-sans"> / mo</span>
          </div>
          <p className="text-xs text-slate-600 mt-2">
            CACR clears the 0.70 floor on {cacr.passingTasks}/{cacr.taskCount} tasks vs
            {' '}{cheapestNaive.passingTasks}/{cheapestNaive.taskCount} for {cheapestNaive.label}.
          </p>
        </div>
      </div>

      {/* Dominated strategies */}
      {dominated.length > 0 && (
        <div className="mb-5 bg-indigo-50 border border-indigo-200 rounded-xl p-4 text-sm text-indigo-900">
          <div className="font-bold mb-1">The cheap trap — dominated strategies</div>
          <p className="text-xs leading-relaxed mb-2">
            {dominated.length === 1 ? 'One naive strategy is' : `${dominated.length} naive strategies are`}{' '}
            strictly worse than another on both cost and score.
          </p>
          <ul className="space-y-1">
            {dominated.slice(0, 3).map(({ strategy, dominator }) => (
              <li key={strategy.label} className="text-xs">
                <span className="font-mono font-semibold">{strategy.label}</span>{' '}
                is dominated by <span className="font-mono font-semibold">{dominator.label}</span>{' '}
                — {fmt$(strategy.total - dominator.total)} cheaper, +{(dominator.meanScore - strategy.meanScore).toFixed(2)} score.
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Strategy table */}
      <div className="bg-white border border-slate-200 rounded-xl p-5 overflow-x-auto mb-5 shadow-sm">
        <h4 className="text-sm font-semibold text-slate-700 uppercase tracking-wider mb-3">
          All strategies, cheapest first
        </h4>
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr className="border-b border-slate-200">
              <th className="text-left px-3 py-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Strategy</th>
              {tasks.map(t => (
                <th key={t} className="text-right px-3 py-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  {TASK_LABELS[t] || t}
                </th>
              ))}
              <th className="text-right px-3 py-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Total / mo</th>
              <th className="text-right px-3 py-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Avg score</th>
              <th className="text-center px-3 py-2 text-xs font-semibold uppercase tracking-wider text-slate-500">≥0.7</th>
            </tr>
          </thead>
          <tbody>
            {strategies.map((s) => {
              const isCacr = s.kind === 'cacr'
              return (
                <tr key={`${s.kind}-${s.label}`} className={`border-b border-slate-100 last:border-0 ${isCacr ? 'bg-teal-50 border-y-2 border-teal-300' : ''}`}>
                  <td className="px-3 py-3 text-slate-800">
                    <div className="flex items-center gap-2">
                      {s.model && (
                        <span className="inline-block w-2 h-2 rounded-full shrink-0"
                          style={{ background: modelColor(s.model) }} aria-hidden="true" />
                      )}
                      {isCacr && (
                        <span className="text-[10px] bg-teal-600 text-white rounded-full px-2 py-0.5 font-semibold uppercase tracking-wider">
                          routed
                        </span>
                      )}
                      <span className={isCacr ? 'font-bold text-teal-900' : 'font-medium'}>{s.label}</span>
                    </div>
                  </td>
                  {tasks.map(t => (
                    <td key={t} className="px-3 py-3 text-right">
                      <div className="font-mono text-slate-700">{fmt$(s.taskCosts[t])}</div>
                      <div className={`text-[10px] font-mono mt-0.5 ${(s.taskScores[t] ?? 0) >= MIN_ACCEPTABLE_SCORE ? 'text-emerald-600' : 'text-red-500'}`}>
                        score {fmtScore(s.taskScores[t])}
                      </div>
                    </td>
                  ))}
                  <td className={`px-3 py-3 text-right font-mono font-bold ${isCacr ? 'text-teal-700' : 'text-slate-900'}`}>
                    {fmt$(s.total)}
                  </td>
                  <td className="px-3 py-3 text-right font-mono text-slate-700">{fmtScore(s.meanScore)}</td>
                  <td className="px-3 py-3 text-center text-xs">
                    <span className={`font-mono ${s.passingTasks === s.taskCount ? 'text-emerald-700 font-semibold' : s.passingTasks === 0 ? 'text-red-700' : 'text-amber-700'}`}>
                      {s.passingTasks}/{s.taskCount}
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <p className="mt-3 text-xs text-slate-500">
          Scores below 0.70 in red. Where no model clears the floor (Code Summary), CACR returns
          the cheapest model with a below-threshold warning rather than picking a sub-floor model as if it were safe.
        </p>
      </div>

      {/* Formula */}
      <div className="bg-white border border-slate-200 rounded-xl p-5 mb-5 shadow-sm">
        <h4 className="text-sm font-semibold text-slate-700 uppercase tracking-wider mb-3">
          The expected cost formula
        </h4>
        <code className="block text-xs text-indigo-700 bg-slate-100 border border-slate-200 rounded-lg p-3 font-mono leading-relaxed">
          expected_cost = (cost_per_token × mean_tokens) × P(success)<br />
          &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;+ retry_cost × P(failure) × cascade_depth
        </code>
        <p className="text-xs text-slate-500 mt-2">
          P(failure) = 1 − mean_score; cascade_depth = 3; retry_cost = one Haiku fallback call. A model
          wrong 60% of the time pays that retry three times over — why the lowest sticker price often isn't cheapest.
        </p>
      </div>

      <ELI5Panel
        dataSummary={[
          `Monthly volume: ${monthlyVolume} tasks, split across ${tasks.length} task types (${tasks.join(', ')}).`,
          `CACR routing: ${fmt$(cacr.total)}/mo, avg score ${fmtScore(cacr.meanScore)}, passes 0.70 floor on ${cacr.passingTasks}/${cacr.taskCount} tasks.`,
          `Cheapest naive (${cheapestNaive.label}): ${fmt$(cheapestNaive.total)}/mo, avg score ${fmtScore(cheapestNaive.meanScore)}, passes on ${cheapestNaive.passingTasks}/${cheapestNaive.taskCount} tasks.`,
          `Most expensive naive (${mostExpensiveNaive.label}): ${fmt$(mostExpensiveNaive.total)}/mo, avg score ${fmtScore(mostExpensiveNaive.meanScore)}, passes on ${mostExpensiveNaive.passingTasks}/${mostExpensiveNaive.taskCount} tasks.`,
          dominated.length > 0
            ? `Dominated strategies (worse than another on every axis): ${dominated.map(d => d.strategy.label).join(', ')}.`
            : 'No strictly dominated strategies at this volume.',
        ].join('\n')}
        promptHint="You are explaining cascade-aware routing economics to a non-technical engineer. In plain English, describe what 'cost of being wrong' means: per-token sticker price is misleading because a model that fails forces retry costs that compound. Compare CACR's total to the cheapest-naive and most-expensive-naive totals — quote the actual dollar amounts and accuracy numbers. Call out any dominated strategies if present. Do not use marketing phrases like 'best of both worlds', 'smart trade-off', or 'good value' — describe what the numbers show and let the reader judge."
        warning={cacr.passingTasks < cacr.taskCount
          ? `CACR routing still falls below the 0.70 accuracy floor on ${cacr.taskCount - cacr.passingTasks} of ${cacr.taskCount} task type(s) because no model in the pilot study passes the floor for those tasks. The dollar comparison here is an economic spread, not a quality endorsement.`
          : undefined}
        refreshKey={`cobw|vol=${monthlyVolume}|cacr=${cacr.total.toFixed(2)}`}
      />
    </div>
  )
}

function SpotlightCard({ title, strategy, accent }) {
  const accentMap = {
    red: { border: 'border-red-300', bg: 'bg-red-50', text: 'text-red-700' },
    amber: { border: 'border-amber-300', bg: 'bg-amber-50', text: 'text-amber-700' },
    teal: { border: 'border-teal-300', bg: 'bg-teal-50', text: 'text-teal-700' },
  }
  const a = accentMap[accent] || accentMap.teal
  return (
    <div className={`border rounded-xl p-4 ${a.bg} ${a.border}`}>
      <div className="text-xs uppercase tracking-wider font-semibold text-slate-500">{title}</div>
      <div className={`text-base font-bold mt-1 ${a.text}`}>
        {strategy.model && (
          <span className="inline-block w-2 h-2 rounded-full mr-2 align-middle"
            style={{ background: modelColor(strategy.model) }} />
        )}
        {strategy.label}
      </div>
      <div className="text-2xl font-mono font-bold text-slate-900 mt-2">
        {fmt$(strategy.total)}<span className="text-sm text-slate-500 font-sans"> / mo</span>
      </div>
      <div className="text-xs text-slate-600 mt-1">
        avg score <span className="font-mono">{fmtScore(strategy.meanScore)}</span> ·
        passes <span className="font-mono">{strategy.passingTasks}/{strategy.taskCount}</span>
      </div>
    </div>
  )
}
