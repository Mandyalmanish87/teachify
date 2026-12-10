import { useMemo, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  Bookmark,
  Clock,
  FileText,
  History,
  NotebookPen,
  Search,
  Trash2,
} from 'lucide-react'
import type {
  LessonHistoryRecord,
  LessonNoteRecord,
  SavedLessonRecord,
  SavedLessonSort,
} from '../../types/studyRecords'
import { formatShortDate } from '../../utils/format'

function formatFullTime(iso: string): string {
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return ''
  return `${formatShortDate(iso)} · ${dt.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  })}`
}

interface SavedLessonsTabProps {
  savedLessons: SavedLessonRecord[]
  loading?: boolean
  error?: string
  onOpenLesson: (record: {
    documentId: string
    lessonId: string
    curriculumId?: string | null
  }) => void
  onRemoveSaved: (savedId: string) => Promise<void>
}

export function SavedLessonsTab({
  savedLessons,
  loading = false,
  error = '',
  onOpenLesson,
  onRemoveSaved,
}: SavedLessonsTabProps) {
  const [search, setSearch] = useState('')
  const [sort, setSort] = useState<SavedLessonSort>('newest')
  const [removingId, setRemovingId] = useState<string | null>(null)

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    const base = q
      ? savedLessons.filter((item) =>
          `${item.lesson_title} ${item.document_title} ${item.subject}`
            .toLowerCase()
            .includes(q),
        )
      : [...savedLessons]
    base.sort((a, b) => {
      if (sort === 'title') {
        return a.lesson_title.localeCompare(b.lesson_title)
      }
      if (sort === 'oldest') {
        return Date.parse(a.saved_at) - Date.parse(b.saved_at)
      }
      return Date.parse(b.saved_at) - Date.parse(a.saved_at)
    })
    return base
  }, [savedLessons, search, sort])

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative min-w-[220px] flex-1 sm:max-w-sm">
          <Search className="pointer-events-none absolute top-1/2 left-3.5 h-3.5 w-3.5 -translate-y-1/2 text-[#8d9084]" />
          <input
            type="search"
            aria-label="Search saved lessons"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search saved lessons or PDFs…"
            className="w-full rounded-full border border-[#ded8ca] bg-[#fcfbf7] py-2 pr-4 pl-9 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
          />
        </div>

        <label className="inline-flex items-center gap-2 text-xs text-[#4d5247]">
          <span className="font-mono text-[10px] tracking-[0.08em] text-[#787c70] uppercase">
            Sort
          </span>
          <select
            aria-label="Sort saved lessons"
            value={sort}
            onChange={(e) => setSort(e.target.value as SavedLessonSort)}
            className="rounded-xl border border-[#ded8ca] bg-[#fcfbf7] px-3 py-1.5 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
          >
            <option value="newest">Newest Saved</option>
            <option value="oldest">Oldest Saved</option>
            <option value="title">Lesson Title (A–Z)</option>
          </select>
        </label>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-[#ebcbc2] bg-[#f8eae6] px-4 py-2.5 text-xs text-[#7e3022]"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="h-36 animate-pulse rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7]"
            />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7] p-10 text-center">
          <Bookmark className="mx-auto h-7 w-7 text-[#9c998d]" />
          <p className="mt-2.5 mb-1 text-sm font-medium text-[#2d3129]">
            {search.trim() ? `No saved lessons match "${search.trim()}"` : 'No saved lessons yet'}
          </p>
          <p className="m-0 text-xs text-[#696d61]">
            Open any lesson in the Classroom and click <strong>Save Lesson</strong> to bookmark it
            here for quick access.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {filtered.map((item) => (
            <article
              key={item.id}
              data-testid={`saved-lesson-${item.lesson_id}`}
              className="flex min-w-0 flex-col justify-between rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_8px_24px_rgba(45,42,33,0.04)] transition-colors hover:border-[#c8bfad]"
            >
              <div className="min-w-0">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-[#787c70]">
                    <span className="rounded-full bg-[#eef5ed] px-2 py-0.5 text-[#355c37] uppercase">
                      {item.lesson_source === 'curriculum_lesson' ? 'Curriculum' : 'Whiteboard'}
                    </span>
                    <span>{item.topic_count} topics</span>
                  </div>
                  <button
                    type="button"
                    disabled={removingId === item.id}
                    aria-label={`Remove saved lesson ${item.lesson_title}`}
                    onClick={async () => {
                      setRemovingId(item.id)
                      try {
                        await onRemoveSaved(item.id)
                      } finally {
                        setRemovingId(null)
                      }
                    }}
                    className="cursor-pointer rounded-lg p-1.5 text-[#787c70] hover:bg-[#f8eae6] hover:text-[#7e3022] disabled:opacity-45"
                    title="Remove bookmark"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                <h3 className="mt-2 mb-1 line-clamp-2 font-serif text-lg font-medium text-[#1f241d]">
                  {item.lesson_title}
                </h3>
                <p className="m-0 truncate font-mono text-[11px] text-[#5c6155]">
                  {item.document_title}
                </p>
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[#ede8dc] pt-3">
                <span className="font-mono text-[10.5px] text-[#787c70]">
                  Saved {formatShortDate(item.saved_at)}
                </span>
                <button
                  type="button"
                  onClick={() =>
                    onOpenLesson({
                      documentId: item.document_id,
                      lessonId: item.lesson_id,
                      curriculumId: item.curriculum_id,
                    })
                  }
                  className="inline-flex min-h-[36px] cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
                >
                  <span>Open Lesson</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}

interface AllNotesTabProps {
  notes: LessonNoteRecord[]
  loading?: boolean
  error?: string
  onOpenLessonNotes: (note: LessonNoteRecord) => void
  onDeleteNote: (noteId: string) => Promise<void>
}

export function AllNotesTab({
  notes,
  loading = false,
  error = '',
  onOpenLessonNotes,
  onDeleteNote,
}: AllNotesTabProps) {
  const [search, setSearch] = useState('')
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null)

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return notes
    return notes.filter((n) =>
      `${n.title} ${n.body} ${n.lesson_title} ${n.document_title}`
        .toLowerCase()
        .includes(q),
    )
  }, [notes, search])

  return (
    <div className="space-y-4">
      <div className="relative max-w-md">
        <Search className="pointer-events-none absolute top-1/2 left-3.5 h-3.5 w-3.5 -translate-y-1/2 text-[#8d9084]" />
        <input
          type="search"
          aria-label="Search all personal notes"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search across all lesson notes…"
          className="w-full rounded-full border border-[#ded8ca] bg-[#fcfbf7] py-2 pr-4 pl-9 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
        />
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-[#ebcbc2] bg-[#f8eae6] px-4 py-2.5 text-xs text-[#7e3022]"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {[0, 1].map((i) => (
            <div
              key={i}
              className="h-36 animate-pulse rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7]"
            />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7] p-10 text-center">
          <NotebookPen className="mx-auto h-7 w-7 text-[#9c998d]" />
          <p className="mt-2.5 mb-1 text-sm font-medium text-[#2d3129]">
            {search.trim() ? `No notes match "${search.trim()}"` : 'No personal notes created yet'}
          </p>
          <p className="m-0 text-xs text-[#696d61]">
            Click <strong>Notes</strong> inside any Classroom lesson to record equations, formulas,
            or revision summaries.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {filtered.map((note) => (
            <article
              key={note.id}
              className="flex min-w-0 flex-col justify-between rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5"
            >
              <div className="min-w-0">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <span className="font-mono text-[10px] tracking-[0.08em] text-[#b85d38] uppercase">
                      {note.document_title} · {note.lesson_title}
                    </span>
                    <h3 className="mt-1 truncate font-serif text-base font-medium text-[#1f241d]">
                      {note.title}
                    </h3>
                  </div>

                  {confirmDeleteId === note.id ? (
                    <span className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        onClick={async () => {
                          await onDeleteNote(note.id)
                          setConfirmDeleteId(null)
                        }}
                        className="cursor-pointer rounded-lg bg-[#9c4c2b] px-2 py-1 text-[10.5px] font-medium text-white"
                      >
                        Confirm
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white px-2 py-1 text-[10.5px] text-[#4d5247]"
                      >
                        Cancel
                      </button>
                    </span>
                  ) : (
                    <button
                      type="button"
                      aria-label={`Delete note ${note.title}`}
                      onClick={() => setConfirmDeleteId(note.id)}
                      className="cursor-pointer rounded-lg p-1.5 text-[#787c70] hover:bg-[#f8eae6] hover:text-[#7e3022]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>

                <p className="mt-2 line-clamp-3 whitespace-pre-line text-xs leading-relaxed text-[#4d5247]">
                  {note.body.trim() || 'Empty note'}
                </p>
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[#ede8dc] pt-3">
                <span className="font-mono text-[10px] text-[#787c70]">
                  Updated {formatFullTime(note.updated_at)}
                </span>
                <button
                  type="button"
                  onClick={() => onOpenLessonNotes(note)}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#2d3b31] hover:border-[#2d3b31]"
                >
                  <FileText className="h-3.5 w-3.5" />
                  <span>Open in Lesson Notes</span>
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}

interface LessonHistoryTabProps {
  history: LessonHistoryRecord[]
  loading?: boolean
  error?: string
  onResumeLesson: (item: LessonHistoryRecord) => void
  onClearHistory: () => Promise<void>
}

export function LessonHistoryTab({
  history,
  loading = false,
  error = '',
  onResumeLesson,
  onClearHistory,
}: LessonHistoryTabProps) {
  const [confirmClear, setConfirmClear] = useState(false)
  const [clearing, setClearing] = useState(false)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="m-0 text-xs text-[#5c6155]">
          Recently opened lessons ordered by latest visit. Reopening resumes directly inside the
          classroom.
        </p>

        {history.length > 0 && (
          <div className="flex items-center gap-2">
            {confirmClear ? (
              <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#e3c3be] bg-[#fbefed] px-3 py-1.5 text-xs text-[#7e3022]">
                <span>Clear all {history.length} history entries?</span>
                <button
                  type="button"
                  disabled={clearing}
                  onClick={async () => {
                    setClearing(true)
                    try {
                      await onClearHistory()
                      setConfirmClear(false)
                    } finally {
                      setClearing(false)
                    }
                  }}
                  className="cursor-pointer rounded-lg bg-[#9c4c2b] px-2.5 py-1 text-[11px] font-medium text-white"
                >
                  Confirm Clear History
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmClear(false)}
                  className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] text-[#3c4036]"
                >
                  Cancel
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmClear(true)}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#7e3022] hover:border-[#ebcbc2] hover:bg-[#f8eae6]"
              >
                <Trash2 className="h-3.5 w-3.5" />
                <span>Clear History</span>
              </button>
            )}
          </div>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-[#ebcbc2] bg-[#f8eae6] px-4 py-2.5 text-xs text-[#7e3022]"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="space-y-2.5">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="h-20 animate-pulse rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7]"
            />
          ))}
        </div>
      ) : history.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7] p-10 text-center">
          <History className="mx-auto h-7 w-7 text-[#9c998d]" />
          <p className="mt-2.5 mb-1 text-sm font-medium text-[#2d3129]">
            No lesson history recorded yet
          </p>
          <p className="m-0 text-xs text-[#696d61]">
            Lessons you open in the Classroom automatically appear here for one-click resume.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {history.map((item) => (
            <article
              key={item.id}
              data-testid={`history-entry-${item.lesson_id}`}
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] px-5 py-4"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] text-[#787c70]">
                  <span className="rounded-full bg-[#f4f1e8] px-2 py-0.5 text-[#4d5247] uppercase">
                    {item.sub_tab}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    Last viewed {formatFullTime(item.last_accessed_at)}
                  </span>
                  <span>·</span>
                  <span>
                    {item.open_count} {item.open_count === 1 ? 'visit' : 'visits'}
                  </span>
                </div>
                <h3 className="mt-1 truncate font-serif text-base font-medium text-[#1f241d]">
                  {item.lesson_title}
                </h3>
                <p className="m-0 truncate text-xs text-[#5c6155]">
                  {item.document_title}
                  {item.topic_title ? ` · Topic: ${item.topic_title}` : ''}
                </p>
              </div>

              <button
                type="button"
                onClick={() => onResumeLesson(item)}
                className="inline-flex min-h-[36px] w-full shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-xl bg-[#2d3b31] px-3.5 py-2 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] sm:w-auto"
              >
                <span>Resume</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
