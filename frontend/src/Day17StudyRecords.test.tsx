import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { LessonNotesPanel } from './components/StudyRecords/LessonNotesPanel'
import { LibraryView } from './components/Library/LibraryView'
import { HomeView } from './components/Home/HomeView'
import type { DocumentWithLessonCount } from './types/dashboard'
import type {
  LessonHistoryRecord,
  LessonNoteRecord,
  SavedLessonRecord,
} from './types/studyRecords'

const SAMPLE_DOCS: DocumentWithLessonCount[] = [
  {
    document_id: 'doc_17',
    filename: 'BJT_Biasing.pdf',
    file_size_bytes: 2048,
    page_count: 10,
    extracted_characters: 4000,
    section_count: 4,
    has_selectable_text: true,
    heading_source: 'toc',
    extraction_status: 'completed',
    extractor_version: '2.0',
    metadata: {
      title: 'BJT Biasing Guide',
      author: 'Boylestad',
      subject: 'Electronics',
      creator: '',
      producer: '',
      creation_date: '',
      mod_date: '',
    },
    created_at: '2026-12-10T01:00:00Z',
    lessons: [],
  },
]

const SAMPLE_SAVED: SavedLessonRecord[] = [
  {
    id: 'sav_1',
    document_id: 'doc_17',
    lesson_id: 'les_vdb',
    lesson_source: 'curriculum_lesson',
    curriculum_id: 'cur_1',
    lesson_title: 'Voltage-Divider Bias',
    document_title: 'BJT Biasing Guide',
    subject: 'BJT Biasing',
    topic_count: 5,
    saved_at: '2026-12-10T02:00:00Z',
  },
  {
    id: 'sav_2',
    document_id: 'doc_17',
    lesson_id: 'les_fixed',
    lesson_source: 'lesson_plan',
    curriculum_id: null,
    lesson_title: 'Fixed Bias Fundamentals',
    document_title: 'BJT Biasing Guide',
    subject: 'Fixed Bias',
    topic_count: 3,
    saved_at: '2026-12-10T01:00:00Z',
  },
]

const SAMPLE_HISTORY: LessonHistoryRecord[] = [
  {
    id: 'hist_1',
    document_id: 'doc_17',
    lesson_id: 'les_vdb',
    lesson_source: 'curriculum_lesson',
    curriculum_id: 'cur_1',
    lesson_title: 'Voltage-Divider Bias',
    document_title: 'BJT Biasing Guide',
    subject: 'BJT Biasing',
    topic_id: 'top_1',
    topic_title: 'Thevenin Equivalent',
    sub_tab: 'whiteboard',
    open_count: 3,
    first_accessed_at: '2026-12-10T01:00:00Z',
    last_accessed_at: '2026-12-10T03:00:00Z',
  },
]

describe('Day 17 Saved Lessons, Personal Notes & Lesson History UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('supports Saved Lessons search, sorting, reopening, removal, History confirmation clear, and empty/error states in LibraryView', async () => {
    const user = userEvent.setup()
    let saved = [...SAMPLE_SAVED]
    let history = [...SAMPLE_HISTORY]
    const onOpenLesson = vi.fn()
    const onRemoveSaved = vi.fn(async (id: string) => {
      saved = saved.filter((s) => s.id !== id)
    })
    const onClearHistory = vi.fn(async () => {
      history = []
    })

    const { rerender } = render(
      <LibraryView
        documents={SAMPLE_DOCS}
        savedLessons={saved}
        allNotes={[]}
        lessonHistory={history}
        loading={false}
        error=""
        uploading={false}
        uploadError=""
        deletingId={null}
        onRetry={vi.fn()}
        onUpload={vi.fn(async () => null)}
        onDismissUploadSuccess={vi.fn()}
        onOpenSourcePages={vi.fn()}
        onOpenDocumentClassroom={vi.fn()}
        onOpenLesson={onOpenLesson}
        onRemoveSavedLesson={onRemoveSaved}
        onClearHistory={onClearHistory}
        onDeleteDocument={vi.fn()}
      />,
    )

    // Switch to Saved Lessons tab
    await user.click(screen.getByRole('tab', { name: /Saved Lessons \(2\)/i }))
    expect(screen.getByText('Voltage-Divider Bias')).toBeInTheDocument()
    expect(screen.getByText('Fixed Bias Fundamentals')).toBeInTheDocument()

    // Search filter
    await user.type(screen.getByLabelText('Search saved lessons'), 'Fixed')
    expect(screen.queryByText('Voltage-Divider Bias')).not.toBeInTheDocument()
    expect(screen.getByText('Fixed Bias Fundamentals')).toBeInTheDocument()

    await user.clear(screen.getByLabelText('Search saved lessons'))
    // Sort by title
    await user.selectOptions(screen.getByLabelText('Sort saved lessons'), 'title')
    const headings = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)
    expect(headings).toEqual(['Fixed Bias Fundamentals', 'Voltage-Divider Bias'])

    // Open saved lesson
    await user.click(screen.getAllByRole('button', { name: /Open Lesson/i })[0])
    expect(onOpenLesson).toHaveBeenCalledWith('doc_17', 'les_fixed')

    // Remove saved bookmark
    await user.click(screen.getByLabelText('Remove saved lesson Fixed Bias Fundamentals'))
    expect(onRemoveSaved).toHaveBeenCalledWith('sav_2')

    // Switch to Lesson History & confirm Clear History
    await user.click(screen.getByRole('tab', { name: /Lesson History \(1\)/i }))
    expect(screen.getByText(/3 visits/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Clear History/i }))
    await user.click(screen.getByRole('button', { name: /Confirm Clear History/i }))
    expect(onClearHistory).toHaveBeenCalledTimes(1)

    // Re-render empty & error states
    rerender(
      <LibraryView
        documents={SAMPLE_DOCS}
        savedLessons={[]}
        allNotes={[]}
        lessonHistory={[]}
        activeTab="history"
        recordsError="Database read failed"
        loading={false}
        error=""
        uploading={false}
        uploadError=""
        deletingId={null}
        onRetry={vi.fn()}
        onUpload={vi.fn(async () => null)}
        onDismissUploadSuccess={vi.fn()}
        onOpenSourcePages={vi.fn()}
        onOpenDocumentClassroom={vi.fn()}
        onOpenLesson={onOpenLesson}
        onDeleteDocument={vi.fn()}
      />,
    )
    expect(screen.getByText('Database read failed')).toBeInTheDocument()
    expect(screen.getByText(/No lesson history recorded yet/i)).toBeInTheDocument()
  })

  it('supports Notes CRUD, search, persistence across remount, and delete confirmation in LessonNotesPanel', async () => {
    const user = userEvent.setup()
    let store: LessonNoteRecord[] = []
    let counter = 1

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      const method = (init?.method ?? 'GET').toUpperCase()
      if (url.endsWith('/api/lessons/les_vdb/notes') && method === 'GET') {
        return new Response(JSON.stringify(store), { status: 200 })
      }
      if (url.endsWith('/api/lessons/les_vdb/notes') && method === 'POST') {
        const body = JSON.parse(String(init?.body ?? '{}'))
        const created: LessonNoteRecord = {
          id: `note_${counter++}`,
          document_id: 'doc_17',
          lesson_id: 'les_vdb',
          lesson_source: 'curriculum_lesson',
          lesson_title: 'Voltage-Divider Bias',
          document_title: 'BJT Biasing Guide',
          title: body.title,
          body: body.body,
          created_at: '2026-12-10T02:00:00Z',
          updated_at: '2026-12-10T02:00:00Z',
        }
        store = [created, ...store]
        return new Response(JSON.stringify(created), { status: 200 })
      }
      if (url.includes('/api/notes/') && method === 'PATCH') {
        const noteId = url.split('/api/notes/')[1]
        const body = JSON.parse(String(init?.body ?? '{}'))
        store = store.map((n) =>
          n.id === noteId
            ? {
                ...n,
                title: body.title ?? n.title,
                body: body.body ?? n.body,
                updated_at: '2026-12-10T02:05:00Z',
              }
            : n,
        )
        const found = store.find((n) => n.id === noteId)
        return new Response(JSON.stringify(found), { status: 200 })
      }
      if (url.includes('/api/notes/') && method === 'DELETE') {
        const noteId = url.split('/api/notes/')[1]
        store = store.filter((n) => n.id !== noteId)
        return new Response(JSON.stringify({ deleted: true, id: noteId }), { status: 200 })
      }
      return new Response('{}', { status: 404 })
    })

    const onNotesChanged = vi.fn()
    const { unmount } = render(
      <LessonNotesPanel
        lessonId="les_vdb"
        lessonTitle="Voltage-Divider Bias"
        documentTitle="BJT Biasing Guide"
        onNotesChanged={onNotesChanged}
        onClose={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText(/Capture key insights/i)).toBeInTheDocument()
    })

    // Create first note, edit title & body, explicit Save
    await user.click(screen.getByRole('button', { name: /Create First Note/i }))
    await waitFor(() => {
      expect(screen.getByLabelText('Note title')).toBeInTheDocument()
    })
    fireEvent.change(screen.getByLabelText('Note title'), {
      target: { value: 'Thevenin VTH Summary' },
    })
    fireEvent.change(screen.getByLabelText('Note body'), {
      target: { value: 'VTH = VCC * R2 / (R1 + R2) stabilizes base bias.' },
    })
    await user.click(screen.getByRole('button', { name: /Save Note/i }))
    await waitFor(() => {
      expect(store[0]?.title).toBe('Thevenin VTH Summary')
    })

    // Remount cleanly simulating page reload -> verify persistence
    unmount()
    render(
      <LessonNotesPanel
        lessonId="les_vdb"
        lessonTitle="Voltage-Divider Bias"
        documentTitle="BJT Biasing Guide"
        onNotesChanged={onNotesChanged}
        onClose={vi.fn()}
      />,
    )
    await waitFor(() => {
      expect(screen.getByLabelText('Note title')).toHaveValue('Thevenin VTH Summary')
      expect(screen.getByLabelText('Note body')).toHaveValue(
        'VTH = VCC * R2 / (R1 + R2) stabilizes base bias.',
      )
    })

    // Delete note cleanly
    await user.click(screen.getByLabelText('Delete active note'))
    await user.click(screen.getByRole('button', { name: /Confirm Delete/i }))
    await waitFor(() => {
      expect(screen.getByText(/No notes yet for this lesson/i)).toBeInTheDocument()
    })
  })

  it('renders Recently Viewed & Saved Lessons shortcuts cleanly inside HomeView', async () => {
    const user = userEvent.setup()
    const onOpenLessonInClassroom = vi.fn()
    const onOpenLibrary = vi.fn()

    render(
      <HomeView
        documents={SAMPLE_DOCS}
        allLessons={[]}
        savedLessons={SAMPLE_SAVED}
        lessonHistory={SAMPLE_HISTORY}
        selectedDocId="doc_17"
        loading={false}
        error=""
        uploading={false}
        uploadError=""
        onRetry={vi.fn()}
        onSelectDocId={vi.fn()}
        onStartLearning={vi.fn()}
        onUploadPdf={vi.fn(async () => null)}
        onDismissUploadSuccess={vi.fn()}
        onOpenLessonInClassroom={onOpenLessonInClassroom}
        onOpenDocumentInClassroom={vi.fn()}
        onOpenLibrary={onOpenLibrary}
      />,
    )

    expect(screen.getByText('Recently viewed')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Saved Lessons \(2\)/i }))
    expect(onOpenLibrary).toHaveBeenCalledWith('saved')

    await user.click(screen.getByRole('button', { name: /^Resume$/i }))
    expect(onOpenLessonInClassroom).toHaveBeenCalledWith('doc_17', 'les_vdb', 'whiteboard')
  })
})
