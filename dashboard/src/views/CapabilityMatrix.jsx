import { useState, useEffect, useCallback } from 'react'
import ELI5Panel from '../components/ELI5Panel'
import ModelEfficiency from './ModelEfficiency'
import ModelRace from '../components/ModelRace'
import { shortLabel } from '../lib/modelLabels'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

function scoreToColor(score) {
  if (score == null) return '#F1F5F9'
  const clamped = Math.max(0, Math.min(1, score))
  const r = Math.round(clamped < 0.5 ? 220 : 220 - (clamped - 0.5) * 2 * 180)
  const g = Math.round(clamped < 0.5 ? clamped * 2 * 180 : 180)
  const b = Math.round(40)
  return `rgb(${r}, ${g}, ${b})`
}

function TooltipContent({ data }) {
  if (!data) return null
  return (
    <div className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 shadow-xl text-sm min-w-max">
      <p className="font-semibold text-white mb-1">{data.model} / {data.task}</p>
      <div className="grid grid-cols-[auto_auto] gap-x-4 gap-y-0.5 text-slate-200 whitespace-nowrap">
        <span>Score:</span>
        <span className="text-right font-mono">{data.score?.toFixed(3) ?? 'N/A'}</span>
        <span>Confidence:</span>
        <span className="text-right font-mono">{data.confidence?.toFixed(3) ?? 'N/A'}</span>
        <span>Cal R:</span>
        <span className="text-right font-mono">{data.calibration_r?.toFixed(3) ?? 'N/A'}</span>
        <span>Latency:</span>
        <span className="text-right font-mono">{data.latency != null ? `${data.latency.toFixed(0)}ms` : 'N/A'}</span>
      </div>
    </div>
  )
}

export default function CapabilityMatrix() {
  const [matrix, setMatrix] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [tooltip, setTooltip] = useState(null)

  useEffect(() => {
    fetch(`${API}/api/capability-matrix`)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.json()
      })
      .then(data => {
        if (!Array.isArray(data) || data.length === 0) {
          setError('Empty response from API')
          setLoading(false)
          return
        }
        const tasks = [...new Set(data.map(d => d.task))]
        const models = [...new Set(data.map(d => d.model))]
        const cells = data.map(d => ({
          task: d.task,
          model: d.model,
          score: d.mean_score,
          confidence: d.mean_confidence,
          calibration_r: d.calibration_r,
          latency: d.mean_latency_ms,
          passes_threshold: d.passes_threshold,
          tier: d.tier,
        }))
        setMatrix({ tasks, models, cells })
        setLoading(false)
      })
      .catch(err => { setError(err.message); setLoading(false) })
  }, [])

  const handleMouseEnter = useCallback((e, cell) => {
    const rect = e.currentTarget.getBoundingClientRect()
    const tooltipW = 220
    let left = rect.left + rect.width / 2 - tooltipW / 2
    left = Math.max(8, Math.min(left, window.innerWidth - tooltipW - 8))
    const top = rect.bottom + 8
    setTooltip({ cell, top, left })
  }, [])

  const handleMouseLeave = useCallback(() => setTooltip(null), [])

  if (loading) return <LoadingState />
  if (error) return <ErrorState message={error} />
  if (!matrix || !matrix.tasks || !matrix.models || !matrix.cells) {
    return <ErrorState message="Invalid data format from API" />
  }

  const { tasks, models, cells } = matrix

  return (
    <div>
      <div className="mb-5">
        <div className="flex items-center gap-2 text-xs uppercase tracking-wider text-teal-700 font-semibold mb-2">
          <span className="inline-block w-1.5 h-1.5 rounded-full bg-teal-500" />
          Pilot study · 8 models · 3 task types · n=30 trials each
        </div>
        <h2 className="text-3xl font-bold text-slate-900 tracking-tight">Which Model Wins What</h2>
        <p className="text-slate-600 mt-2 max-w-3xl leading-relaxed">
          Replaying the benchmark trial by trial — watch each model's rolling accuracy stabilize as the sample grows.
        </p>
      </div>

      {/* Animated model race */}
      <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm">
        <ModelRace cells={cells} />
      </div>

      {/* Raw scores — collapsed for people who want the exact numbers */}
      <details className="mt-4 group bg-white border border-slate-200 rounded-xl shadow-sm">
        <summary className="cursor-pointer list-none flex items-center justify-between gap-4 px-5 py-4 select-none">
          <div>
            <h3 className="text-lg font-bold text-slate-900 group-hover:text-teal-700 transition-colors">
              View raw scores
            </h3>
            <p className="text-sm text-slate-500 mt-0.5">
              The exact 0–1 mean score for every model × task cell. Hover for confidence, calibration and latency.
            </p>
          </div>
          <span
            aria-hidden="true"
            className="shrink-0 inline-flex h-7 w-7 items-center justify-center rounded-full border border-slate-300 text-slate-500 group-hover:border-teal-500 group-hover:text-teal-700 group-open:rotate-180 transition-all"
          >
            ▾
          </span>
        </summary>
        <div className="px-5 pb-5 border-t border-slate-100">
          <div className="overflow-x-auto pt-4">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="text-left text-xs font-semibold uppercase tracking-wider text-slate-500 p-2 min-w-[140px]">Task</th>
                  {models.map(model => (
                    <th key={model} className="text-center text-xs font-semibold uppercase tracking-wider text-slate-500 p-2 min-w-[80px]">
                      <span className="block truncate max-w-[100px]" title={model}>{shortLabel(model)}</span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {tasks.map(task => (
                  <tr key={task}>
                    <td className="text-sm text-slate-800 p-2 font-medium">{task}</td>
                    {models.map(model => {
                      const cell = cells.find(c => c.task === task && c.model === model)
                      const score = cell?.score
                      const isHovered = tooltip?.cell?.task === task && tooltip?.cell?.model === model
                      return (
                        <td key={model} className="p-1">
                          <div
                            className="cursor-pointer rounded-md h-12 flex items-center justify-center transition-all"
                            style={{
                              backgroundColor: scoreToColor(score),
                              opacity: isHovered ? 1 : 0.85,
                              transform: isHovered ? 'scale(1.05)' : 'scale(1)',
                              boxShadow: isHovered ? '0 4px 12px rgba(15, 23, 42, 0.12)' : 'none',
                            }}
                            onMouseEnter={(e) => cell && handleMouseEnter(e, cell)}
                            onMouseLeave={handleMouseLeave}
                          >
                            <span className="text-xs font-mono font-bold text-white drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)]">
                              {score != null ? score.toFixed(2) : '—'}
                            </span>
                          </div>
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>

            <div className="flex items-center justify-center gap-2 mt-6 text-xs text-slate-500">
              <span className="font-mono">0.0</span>
              <div className="flex h-3 w-48 rounded overflow-hidden border border-slate-200">
                {Array.from({ length: 20 }, (_, i) => (
                  <div key={i} className="flex-1" style={{ backgroundColor: scoreToColor(i / 19) }} />
                ))}
              </div>
              <span className="font-mono">1.0</span>
            </div>
          </div>

          <ELI5Panel
            dataSummary={cells.map(c => `${c.model} on ${c.task}: score=${c.score?.toFixed(2)}, latency=${c.latency?.toFixed(0)}ms, passes=${c.passes_threshold}`).join('\n')}
            promptHint="You are explaining a capability matrix to a non-technical engineer. Explain which models are strong and weak on which tasks. Call out any low scores specifically and explain what that means for someone building a multi-step AI pipeline in production."
          />
        </div>
      </details>

      {/* Fixed-position tooltip rendered outside the table flow */}
      {tooltip && (
        <div className="fixed z-[9999] pointer-events-none" style={{ top: tooltip.top, left: tooltip.left }}>
          <TooltipContent data={tooltip.cell} />
        </div>
      )}

      {/* ── Cost-Normalized Efficiency ────────────────────────────────── */}
      <section className="mt-12 pt-8 border-t border-slate-200">
        <div className="mb-6">
          <div className="flex items-center gap-2 text-xs uppercase tracking-wider text-indigo-600 font-semibold mb-2">
            <span className="inline-block w-1.5 h-1.5 rounded-full bg-indigo-500" />
            Score ÷ Cost
          </div>
          <h3 className="text-2xl font-bold text-slate-900 tracking-tight">Cost-Normalized Efficiency</h3>
          <p className="text-slate-600 mt-2 max-w-3xl leading-relaxed">
            The same models, scored per dollar (mean score ÷ expected cost). Higher bars = more raw
            accuracy per dollar. One honest limitation: this ratio is risk-blind — it credits a
            confident wrong answer exactly like a correct one. A truly risk-adjusted metric would
            dock each model for its silent-failure rate (see the
            <span className="font-medium text-slate-700"> Cost of Being Wrong</span> tab). Read these
            bars as accuracy-per-dollar, not safety-per-dollar.
          </p>
        </div>
        <ModelEfficiency />
      </section>
    </div>
  )
}

function LoadingState() {
  return (
    <div className="flex items-center justify-center h-64">
      <div className="text-center max-w-sm px-6">
        <div className="animate-pulse text-slate-700 text-sm font-medium">Loading the pilot-study scores…</div>
        <div className="text-xs text-slate-500 mt-1.5 leading-relaxed">
          Pulling 360 trial results — 8 models × 3 task types × n=30.
        </div>
      </div>
    </div>
  )
}

function ErrorState({ message }) {
  return (
    <div className="flex items-center justify-center h-64">
      <div className="bg-red-50 border border-red-200 rounded-lg px-6 py-4 text-red-700 text-sm">
        Failed to load data: {message}
      </div>
    </div>
  )
}
