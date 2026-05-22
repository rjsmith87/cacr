import { useState, useEffect, useMemo } from 'react'
import { shortLabel, modelPricing } from '../lib/modelLabels'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const ROW_H = 52              // px per bar row, including gap
const ANIM = '380ms ease-out'
const TICK_MS = 60            // playback tick
const SPEEDS = [1, 2, 5, 10]  // calls advanced per tick
const TASKS = ['CodeReview', 'SecurityVuln', 'CodeSummarization']
const FILTERS = ['All', ...TASKS]

function barColor(v) {
  if (v == null) return '#cbd5e1'
  if (v < 0.5) return '#ef4444'   // red
  if (v < 0.7) return '#f59e0b'   // amber
  return '#10b981'                // green
}

function priceLabel(model) {
  const p = modelPricing(model)
  return p ? `$${p.in.toFixed(2)} / $${p.out.toFixed(2)} per MTok` : null
}

// Animated re-sorting bar chart. `rows` is [{model, value, count}] in a
// STABLE model order; rank (value-descending) drives translateY so the
// re-sort slides instead of snapping.
function RaceBars({ rows }) {
  const ranked = [...rows].sort((a, b) => (b.value ?? -1) - (a.value ?? -1))
  return (
    <div className="relative" style={{ height: rows.length * ROW_H }}>
      {rows.map(r => {
        const pct = r.value == null ? 0 : Math.max(0, Math.min(100, r.value * 100))
        const rank = ranked.indexOf(r)
        const price = priceLabel(r.model)
        return (
          <div
            key={r.model}
            className="absolute left-0 right-0 flex items-center gap-3"
            style={{
              top: 0, height: ROW_H,
              transform: `translateY(${rank * ROW_H}px)`,
              transition: `transform ${ANIM}`,
            }}
          >
            <div className="w-32 sm:w-44 shrink-0 text-right">
              <div className="text-sm font-semibold text-slate-800 font-mono leading-tight">
                {shortLabel(r.model)}
              </div>
              {price && <div className="text-[10px] text-slate-400 leading-tight">{price}</div>}
            </div>
            <div className="flex-1 relative h-8 bg-slate-100 rounded-md overflow-hidden">
              <div
                className="absolute inset-y-0 left-0 rounded-md flex items-center justify-end px-2"
                style={{
                  width: `${pct}%`,
                  backgroundColor: barColor(r.value),
                  transition: `width ${ANIM}, background-color ${ANIM}`,
                }}
              >
                {r.value != null && (
                  <span className="text-xs font-mono font-bold text-white">{r.value.toFixed(2)}</span>
                )}
              </div>
            </div>
            <div className="w-12 shrink-0 text-right text-[11px] font-mono text-slate-400">
              n={r.count}
            </div>
          </div>
        )
      })}
    </div>
  )
}

// ── Replay race ───────────────────────────────────────────────────────
export default function ModelRace({ cells }) {
  const [replay, setReplay] = useState(null)   // array of per-call records
  const [failed, setFailed] = useState(false)
  const [frame, setFrame] = useState(0)        // calls consumed
  const [playing, setPlaying] = useState(true)
  const [speed, setSpeed] = useState(2)        // auto-play at 2x
  const [filter, setFilter] = useState('All')

  // Fetch the chronological per-call replay feed.
  useEffect(() => {
    fetch(`${API}/api/results/replay`)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.json()
      })
      .then(d => {
        if (d && d.error) throw new Error(d.error)
        setReplay(Array.isArray(d) ? d : [])
      })
      .catch(() => setFailed(true))
  }, [])

  const total = replay ? replay.length : 0
  const atEnd = total > 0 && frame >= total

  // Playback clock. The interval only advances frame; once frame hits
  // total the effect re-runs and no new interval is created.
  useEffect(() => {
    if (!playing || !replay || frame >= replay.length) return
    const id = setInterval(() => {
      setFrame(f => Math.min(replay.length, f + speed))
    }, TICK_MS)
    return () => clearInterval(id)
  }, [playing, speed, replay, frame])

  // Models — from the full feed so all 8 bars exist from frame 0.
  const models = useMemo(
    () => (replay ? [...new Set(replay.map(c => c.model))] : []),
    [replay],
  )

  // Rolling accuracy per model over the first `frame` calls, under the
  // current task filter.
  const rows = useMemo(() => {
    if (!replay) return []
    const acc = {}
    for (let i = 0; i < frame; i++) {
      const c = replay[i]
      if (!acc[c.model]) acc[c.model] = { allSum: 0, allCount: 0, tasks: {} }
      const a = acc[c.model]
      a.allSum += c.score; a.allCount += 1
      if (!a.tasks[c.task]) a.tasks[c.task] = { sum: 0, count: 0 }
      a.tasks[c.task].sum += c.score; a.tasks[c.task].count += 1
    }
    return models.map(m => {
      const a = acc[m]
      if (!a) return { model: m, value: null, count: 0 }
      if (filter === 'All') {
        return { model: m, value: a.allCount ? a.allSum / a.allCount : null, count: a.allCount }
      }
      const t = a.tasks[filter]
      return { model: m, value: t && t.count ? t.sum / t.count : null, count: t ? t.count : 0 }
    })
  }, [replay, frame, filter, models])

  // ── Static fallback if the replay feed is unreachable ───────────────
  if (failed) {
    const fmodels = [...new Set((cells || []).map(c => c.model))]
    const fRows = finalRows(cells, fmodels, filter)
    return (
      <div>
        <div className="flex flex-wrap items-center gap-2 mb-3">
          {FILTERS.map(f => (
            <FilterButton key={f} label={f} active={filter === f} onClick={() => setFilter(f)} />
          ))}
        </div>
        <p className="text-xs text-amber-600 mb-3">
          Live replay feed unavailable — showing final benchmark results.
        </p>
        <RaceBars rows={fRows} />
      </div>
    )
  }

  if (!replay) {
    return <p className="text-sm text-slate-500 py-8">Loading the benchmark replay…</p>
  }

  const last = frame > 0 ? replay[frame - 1] : null
  const logEntries = replay.slice(Math.max(0, frame - 8), frame).reverse()

  return (
    <div>
      {/* Controls */}
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <button
          type="button"
          onClick={() => {
            if (atEnd) { setFrame(0); setPlaying(true) }
            else setPlaying(p => !p)
          }}
          className="px-3 py-1.5 rounded-lg text-sm font-semibold bg-teal-600 text-white hover:bg-teal-700 transition-colors min-w-[5.5rem]"
        >
          {atEnd ? '↻ Replay' : playing ? '⏸ Pause' : '▶ Play'}
        </button>
        <div className="flex items-center gap-1">
          {SPEEDS.map(s => (
            <button
              key={s}
              type="button"
              onClick={() => setSpeed(s)}
              className={`px-2.5 py-1.5 rounded-md text-xs font-semibold transition-colors ${
                speed === s
                  ? 'bg-slate-800 text-white'
                  : 'bg-white text-slate-500 border border-slate-300 hover:border-slate-400'
              }`}
            >
              {s}x
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => setFrame(total)}
          className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-white text-slate-600 border border-slate-300 hover:border-teal-400 hover:text-teal-700 transition-colors"
        >
          Skip to end
        </button>
        <div className="flex flex-wrap items-center gap-1 sm:ml-auto">
          {FILTERS.map(f => (
            <FilterButton key={f} label={f} active={filter === f} onClick={() => setFilter(f)} />
          ))}
        </div>
      </div>

      {/* Counter + just-resolved */}
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 mb-3 text-sm">
        <span className="font-mono font-bold text-slate-900">
          Call {frame} of {total}
        </span>
        {last && (
          <span className="text-slate-500">
            just resolved:{' '}
            <span className="font-mono text-slate-700">
              {shortLabel(last.model)} · {last.task} · score {last.score?.toFixed(2)} · conf{' '}
              {last.confidence_score ?? '—'}
            </span>
          </span>
        )}
        {atEnd && <span className="text-xs text-emerald-700 font-semibold">final ranking</span>}
      </div>

      {/* The race */}
      <RaceBars rows={rows} />

      {/* Call log */}
      <div className="mt-4 border-t border-slate-100 pt-3">
        <div className="text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1.5">
          Call log
        </div>
        <div className="space-y-0.5 font-mono text-[11px] min-h-[7rem]">
          {logEntries.length === 0 && <div className="text-slate-400">— waiting —</div>}
          {logEntries.map((c, i) => {
            const callNum = frame - i
            return (
              <div key={`${callNum}-${c.model}-${c.task}`} className="text-slate-600">
                <span className="text-slate-400">Call {callNum}:</span>{' '}
                <span className="text-slate-800 font-semibold">{shortLabel(c.model)}</span>
                {' · '}{c.task}{' · '}
                <span style={{ color: barColor(c.score) }}>score {c.score?.toFixed(2)}</span>
                {' · conf '}{c.confidence_score ?? '—'}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

function FilterButton({ label, active, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`px-2.5 py-1.5 rounded-md text-xs font-semibold transition-colors ${
        active
          ? 'bg-teal-600 text-white'
          : 'bg-white text-slate-500 border border-slate-300 hover:border-teal-400 hover:text-teal-700'
      }`}
    >
      {label}
    </button>
  )
}

// Final-state rows derived from the aggregated capability matrix — used
// only when the live replay feed is unreachable.
function finalRows(cells, models, filter) {
  return models.map(m => {
    const mc = (cells || []).filter(c => c.model === m)
    if (filter === 'All') {
      const vals = mc.map(c => c.score).filter(s => s != null)
      return {
        model: m,
        value: vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null,
        count: vals.length * 30,
      }
    }
    const c = mc.find(x => x.task === filter)
    return { model: m, value: c?.score ?? null, count: c ? 30 : 0 }
  })
}
