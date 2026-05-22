import { useState, useEffect } from 'react'
import { shortLabel, modelPricing } from '../lib/modelLabels'

// Task buttons, labelled with the raw task keys the rest of the app uses.
const TASKS = ['CodeReview', 'SecurityVuln', 'CodeSummarization']

// Autoplay walks all three tasks (2s each) then settles on CodeReview.
const SEQUENCE = ['CodeReview', 'SecurityVuln', 'CodeSummarization', 'CodeReview']

const ROW_H = 52  // px per bar row, including vertical gap
const ANIM = '380ms ease-out'

function barColor(score) {
  if (score == null) return '#cbd5e1'
  if (score < 0.5) return '#ef4444'   // red
  if (score < 0.7) return '#f59e0b'   // amber
  return '#10b981'                    // green
}

function priceLabel(model) {
  const p = modelPricing(model)
  if (!p) return null
  return `$${p.in.toFixed(2)} / $${p.out.toFixed(2)} per MTok`
}

// Animated bar race: pick a task, the bars resize to the new scores and
// re-sort so the winner rises to the top. Rows keep a fixed DOM order
// and move via translateY, so the re-sort animates instead of snapping.
export default function ModelRace({ cells }) {
  const [seqIdx, setSeqIdx] = useState(0)
  const [manualTask, setManualTask] = useState(null)

  const task = manualTask ?? SEQUENCE[seqIdx]
  // Autoplaying until the user picks a task or the sequence finishes.
  const autoplaying = manualTask == null && seqIdx < SEQUENCE.length - 1

  useEffect(() => {
    if (manualTask != null) return            // user took over
    if (seqIdx >= SEQUENCE.length - 1) return  // sequence finished
    const t = setTimeout(() => setSeqIdx(i => i + 1), 2000)
    return () => clearTimeout(t)
  }, [manualTask, seqIdx])

  const pick = (t) => setManualTask(t)

  // Fixed model order for the DOM; rank (score-descending) drives the
  // vertical position via transform so re-sorting animates.
  const models = [...new Set(cells.map(c => c.model))]
  const scoreOf = (model, t) => {
    const c = cells.find(x => x.model === model && x.task === t)
    return c && c.score != null ? c.score : null
  }
  const ranked = [...models].sort(
    (a, b) => (scoreOf(b, task) ?? -1) - (scoreOf(a, task) ?? -1),
  )

  return (
    <div>
      {/* Task buttons */}
      <div className="flex flex-wrap items-center gap-2 mb-5">
        {TASKS.map(t => {
          const active = task === t
          return (
            <button
              key={t}
              type="button"
              onClick={() => pick(t)}
              className={`px-4 py-2 rounded-lg text-sm font-semibold transition-colors ${
                active
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'bg-white text-slate-600 border border-slate-300 hover:border-teal-400 hover:text-teal-700'
              }`}
            >
              {t}
            </button>
          )
        })}
        {autoplaying && (
          <span className="text-xs text-slate-400 ml-1">auto-playing — click any task</span>
        )}
      </div>

      {/* The race */}
      <div className="relative" style={{ height: models.length * ROW_H }}>
        {models.map(model => {
          const score = scoreOf(model, task)
          const pct = score == null ? 0 : Math.max(0, Math.min(100, score * 100))
          const rank = ranked.indexOf(model)
          const price = priceLabel(model)
          return (
            <div
              key={model}
              className="absolute left-0 right-0 flex items-center gap-3"
              style={{
                top: 0,
                height: ROW_H,
                transform: `translateY(${rank * ROW_H}px)`,
                transition: `transform ${ANIM}`,
              }}
            >
              <div className="w-36 sm:w-48 shrink-0 text-right">
                <div className="text-sm font-semibold text-slate-800 font-mono leading-tight">
                  {shortLabel(model)}
                </div>
                {price && (
                  <div className="text-[10px] text-slate-400 leading-tight">{price}</div>
                )}
              </div>
              <div className="flex-1 relative h-8 bg-slate-100 rounded-md overflow-hidden">
                <div
                  className="absolute inset-y-0 left-0 rounded-md flex items-center justify-end px-2"
                  style={{
                    width: `${pct}%`,
                    backgroundColor: barColor(score),
                    transition: `width ${ANIM}, background-color ${ANIM}`,
                  }}
                >
                  <span className="text-xs font-mono font-bold text-white">
                    {score == null ? '—' : score.toFixed(2)}
                  </span>
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
