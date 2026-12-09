import { useMemo, useState } from 'react'
import { BookOpenCheck, FileText, Menu, Search, User, X } from 'lucide-react'
import type { DocumentWithLessonCount, NavSection } from '../../types/dashboard'
import type { HealthStatus } from '../../types/document'
import type { LessonSummary } from '../../types/lesson'

interface HeaderBarProps {
  activeNav: NavSection
  activeDocumentTitle?: string
  searchQuery: string
  onSearchChange: (value: string) => void
  documents: DocumentWithLessonCount[]
  lessons: LessonSummary[]
  health: HealthStatus | null
  healthError: string
  onOpenMobileMenu: () => void
  onOpenDocument: (documentId: string) => void
  onOpenLesson: (documentId: string, lessonId: string) => void
}

const VIEW_META: Record<NavSection, { title: string; subtitle: string }> = {
  dashboard: {
    title: 'Dashboard',
    subtitle: 'Any PDF. Any subject. Your personal AI classroom.',
  },
  documents: {
    title: 'My Documents',
    subtitle: 'Upload PDFs and inspect extracted pages, headings, and lessons.',
  },
  studio: {
    title: 'Learning Studio',
    subtitle: 'Explore extracted document pages and build grounded learning paths.',
  },
  lessons: {
    title: 'Recent Lessons',
    subtitle: 'Resume generated study paths anchored to your source PDFs.',
  },
  settings: {
    title: 'Settings',
    subtitle: 'Local workspace connectivity and upcoming studio preferences.',
  },
}

export function HeaderBar({
  activeNav,
  activeDocumentTitle,
  searchQuery,
  onSearchChange,
  documents,
  lessons,
  health,
  healthError,
  onOpenMobileMenu,
  onOpenDocument,
  onOpenLesson,
}: HeaderBarProps) {
  const [searchFocused, setSearchFocused] = useState(false)
  const isReady = health?.status === 'ok' && health?.database === 'ok'
  const meta = VIEW_META[activeNav]
  const subtitle =
    activeNav === 'studio' && activeDocumentTitle
      ? `Active PDF: ${activeDocumentTitle}`
      : meta.subtitle

  const quickMatches = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    if (!q) return { docs: [], lessons: [] }
    return {
      docs: documents
        .filter((doc) =>
          `${doc.metadata.title} ${doc.filename} ${doc.metadata.subject}`
            .toLowerCase()
            .includes(q),
        )
        .slice(0, 4),
      lessons: lessons
        .filter((lesson) =>
          `${lesson.subject} ${lesson.document_title} ${lesson.overview}`
            .toLowerCase()
            .includes(q),
        )
        .slice(0, 4),
    }
  }, [documents, lessons, searchQuery])

  const showQuickPopover =
    searchFocused &&
    searchQuery.trim().length > 0 &&
    (activeNav === 'studio' || activeNav === 'settings')

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#0d131f]/95 px-4 py-3 backdrop-blur-sm sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            aria-label="Open navigation menu"
            onClick={onOpenMobileMenu}
            className="inline-flex cursor-pointer items-center justify-center rounded-lg border border-slate-700/80 bg-[#141d2e] p-2 text-slate-200 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f] lg:hidden"
          >
            <Menu className="h-4 w-4" />
          </button>

          <div className="min-w-0">
            <h1 className="m-0 truncate text-lg font-semibold tracking-tight text-slate-100 sm:text-xl">
              {meta.title}
            </h1>
            <p className="m-0 truncate text-xs text-slate-400">{subtitle}</p>
          </div>
        </div>

        <div className="flex w-full flex-wrap items-center justify-end gap-2.5 sm:w-auto sm:flex-nowrap">
          <div className="relative min-w-0 flex-1 sm:w-64 md:w-72 sm:flex-initial">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              aria-label="Search documents or lessons"
              value={searchQuery}
              onFocus={() => setSearchFocused(true)}
              onBlur={() => window.setTimeout(() => setSearchFocused(false), 150)}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search documents or lessons…"
              className="w-full rounded-lg border border-slate-700/80 bg-[#131c2c] py-2 pr-8 pl-9 text-xs text-slate-100 placeholder:text-slate-500 focus:border-[#e07a5f] focus:outline-none"
            />
            {searchQuery && (
              <button
                type="button"
                aria-label="Clear search"
                onClick={() => onSearchChange('')}
                className="absolute top-1/2 right-2 -translate-y-1/2 cursor-pointer rounded p-0.5 text-slate-400 hover:text-slate-200"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}

            {showQuickPopover && (
              <div className="absolute right-0 left-0 z-40 mt-1.5 rounded-lg border border-slate-700 bg-[#131c2c] p-2 shadow-xl">
                {quickMatches.docs.length === 0 && quickMatches.lessons.length === 0 ? (
                  <p className="m-0 px-2 py-2 text-xs text-slate-400">
                    No matching documents or lessons.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {quickMatches.docs.map((doc) => (
                      <button
                        key={doc.document_id}
                        type="button"
                        onMouseDown={(e) => {
                          e.preventDefault()
                          onOpenDocument(doc.document_id)
                          setSearchFocused(false)
                        }}
                        className="flex w-full cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-left text-xs text-slate-200 hover:bg-slate-800"
                      >
                        <FileText className="h-3.5 w-3.5 shrink-0 text-[#e07a5f]" />
                        <span className="truncate">{doc.metadata.title || doc.filename}</span>
                      </button>
                    ))}
                    {quickMatches.lessons.map((lesson) => (
                      <button
                        key={lesson.lesson_id}
                        type="button"
                        onMouseDown={(e) => {
                          e.preventDefault()
                          onOpenLesson(lesson.document_id, lesson.lesson_id)
                          setSearchFocused(false)
                        }}
                        className="flex w-full cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-left text-xs text-slate-200 hover:bg-slate-800"
                      >
                        <BookOpenCheck className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                        <span className="truncate">{lesson.subject}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          <div
            className="hidden items-center gap-2 rounded-lg border border-slate-700/80 bg-[#131c2c] px-2.5 py-1.5 font-mono text-[11px] text-slate-300 md:inline-flex"
            title={healthError || 'Connected to FastAPI & SQLite backend'}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                isReady
                  ? 'bg-emerald-400'
                  : healthError
                    ? 'bg-rose-400'
                    : 'animate-pulse bg-amber-400'
              }`}
            />
            <span>{isReady ? 'SQLite Ready' : healthError ? 'Offline' : 'Connecting'}</span>
          </div>

          <div
            className="inline-flex items-center gap-2 rounded-lg border border-slate-700/80 bg-[#131c2c] px-2.5 py-1.5 text-xs text-slate-200"
            title="Local workspace profile"
          >
            <span className="flex h-5 w-5 items-center justify-center rounded bg-slate-800 text-slate-300">
              <User className="h-3.5 w-3.5" />
            </span>
            <span className="hidden text-xs font-medium sm:inline">Learner</span>
          </div>
        </div>
      </div>
    </header>
  )
}
