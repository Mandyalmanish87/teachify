import { ArrowRight } from 'lucide-react'

interface WelcomeHeroProps {
  hasDocuments: boolean
  hasLessons: boolean
  latestLessonTitle?: string
  latestDocumentTitle?: string
  onStartLearning: () => void
}

export function WelcomeHero({
  hasDocuments,
  hasLessons,
  latestLessonTitle,
  latestDocumentTitle,
  onStartLearning,
}: WelcomeHeroProps) {
  const contextLine = hasLessons && latestLessonTitle
    ? `Next up: ${latestLessonTitle}`
    : hasDocuments && latestDocumentTitle
      ? `Ready to study: ${latestDocumentTitle}`
      : 'Upload a PDF to generate your first guided learning path.'

  return (
    <section className="rounded-xl border border-slate-800 bg-[#121a29] p-6 shadow-sm sm:p-7">
      <div className="flex flex-col justify-between gap-5 md:flex-row md:items-center">
        <div className="min-w-0 max-w-2xl">
          <p className="m-0 font-mono text-[11px] tracking-[0.14em] text-[#e07a5f]">
            YOUR PERSONAL AI CLASSROOM
          </p>
          <h2 className="mt-2 mb-2 font-serif text-2xl font-medium tracking-tight text-slate-50 sm:text-3xl">
            Welcome to your learning space.
          </h2>
          <p className="m-0 text-sm leading-relaxed text-slate-300">
            Continue exploring your documents, build understanding and learn at your own pace.
          </p>
          <p className="mt-2.5 mb-0 font-mono text-xs text-slate-400">{contextLine}</p>
        </div>

        <div className="shrink-0">
          <button
            type="button"
            onClick={onStartLearning}
            className="inline-flex w-full cursor-pointer items-center justify-center gap-2 rounded-lg bg-[#e07a5f] px-5 py-3 text-sm font-semibold text-slate-950 transition-colors hover:bg-[#ea8c73] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f] focus-visible:ring-offset-2 focus-visible:ring-offset-[#121a29] md:w-auto"
          >
            <span>Start Learning</span>
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>
    </section>
  )
}
