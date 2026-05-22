import CascadeCostScenario from '../components/CascadeCostScenario'
import SilentFailures from '../components/SilentFailures'
import EconomicsAtScale from '../components/EconomicsAtScale'

// A collapsible depth section. The page's job is to land the cascade
// visualization above the fold; everything else is opt-in.
function Section({ title, teaser, defaultOpen, children }) {
  return (
    <details open={defaultOpen} className="group bg-white border border-slate-200 rounded-xl shadow-sm">
      <summary className="cursor-pointer list-none flex items-center justify-between gap-4 px-5 py-4 select-none">
        <div>
          <h3 className="text-lg font-bold text-slate-900 group-hover:text-teal-700 transition-colors">
            {title}
          </h3>
          <p className="text-sm text-slate-500 mt-0.5">{teaser}</p>
        </div>
        <span
          aria-hidden="true"
          className="shrink-0 inline-flex h-7 w-7 items-center justify-center rounded-full border border-slate-300 text-slate-500 group-hover:border-teal-500 group-hover:text-teal-700 group-open:rotate-180 transition-all"
        >
          ▾
        </span>
      </summary>
      <div className="px-5 pb-5 border-t border-slate-100">{children}</div>
    </details>
  )
}

export default function CostOfBeingWrong() {
  return (
    <div>
      {/* Compact hero — the cascade viz does the talking. */}
      <div className="mb-5">
        <div className="flex items-center gap-2 text-xs uppercase tracking-wider text-teal-700 font-semibold mb-2">
          <span className="inline-block w-1.5 h-1.5 rounded-full bg-teal-500" />
          The core thesis
        </div>
        <h2 className="text-3xl font-bold text-slate-900 tracking-tight">Cost of Being Wrong</h2>
      </div>

      {/* Above the fold: the cascade visualization + its one sentence. */}
      <CascadeCostScenario />

      {/* Below the fold: depth on demand. */}
      <div className="mt-10 space-y-4">
        <Section
          title="Silent failures"
          teaser="How often each model is confidently wrong — the failure mode confidence-based escalation can't catch."
          defaultOpen
        >
          <SilentFailures />
        </Section>

        <Section
          title="Economics at scale"
          teaser="Per-strategy monthly cost at your volume, with cascade-failure pricing."
        >
          <EconomicsAtScale />
        </Section>

        <Section
          title="Methodology and caveats"
          teaser="Sample sizes, what's modeled vs measured, and the honest limitations."
        >
          <ul className="pt-3 space-y-2.5 text-sm text-slate-600 leading-relaxed list-disc list-outside pl-5">
            <li>
              <span className="font-semibold text-slate-700">The cascade scenario is modeled.</span>{' '}
              Per-step cost is the observed 4-step pipeline total (n=10 pipelines per
              strategy) divided by 4 — real measured costs. The arrangement — a step-1
              miss forcing a full re-run — is modeled, not a single observed run.
            </li>
            <li>
              <span className="font-semibold text-slate-700">Escalation buys cost-predictability, not reliability.</span>{' '}
              On this pipeline the cheap model's step-1 accuracy is ~0.30 and the bigger
              model's ~0.40 (n=10) — no tier is reliable on this 4-step workload. That's
              a finding, not a number hidden by the visualization.
            </li>
            <li>
              <span className="font-semibold text-slate-700">The deployed router doesn't escalate on current data.</span>{' '}
              Flash Lite clears the 0.70 quality floor on every task in the pilot, so live
              escalation never fires. The scenario shows what the cost-of-being-wrong
              model implies on a workload where it would.
            </li>
            <li>
              <span className="font-semibold text-slate-700">The silent-failure metric is a proxy.</span>{' '}
              Score is a 0–1 grade, so "wrong" (&lt; 0.5) is a proxy for "missed the
              finding", not a hand-verified miss. CodeSummarization — where every model
              averages below 0.5 — contributes most of these.
            </li>
            <li>
              <span className="font-semibold text-slate-700">Self-reported confidence is uncalibrated.</span>{' '}
              The 1–10 confidence is the model's own claim and is itself unreliable.
              Logprob-based confidence extraction is the next milestone.
            </li>
            <li>
              <span className="font-semibold text-slate-700">Why not just use RouteLLM?</span>{' '}
              RouteLLM optimizes per-call quality-for-cost; CACR optimizes pipeline-level
              cost including cascade failure — different problems. A RouteLLM baseline on
              identical inputs is on the roadmap.
            </li>
            <li>
              <span className="font-semibold text-slate-700">Sample sizes.</span>{' '}
              Capability and calibration data: n=30 per (model, task), 705 graded calls.
              Pipeline comparison: n=10 per strategy. This is a pilot study —
              directional, not definitive.
            </li>
          </ul>
        </Section>
      </div>
    </div>
  )
}
