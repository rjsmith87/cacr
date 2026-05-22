import { useState, useEffect } from 'react'
import { shortLabel } from '../lib/modelLabels'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

// A "silent failure" = the model self-reported high confidence on an
// answer that actually scored as wrong. Both thresholds are stated in
// the UI so the reader can judge them.
const HIGH_CONF = 8      // self-reported confidence, 1-10 scale
const WRONG_SCORE = 0.5  // 0-1 grade; below this is "wrong more than right"

function rateTone(rate) {
  if (rate >= 0.2) return { bar: 'bg-red-500', text: 'text-red-700' }
  if (rate >= 0.1) return { bar: 'bg-amber-500', text: 'text-amber-700' }
  return { bar: 'bg-slate-400', text: 'text-slate-600' }
}

export default function SilentFailures() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetch(`${API}/api/calibration`)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.json()
      })
      .then(d => {
        setData(Array.isArray(d) ? d : d?.points || [])
        setLoading(false)
      })
      .catch(err => { setError(err.message); setLoading(false) })
  }, [])

  if (loading) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-6 text-sm text-slate-500 shadow-sm">
        Loading per-call confidence data…
      </div>
    )
  }
  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-sm text-red-700">
        Could not load calibration data: {error}
      </div>
    )
  }

  // Aggregate per model. Each calibration point is one graded call with a
  // self-reported confidence — real per-call data, no modeling.
  const byModel = {}
  for (const p of data) {
    if (p.confidence_score == null || p.score == null) continue
    const m = p.model || 'unknown'
    if (!byModel[m]) byModel[m] = { total: 0, highConf: 0, confWrong: 0 }
    byModel[m].total += 1
    if (p.confidence_score >= HIGH_CONF) {
      byModel[m].highConf += 1
      if (p.score < WRONG_SCORE) byModel[m].confWrong += 1
    }
  }

  const rows = Object.entries(byModel)
    .map(([model, d]) => ({
      model,
      ...d,
      silentRate: d.total > 0 ? d.confWrong / d.total : 0,
      condRate: d.highConf > 0 ? d.confWrong / d.highConf : 0,
    }))
    .sort((a, b) => b.silentRate - a.silentRate)

  if (rows.length === 0) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-6 text-sm text-slate-500 shadow-sm">
        No per-call confidence data available.
      </div>
    )
  }

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm">
      <div className="space-y-3">
        {rows.map(r => {
          const tone = rateTone(r.silentRate)
          return (
            <div key={r.model}>
              <div className="flex items-baseline justify-between gap-3 mb-1">
                <span className="text-sm font-medium text-slate-800 font-mono">
                  {shortLabel(r.model)}
                </span>
                <span className="text-xs text-slate-500">
                  <span className={`font-mono font-bold ${tone.text}`}>
                    {(r.silentRate * 100).toFixed(1)}%
                  </span>{' '}
                  silent-failure rate
                </span>
              </div>
              <div className="bg-slate-100 rounded-full h-2.5 overflow-hidden">
                <div
                  className={`h-full ${tone.bar} transition-all`}
                  style={{ width: `${Math.min(100, r.silentRate * 100)}%` }}
                />
              </div>
              <div className="text-[11px] text-slate-500 mt-1 font-mono">
                {r.confWrong} confidently-wrong / {r.total} calls
                {r.highConf > 0 && (
                  <> · when it claimed confidence ≥ {HIGH_CONF}, it was wrong{' '}
                  {(r.condRate * 100).toFixed(0)}% of the time ({r.confWrong}/{r.highConf})</>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* Definition + honesty caveats. */}
      <div className="mt-5 pt-4 border-t border-slate-200 text-xs text-slate-500 leading-relaxed space-y-1.5">
        <p>
          <span className="font-semibold text-slate-600">Definition:</span>{' '}
          a silent failure is a call where the model self-reported confidence
          ≥ {HIGH_CONF}/10 but the answer scored below {WRONG_SCORE.toFixed(2)}{' '}
          (wrong more than right). Rate is over all of a model's calls across
          the 3 task types; n per model is shown above.
        </p>
        <p>
          <span className="font-semibold text-slate-600">Caveat — proxy metric:</span>{' '}
          score is a 0–1 grade, so this is a proxy for "missed the finding",
          not a hand-verified miss count. CodeSummarization — where every
          model averages below 0.5 — contributes most of these; a model that
          stays confident on a task it is bad at is exactly the pattern this
          measures.
        </p>
        <p>
          <span className="font-semibold text-slate-600">Caveat — uncalibrated signal:</span>{' '}
          confidence here is the model's self-reported 1–10 score, which is
          itself unreliable. Logprob-based confidence extraction is the next
          milestone; until then, treat these self-reported numbers as
          uncalibrated.
        </p>
      </div>
    </div>
  )
}
