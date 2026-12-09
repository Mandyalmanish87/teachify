import { ArrowUpRight, Compass, FileUp, PlayCircle } from 'lucide-react'

interface QuickActionsProps {
  hasDocuments: boolean
  hasLessons: boolean
  onUploadPdf: () => void
  onExploreDocuments: () => void
  onContinueLearning: () => void
}

export function QuickActions({
  hasDocuments,
  hasLessons,
  onUploadPdf,
  onExploreDocuments,
  onContinueLearning,
}: QuickActionsProps) {
  const actions = [
    {
      title: 'Upload a PDF',
      description: 'Import textbooks, slides, papers, or notes to extract text and headings.',
      cta: 'Choose PDF',
      icon: FileUp,
      accentBg: 'bg-[#e07a5f]/15 text-[#e07a5f] border-[#e07a5f]/25',
      onClick: onUploadPdf,
    },
    {
      title: 'Explore Documents',
      description: hasDocuments
        ? 'Browse indexed PDFs, inspect sections, and read extracted pages.'
        : 'View your document library once you upload a PDF.',
      cta: 'Browse Library',
      icon: Compass,
      accentBg: 'bg-sky-500/10 text-sky-400 border-sky-400/20',
      onClick: onExploreDocuments,
    },
    {
      title: 'Continue Learning',
      description: hasLessons
        ? 'Jump straight back into your latest page-grounded learning path.'
        : hasDocuments
          ? 'Open an uploaded PDF in Studio to generate your first lesson.'
          : 'Upload a PDF first to unlock AI-guided learning paths.',
      cta: hasLessons ? 'Resume Path' : hasDocuments ? 'Open Studio' : 'Upload First',
      icon: PlayCircle,
      accentBg: 'bg-emerald-500/10 text-emerald-400 border-emerald-400/20',
      onClick: onContinueLearning,
    },
  ]

  return (
    <section aria-label="Quick actions" className="grid grid-cols-1 gap-4 md:grid-cols-3">
      {actions.map((action) => {
        const Icon = action.icon
        return (
          <button
            key={action.title}
            type="button"
            onClick={action.onClick}
            className="group flex cursor-pointer flex-col justify-between rounded-xl border border-slate-800 bg-[#121a29] p-5 text-left transition-colors hover:border-slate-700 hover:bg-[#162033] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
          >
            <div>
              <div className="flex items-center justify-between gap-2">
                <span
                  className={`inline-flex h-9 w-9 items-center justify-center rounded-lg border ${action.accentBg}`}
                >
                  <Icon className="h-4 w-4" />
                </span>
                <ArrowUpRight className="h-4 w-4 text-slate-500 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-slate-300" />
              </div>
              <h3 className="mt-4 mb-1 text-base font-semibold text-slate-100">
                {action.title}
              </h3>
              <p className="m-0 text-xs leading-relaxed text-slate-400">
                {action.description}
              </p>
            </div>
            <span className="mt-4 inline-block font-mono text-[11px] font-medium text-slate-300 group-hover:text-[#e07a5f]">
              {action.cta}
            </span>
          </button>
        )
      })}
    </section>
  )
}
