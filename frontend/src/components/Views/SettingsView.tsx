import { Database, Lock, RefreshCw, Server, Sparkles } from 'lucide-react'
import type { HealthStatus } from '../../types/document'

interface SettingsViewProps {
  health: HealthStatus | null
  healthError: string
  onRefreshHealth: () => void
}

const UPCOMING_PREFERENCES = [
  {
    name: 'Interactive Tutor Pacing',
    description:
      'Step-by-step adaptive questioning, hints, and explanation depth controls.',
    milestone: 'Day 8 · Upcoming',
  },
  {
    name: 'Whiteboard & Equation Preferences',
    description:
      'tldraw board layout, KaTeX notation zoom, and Plotly graph themes.',
    milestone: 'Days 10–12 · Upcoming',
  },
  {
    name: 'Lecture Voice & Narration',
    description:
      'Audio voice selection and playback speed for synchronized board lectures.',
    milestone: 'Days 13–15 · Upcoming',
  },
] as const

export function SettingsView({
  health,
  healthError,
  onRefreshHealth,
}: SettingsViewProps) {
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <section className="rounded-xl border border-slate-800 bg-[#121a29] p-5 sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3.5">
          <div className="flex items-center gap-2">
            <Server className="h-4 w-4 text-[#e07a5f]" />
            <h2 className="m-0 text-base font-semibold text-slate-100">
              Workspace System Status
            </h2>
          </div>
          <button
            type="button"
            onClick={onRefreshHealth}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-700 bg-[#162033] px-3 py-1.5 font-mono text-[11px] text-slate-300 transition-colors hover:border-slate-600 hover:text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Check health
          </button>
        </div>

        {healthError ? (
          <div
            role="alert"
            className="rounded-lg border border-rose-500/30 bg-rose-950/30 p-4 text-xs text-rose-200"
          >
            {healthError}
          </div>
        ) : (
          <dl className="m-0 space-y-3 text-xs">
            <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#162033] px-3.5 py-2.5">
              <dt className="text-slate-400">Backend API</dt>
              <dd className="m-0 font-mono text-emerald-300">
                {health ? `${health.status} (${health.app} v${health.version})` : 'Checking...'}
              </dd>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#162033] px-3.5 py-2.5">
              <dt className="flex items-center gap-1.5 text-slate-400">
                <Database className="h-3.5 w-3.5 text-sky-400" />
                Persistence
              </dt>
              <dd className="m-0 font-mono text-slate-200">
                {health ? `SQLite · ${health.database}` : 'Checking...'}
              </dd>
            </div>
            <div className="flex items-start justify-between gap-4 rounded-lg border border-slate-800 bg-[#162033] px-3.5 py-2.5">
              <dt className="flex items-center gap-1.5 text-slate-400">
                <Lock className="h-3.5 w-3.5 text-amber-400" />
                AI Credentials
              </dt>
              <dd className="m-0 text-right text-slate-300">
                Managed strictly on the backend (.env); never exposed in React.
              </dd>
            </div>
          </dl>
        )}
      </section>

      <section className="rounded-xl border border-slate-800 bg-[#121a29] p-5 sm:p-6">
        <div className="mb-4 border-b border-slate-800 pb-3.5">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-amber-400" />
            <h2 className="m-0 text-base font-semibold text-slate-100">
              Upcoming Studio Preferences
            </h2>
          </div>
          <p className="mt-0.5 mb-0 text-xs text-slate-400">
            Interactive classroom controls will activate as future roadmap modules ship.
          </p>
        </div>

        <div className="space-y-3">
          {UPCOMING_PREFERENCES.map((item) => (
            <div
              key={item.name}
              className="rounded-lg border border-slate-800 bg-[#162033] p-3.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="m-0 text-xs font-semibold text-slate-200">
                  {item.name}
                </h3>
                <span className="rounded border border-slate-700 bg-[#101826] px-2 py-0.5 font-mono text-[10px] text-slate-400">
                  {item.milestone}
                </span>
              </div>
              <p className="mt-1.5 mb-0 text-xs leading-relaxed text-slate-400">
                {item.description}
              </p>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
