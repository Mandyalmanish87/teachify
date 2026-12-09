import { AlertCircle, ArrowRight, BookOpenCheck, RefreshCw } from 'lucide-react'
import type { LessonSummary } from '../../types/lesson'
import { formatShortDate } from '../../utils/format'

interface RecentLessonsViewProps {
  lessons: LessonSummary[]
  loading: boolean
  error: string
  searchQuery: string
  onRetry: () => void
  onExploreDocuments: () => void
  onContinueLesson: (documentId: string, lessonId: string) => void
}

export function RecentLessonsView({
  lessons,
  loading,
  error,
  searchQuery,
  onRetry,
  onExploreDocuments,
  onContinueLesson,
}: RecentLessonsViewProps) {
  const query = searchQuery.trim().toLowerCase()
  const filteredLessons = query
    ? lessons.filter((lesson) =>
        `${lesson.subject} ${lesson.document_title} ${lesson.overview} ${lesson.document_type}`
          .toLowerCase()
          .includes(query),
      )
    : lessons

  return (
    <section className="rounded-xl border border-slate-800 bg-[#121a29] p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3.5">
        <div>
          <h2 className="m-0 text-base font-semibold text-slate-100">
            Recent Lessons
          </h2>
          <p className="mt-0.5 mb-0 text-xs text-slate-400">
            All structured learning paths stored in SQLite across your PDF library.
          </p>
        </div>
        <span className="rounded-md border border-slate-700 bg-[#162033] px-2.5 py-1 font-mono text-[11px] text-slate-300">
          {filteredLessons.length}{' '}
          {filteredLessons.length === 1 ? 'lesson' : 'lessons'}
        </span>
      </div>

      {loading ? (
        <div className="space-y-3">
          {[0, 1, 2].map((idx) => (
            <div
              key={idx}
              className="h-28 animate-pulse rounded-lg border border-slate-800 bg-[#162033]"
            />
          ))}
        </div>
      ) : error ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-500/30 bg-rose-950/30 p-4 text-xs text-rose-200"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-rose-400/40 bg-rose-900/40 px-3 py-1.5 font-medium text-rose-100 hover:bg-rose-900/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      ) : filteredLessons.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-700 bg-[#0f1623] p-8 text-center">
          <BookOpenCheck className="mx-auto h-7 w-7 text-slate-500" />
          <p className="mt-2.5 mb-1 text-sm font-medium text-slate-200">
            {query
              ? `No lessons match "${searchQuery.trim()}"`
              : 'No lessons generated yet'}
          </p>
          <p className="m-0 text-xs text-slate-400">
            {query
              ? 'Try another keyword to find generated subjects or source documents.'
              : 'Select any PDF from My Documents and generate a structured learning path.'}
          </p>
          {!query && (
            <button
              type="button"
              onClick={onExploreDocuments}
              className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#e07a5f] px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-[#ea8c73] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
            >
              Explore Documents
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {filteredLessons.map((lesson) => (
            <article
              key={lesson.lesson_id}
              className="flex flex-col justify-between gap-4 rounded-lg border border-slate-800 bg-[#162033] p-4 transition-colors hover:border-slate-700 sm:flex-row sm:items-center"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded border border-slate-700 bg-[#101826] px-1.5 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                    {lesson.document_type.replace(/_/g, ' ')}
                  </span>
                  <span className="font-mono text-[11px] text-slate-400">
                    {lesson.topic_count}{' '}
                    {lesson.topic_count === 1 ? 'topic' : 'topics'}
                  </span>
                  <span className="font-mono text-[11px] text-slate-500">·</span>
                  <span className="font-mono text-[11px] text-slate-400">
                    Created {formatShortDate(lesson.created_at)}
                  </span>
                </div>

                <h3 className="mt-1.5 mb-1 truncate text-sm font-semibold text-slate-100">
                  {lesson.subject}
                </h3>

                {lesson.overview && (
                  <p className="mt-0 mb-1.5 line-clamp-2 text-xs leading-relaxed text-slate-400">
                    {lesson.overview}
                  </p>
                )}

                <p className="m-0 truncate font-mono text-[11px] text-slate-400">
                  Document: {lesson.document_title}
                </p>
              </div>

              <button
                type="button"
                onClick={() =>
                  onContinueLesson(lesson.document_id, lesson.lesson_id)
                }
                className="inline-flex shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-[#e07a5f] px-3.5 py-2 text-xs font-semibold text-slate-950 transition-colors hover:bg-[#ea8c73] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
              >
                <span>Continue Learning</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
