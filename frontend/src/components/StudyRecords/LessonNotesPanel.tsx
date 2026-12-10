import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  Check,
  FileText,
  Loader2,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react'
import {
  createLessonNote,
  deleteLessonNote,
  listLessonNotes,
  updateLessonNote,
} from '../../api/studyRecords'
import type { LessonNoteRecord } from '../../types/studyRecords'
import { formatShortDate } from '../../utils/format'

function formatTimestamp(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return `${formatShortDate(iso)} · ${date.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  })}`
}

interface LessonNotesPanelProps {
  lessonId: string
  lessonTitle: string
  documentTitle: string
  activeTopicId?: string | null
  onNotesChanged?: (count: number) => void
  onClose: () => void
}

export function LessonNotesPanel({
  lessonId,
  lessonTitle,
  documentTitle,
  activeTopicId = null,
  onNotesChanged,
  onClose,
}: LessonNotesPanelProps) {
  const [notes, setNotes] = useState<LessonNoteRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [activeNoteId, setActiveNoteId] = useState<string | null>(null)
  const [draftTitle, setDraftTitle] = useState('')
  const [draftBody, setDraftBody] = useState('')
  const [saveState, setSaveState] = useState<'idle' | 'dirty' | 'saving' | 'saved' | 'error'>(
    'idle',
  )
  const [creating, setCreating] = useState(false)
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null)

  const debounceRef = useRef<number | null>(null)
  const activeNoteRef = useRef<LessonNoteRecord | null>(null)
  const searchInputRef = useRef<HTMLInputElement | null>(null)
  const onNotesChangedRef = useRef(onNotesChanged)
  onNotesChangedRef.current = onNotesChanged

  useEffect(() => {
    searchInputRef.current?.focus()
  }, [])

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape' && !creating && saveState !== 'saving') {
        event.preventDefault()
        onClose()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [creating, onClose, saveState])

  const loadNotes = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const list = await listLessonNotes(lessonId)
      setNotes(list)
      onNotesChangedRef.current?.(list.length)
      setActiveNoteId((prev) => {
        if (prev && list.some((n) => n.id === prev)) return prev
        return list[0]?.id ?? null
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load lesson notes.')
    } finally {
      setLoading(false)
    }
  }, [lessonId])

  useEffect(() => {
    void loadNotes()
  }, [loadNotes])

  const filteredNotes = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return notes
    return notes.filter((n) =>
      `${n.title} ${n.body}`.toLowerCase().includes(q),
    )
  }, [notes, search])

  const activeNote = useMemo(
    () => notes.find((n) => n.id === activeNoteId) ?? null,
    [notes, activeNoteId],
  )

  useEffect(() => {
    activeNoteRef.current = activeNote
    if (activeNote) {
      setDraftTitle(activeNote.title)
      setDraftBody(activeNote.body)
      setSaveState('idle')
    } else {
      setDraftTitle('')
      setDraftBody('')
      setSaveState('idle')
    }
    setConfirmDeleteId(null)
  }, [activeNote?.id])

  useEffect(() => {
    return () => {
      if (debounceRef.current !== null) {
        window.clearTimeout(debounceRef.current)
      }
    }
  }, [])

  const persistEdit = useCallback(
    async (noteId: string, title: string, body: string) => {
      setSaveState('saving')
      setError('')
      try {
        const updated = await updateLessonNote(noteId, { title, body })
        setNotes((prev) =>
          prev
            .map((n) => (n.id === updated.id ? updated : n))
            .sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at)),
        )
        setSaveState('saved')
      } catch (err) {
        setSaveState('error')
        setError(err instanceof Error ? err.message : 'Failed to auto-save note.')
      }
    },
    [],
  )

  function scheduleAutosave(nextTitle: string, nextBody: string) {
    if (!activeNoteRef.current) return
    const targetId = activeNoteRef.current.id
    setSaveState('dirty')
    if (debounceRef.current !== null) {
      window.clearTimeout(debounceRef.current)
    }
    debounceRef.current = window.setTimeout(() => {
      void persistEdit(targetId, nextTitle, nextBody)
    }, 500)
  }

  async function handleCreateNote() {
    if (creating) return
    setCreating(true)
    setError('')
    try {
      if (debounceRef.current !== null && activeNoteRef.current) {
        window.clearTimeout(debounceRef.current)
        debounceRef.current = null
        await persistEdit(activeNoteRef.current.id, draftTitle, draftBody)
      }
      const created = await createLessonNote(lessonId, {
        title: `Note ${notes.length + 1}`,
        body: '',
        topic_id: activeTopicId,
      })
      const next = [created, ...notes]
      setNotes(next)
      onNotesChangedRef.current?.(next.length)
      setActiveNoteId(created.id)
      setDraftTitle(created.title)
      setDraftBody(created.body)
      setSaveState('saved')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create note.')
    } finally {
      setCreating(false)
    }
  }

  async function handleDeleteNote(noteId: string) {
    setError('')
    try {
      await deleteLessonNote(noteId)
      const remaining = notes.filter((n) => n.id !== noteId)
      setNotes(remaining)
      onNotesChangedRef.current?.(remaining.length)
      setConfirmDeleteId(null)
      setActiveNoteId(remaining[0]?.id ?? null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete note.')
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="lesson-notes-heading"
      onClick={(e) => {
        if (e.target === e.currentTarget && !creating && saveState !== 'saving') {
          onClose()
        }
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#1f241d]/35 p-3 sm:p-6"
    >
      <div className="flex max-h-[92dvh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-[#ded8ca] bg-[#fcfbf7] shadow-2xl">
        {/* Top Modal Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e5dfd2] bg-[#f6f4ee] px-4 py-3 sm:px-5">
          <div className="min-w-0">
            <p className="m-0 font-mono text-[10px] tracking-[0.12em] text-[#b85d38] uppercase">
              PERSONAL LESSON NOTES · {documentTitle}
            </p>
            <h2
              id="lesson-notes-heading"
              className="mt-0.5 truncate font-serif text-lg font-medium text-[#1f241d]"
            >
              {lessonTitle}
            </h2>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={creating}
              onClick={() => void handleCreateNote()}
              className="inline-flex min-h-[36px] cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] disabled:opacity-55"
            >
              {creating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
              <span>New Note</span>
            </button>
            <button
              type="button"
              aria-label="Close lesson notes"
              onClick={onClose}
              className="inline-flex min-h-[36px] min-w-[36px] cursor-pointer items-center justify-center rounded-xl border border-[#ded8ca] bg-white p-1.5 text-[#3c4036] hover:border-[#2d3b31]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-center gap-2 border-b border-[#ebcbc2] bg-[#f8eae6] px-4 py-2 text-xs text-[#7e3022]"
          >
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Responsive Two-Column Workspace (Stacks cleanly on Mobile 390px) */}
        <div className="grid min-h-0 flex-1 grid-cols-1 overflow-hidden md:grid-cols-[260px_minmax(0,1fr)]">
          {/* Note List Sidebar */}
          <aside className="als-scroll-thin flex max-h-44 flex-col border-b border-[#e5dfd2] bg-[#f8f6f0] p-3 md:max-h-none md:border-r md:border-b-0">
            <div className="relative mb-2.5">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[#8d9084]" />
              <input
                ref={searchInputRef}
                type="search"
                aria-label="Search notes in this lesson"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search notes…"
                className="w-full rounded-xl border border-[#ded8ca] bg-white py-1.5 pr-3 pl-8 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
              />
            </div>

            <div className="flex-1 space-y-1.5 overflow-y-auto pr-1">
              {loading ? (
                <div className="space-y-2 py-2">
                  {[0, 1].map((i) => (
                    <div
                      key={i}
                      className="h-14 animate-pulse rounded-xl border border-[#e3ddd0] bg-white"
                    />
                  ))}
                </div>
              ) : filteredNotes.length === 0 ? (
                <div className="rounded-xl border border-dashed border-[#ded8ca] bg-white/70 p-4 text-center text-xs text-[#696d61]">
                  {search.trim()
                    ? 'No matching notes in this lesson.'
                    : 'No notes yet for this lesson.'}
                </div>
              ) : (
                filteredNotes.map((note) => {
                  const selected = note.id === activeNoteId
                  return (
                    <button
                      key={note.id}
                      type="button"
                      onClick={() => setActiveNoteId(note.id)}
                      className={`w-full cursor-pointer rounded-xl border p-2.5 text-left transition-colors ${
                        selected
                          ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                          : 'border-[#e3ddd0] bg-white text-[#1f241d] hover:border-[#b85d38]/60'
                      }`}
                    >
                      <div className="truncate text-xs font-medium">{note.title}</div>
                      <div
                        className={`mt-0.5 truncate text-[11px] ${
                          selected ? 'text-[#ded8ca]' : 'text-[#6d7064]'
                        }`}
                      >
                        {note.body.trim() || 'Empty note'}
                      </div>
                    </button>
                  )
                })
              )}
            </div>
          </aside>

          {/* Note Editor Canvas */}
          <section className="flex min-h-0 flex-col overflow-y-auto p-4 sm:p-5">
            {!activeNote ? (
              <div className="flex flex-1 flex-col items-center justify-center rounded-2xl border border-dashed border-[#d8d2c3] bg-[#faf8f3] p-8 text-center">
                <FileText className="h-7 w-7 text-[#9c998d]" />
                <p className="mt-2.5 text-sm font-medium text-[#2d3129]">
                  Capture key insights & derivations
                </p>
                <p className="mt-1 max-w-sm text-xs text-[#696d61]">
                  Notes stay attached to this lesson and automatically save as you write.
                </p>
                <button
                  type="button"
                  onClick={() => void handleCreateNote()}
                  className="mt-4 inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-3.5 py-2 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>Create First Note</span>
                </button>
              </div>
            ) : (
              <div className="flex flex-1 flex-col gap-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 font-mono text-[10.5px] text-[#6d7064]">
                    <span>Created: {formatTimestamp(activeNote.created_at)}</span>
                    <span>·</span>
                    <span>Edited: {formatTimestamp(activeNote.updated_at)}</span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      aria-live="polite"
                      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-mono text-[10px] ${
                        saveState === 'error'
                          ? 'border-[#ebcbc2] bg-[#f8eae6] text-[#7e3022]'
                          : creating || saveState === 'saving' || saveState === 'dirty'
                            ? 'border-[#e3d2ab] bg-[#fcf6e8] text-[#5e4716]'
                            : 'border-[#cfe0ce] bg-[#eef5ed] text-[#213a23]'
                      }`}
                    >
                      {creating ? (
                        <>
                          <Loader2 className="h-3 w-3 animate-spin" />
                          <span>Creating…</span>
                        </>
                      ) : saveState === 'saving' ? (
                        <>
                          <Loader2 className="h-3 w-3 animate-spin" />
                          <span>Saving…</span>
                        </>
                      ) : saveState === 'dirty' ? (
                        <span>Unsaved edits…</span>
                      ) : saveState === 'error' ? (
                        <span>Save failed</span>
                      ) : (
                        <>
                          <Check className="h-3 w-3" />
                          <span>Saved</span>
                        </>
                      )}
                    </span>

                    <button
                      type="button"
                      disabled={creating}
                      onClick={() => {
                        if (debounceRef.current !== null) {
                          window.clearTimeout(debounceRef.current)
                          debounceRef.current = null
                        }
                        void persistEdit(activeNote.id, draftTitle, draftBody)
                      }}
                      className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] font-medium text-[#3c4036] hover:border-[#2d3b31] disabled:opacity-55"
                    >
                      Save Note
                    </button>

                    {confirmDeleteId === activeNote.id ? (
                      <span className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => void handleDeleteNote(activeNote.id)}
                          className="cursor-pointer rounded-lg bg-[#9c4c2b] px-2.5 py-1 text-[11px] font-medium text-white"
                        >
                          Confirm Delete
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white px-2 py-1 text-[11px] text-[#4d5247]"
                        >
                          Cancel
                        </button>
                      </span>
                    ) : (
                      <button
                        type="button"
                        aria-label="Delete active note"
                        onClick={() => setConfirmDeleteId(activeNote.id)}
                        className="cursor-pointer rounded-lg border border-transparent p-1.5 text-[#787c70] hover:border-[#ebcbc2] hover:bg-[#f8eae6] hover:text-[#7e3022]"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                <input
                  type="text"
                  aria-label="Note title"
                  disabled={creating}
                  value={draftTitle}
                  onChange={(e) => {
                    const val = e.target.value
                    setDraftTitle(val)
                    scheduleAutosave(val, draftBody)
                  }}
                  onBlur={() => {
                    if (saveState === 'dirty' && activeNote) {
                      if (debounceRef.current !== null) {
                        window.clearTimeout(debounceRef.current)
                        debounceRef.current = null
                      }
                      void persistEdit(activeNote.id, draftTitle, draftBody)
                    }
                  }}
                  placeholder="Note title…"
                  className="w-full rounded-xl border border-[#ded8ca] bg-white px-3.5 py-2 font-serif text-base font-medium text-[#1f241d] focus:border-[#b85d38] focus:outline-none disabled:opacity-60"
                />

                <textarea
                  rows={10}
                  aria-label="Note body"
                  disabled={creating}
                  value={draftBody}
                  onChange={(e) => {
                    const val = e.target.value
                    setDraftBody(val)
                    scheduleAutosave(draftTitle, val)
                  }}
                  onBlur={() => {
                    if (saveState === 'dirty' && activeNote) {
                      if (debounceRef.current !== null) {
                        window.clearTimeout(debounceRef.current)
                        debounceRef.current = null
                      }
                      void persistEdit(activeNote.id, draftTitle, draftBody)
                    }
                  }}
                  placeholder="Write equations, derivations, common pitfalls, or summary reminders…"
                  className="min-h-[200px] w-full flex-1 resize-y rounded-xl border border-[#ded8ca] bg-white p-3.5 text-xs leading-relaxed text-[#1f241d] focus:border-[#b85d38] focus:outline-none disabled:opacity-60"
                />
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  )
}
