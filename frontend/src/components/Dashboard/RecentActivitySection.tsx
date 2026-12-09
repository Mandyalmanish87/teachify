import { BookOpenCheck, Clock, Compass, FilePlus2 } from 'lucide-react'
import type { ActivityEvent } from '../../types/dashboard'
import { formatDateTime } from '../../utils/format'

interface RecentActivitySectionProps {
  events: ActivityEvent[]
  loading: boolean
  onOpenEvent: (event: ActivityEvent) => void
}

export function RecentActivitySection({
  events,
  loading,
  onOpenEvent,
}: RecentActivitySectionProps) {
  return (
    <section className="rounded-xl border border-slate-800 bg-[#121a29] p-5 sm:p-6">
      <div className="mb-4 border-b border-slate-800 pb-3.5">
        <h3 className="m-0 text-base font-semibold text-slate-100">Recent Activity</h3>
        <p className="mt-0.5 mb-0 text-xs text-slate-400">
          Recorded document uploads, generated paths, and session visits.
        </p>
      </div>

      {loading ? (
        <div className="space-y-3">
          {[0, 1, 2].map((idx) => (
            <div
              key={idx}
              className="h-14 animate-pulse rounded-lg border border-slate-800 bg-[#162033]"
            />
          ))}
        </div>
      ) : events.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-700 bg-[#0f1623] p-5 text-center">
          <Clock className="mx-auto h-5 w-5 text-slate-500" />
          <p className="mt-2 mb-1 text-xs font-medium text-slate-300">No recent activity</p>
          <p className="m-0 text-[11px] text-slate-400">
            Activity appears here as you add PDFs, generate lessons, and open study paths.
          </p>
        </div>
      ) : (
        <ul className="m-0 space-y-2.5 pl-0 list-none">
          {events.slice(0, 6).map((event) => {
            const Icon =
              event.kind === 'document_added'
                ? FilePlus2
                : event.kind === 'lesson_generated'
                  ? BookOpenCheck
                  : Compass
            const iconColor =
              event.kind === 'document_added'
                ? 'text-sky-400'
                : event.kind === 'lesson_generated'
                  ? 'text-emerald-400'
                  : 'text-[#e07a5f]'

            return (
              <li key={event.id}>
                <button
                  type="button"
                  onClick={() => onOpenEvent(event)}
                  className="flex w-full cursor-pointer items-start gap-3 rounded-lg border border-slate-800/80 bg-[#162033] p-3 text-left transition-colors hover:border-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
                >
                  <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${iconColor}`} />
                  <div className="min-w-0 flex-1">
                    <p className="m-0 truncate text-xs font-medium text-slate-100">
                      {event.title}
                    </p>
                    <p className="mt-0.5 mb-0 truncate text-[11px] text-slate-400">
                      {event.subtitle}
                    </p>
                    <span className="mt-1 block font-mono text-[10px] text-slate-500">
                      {formatDateTime(event.timestamp)}
                    </span>
                  </div>
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
