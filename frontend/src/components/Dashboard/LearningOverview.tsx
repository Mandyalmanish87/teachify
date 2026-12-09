import { BookOpenCheck, FileText, Layers } from 'lucide-react'
import type { LearningOverviewStats } from '../../types/dashboard'

interface LearningOverviewProps {
  stats: LearningOverviewStats
  loading: boolean
}

export function LearningOverview({ stats, loading }: LearningOverviewProps) {
  const cards = [
    {
      label: 'Total documents',
      value: stats.totalDocuments,
      hint: 'Stored in local SQLite library',
      icon: FileText,
      accent: 'text-[#e07a5f]',
    },
    {
      label: 'Generated lessons',
      value: stats.generatedLessons,
      hint: 'Verified & page-grounded paths',
      icon: BookOpenCheck,
      accent: 'text-emerald-400',
    },
    {
      label: 'Available topics',
      value: stats.availableTopics,
      hint: 'Structured units ready to study',
      icon: Layers,
      accent: 'text-sky-400',
    },
  ]

  return (
    <section aria-label="Learning overview" className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      {cards.map((card) => {
        const Icon = card.icon
        return (
          <div
            key={card.label}
            className="rounded-xl border border-slate-800 bg-[#121a29] p-5 transition-colors hover:border-slate-700"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] tracking-wider uppercase text-slate-400">
                {card.label}
              </span>
              <Icon className={`h-4 w-4 shrink-0 ${card.accent}`} />
            </div>

            {loading ? (
              <div className="mt-3 h-8 w-16 animate-pulse rounded bg-slate-800" />
            ) : (
              <strong className="mt-2 block text-3xl font-semibold tracking-tight text-slate-100">
                {card.value}
              </strong>
            )}

            <p className="mt-1 mb-0 text-xs text-slate-400">{card.hint}</p>
          </div>
        )
      })}
    </section>
  )
}
