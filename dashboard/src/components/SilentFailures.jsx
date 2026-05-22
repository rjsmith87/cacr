import { useState, useEffect } from 'react'
import { shortLabel } from '../lib/modelLabels'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

// A "silent failure" = the model self-reported high confidence on an
// answer that actually scored as wrong.
const HIGH_CONF = 8      // self-reported confidence, 1-10
const WRONG_SCORE = 0.5  // 0-1 grade; below this is "wrong more than right"

function barTone(rate) {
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

  if (loading) return <p className="text-sm text-slate-500 py-3">Loading per-call confidence data…</p>
  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-lg px-4 py-3 text-sm text-red-700">
        Could not load calibration data: {error}
      </div>
    )
  }

  // Aggregate per model from real per-call calibration points.
  const byModel = {}
  for (const p of data) {
    if (p.confidence_score == null || p.score == null) continue
    const m = p.model || 'unknown'
    if (!byModel[m]) byModel[m] = { total: 0, confWrong: 0 }
    byModel[m].total += 1
    if (p.confidence_score >= HIGH_CONF && p.score < WRONG_SCORE) byModel[m].confWrong += 1
  }
  const rows = Object.entries(byModel)
    .map(([model, d]) => ({ model, ...d, rate: d.total ? d.confWrong / d.total : 0 }))
    .sort((a, b) => b.rate - a.rate)

  if (rows.length === 0) return <p className="text-sm text-slate-500 py-3">No per-call data available.</p>

  return (
    <div className="pt-1">
      <div className="space-y-2.5">
        {rows.map(r => {
          const tone = barTone(r.rate)
          return (
            <div key={r.model} className="flex items-center gap-3">
              <span className="w-24 sm:w-28 shrink-0 text-xs font-mono text-slate-700 truncate">
                {shortLabel(r.model)}
              </span>
              <div className="flex-1 bg-slate-100 rounded-full h-3 overflow-hidden">
                <div className={`h-full ${tone.bar} transition-all`}
                  style={{ width: `${Math.min(100, r.rate * 100)}%` }} />
              </div>
              <span className="w-24 shrink-0 text-right text-xs">
                <span className={`font-mono font-bold ${tone.text}`}>{(r.rate * 100).toFixed(1)}%</span>
                <span className="text-slate-400 font-mono"> · {r.confWrong}/{r.total}</span>
              </span>
            </div>
          )
        })}
      </div>
      <p className="text-[11px] text-slate-500 mt-3">
        Silent failure = self-reported confidence ≥ {HIGH_CONF} with an actual score
        below {WRONG_SCORE.toFixed(2)}. Pooled across 3 task types; bar = share of all
        the model's calls, n shown per model.
      </p>
    </div>
  )
}
