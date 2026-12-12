import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ClassroomGenerationPanel } from './components/Scenes/ClassroomGenerationPanel'
import type { DocumentSummary } from './types/document'
import type {
  ClassroomDeckDetailResponse,
  ClassroomDeckScenesResponse,
  ClassroomRunEvent,
  ClassroomRunResponse,
} from './types/classroomRun'

class MockEventSource {
  static instances: MockEventSource[] = []
  url: string
  withCredentials: boolean
  onopen: ((ev: Event) => void) | null = null
  onerror: ((ev: Event) => void) | null = null
  closed = false
  private listeners = new Map<string, Array<(ev: MessageEvent) => void>>()

  constructor(url: string, init?: EventSourceInit) {
    this.url = url
    this.withCredentials = Boolean(init?.withCredentials)
    MockEventSource.instances.push(this)
  }

  addEventListener(type: string, cb: EventListenerOrEventListenerObject) {
    const fn = cb as (ev: MessageEvent) => void
    const existing = this.listeners.get(type) ?? []
    this.listeners.set(type, [...existing, fn])
  }

  emit(type: string, data: Record<string, unknown>, seq: number) {
    const event = new MessageEvent(type, {
      data: JSON.stringify(data),
      lastEventId: String(seq),
    })
    for (const cb of this.listeners.get(type) ?? []) {
      cb(event)
    }
  }

  triggerError() {
    this.onerror?.(new Event('error'))
  }

  close() {
    this.closed = true
  }
}

const DOC: DocumentSummary = {
  document_id: 'doc_bjt_01',
  filename: 'BJT_Biasing_Problems.pdf',
  file_size_bytes: 120000,
  page_count: 18,
  extracted_characters: 12500,
  text_page_count: 18,
  empty_page_count: 0,
  ocr_needed_page_count: 0,
  has_selectable_text: true,
  heading_source: 'toc',
  extraction_status: 'completed',
  extractor_version: '2.0',
  metadata: {
    title: 'BJT Biasing Guide',
    author: 'Prof. Lee',
    subject: 'Analog Electronics',
    creator: '',
    producer: '',
    creation_date: '',
    mod_date: '',
  },
  created_at: '2026-12-10T00:00:00Z',
  extracted_at: '2026-12-10T00:00:00Z',
  section_count: 4,
}

const OUTLINE_RUN: ClassroomRunResponse = {
  id: 'crun_1',
  deck_id: 'deck_1',
  document_id: 'doc_bjt_01',
  document_title: 'BJT Biasing Guide',
  deck_title: 'BJT Voltage-Divider Classroom',
  status: 'awaiting_outline_confirmation',
  current_stage: 'awaiting_outline_confirmation',
  resume_stage: 'awaiting_outline_confirmation',
  progress: 30,
  total_scenes: 2,
  completed_scenes: 0,
  failed_scenes: 0,
  outline: [
    {
      outline_id: 'out_1',
      position: 0,
      title: 'Fixed vs Voltage-Divider Bias',
      scene_type: 'lecture_slide',
      learning_objective: 'Compare beta sensitivity.',
      key_concepts: ['Q-Point', 'Beta'],
      source_pages: [3],
      estimated_duration_seconds: 90,
      teacher_guidance: '',
    },
    {
      outline_id: 'out_2',
      position: 1,
      title: 'Q-Point Drift Check',
      scene_type: 'quiz',
      learning_objective: 'Predict collector current shift.',
      key_concepts: ['RE feedback'],
      source_pages: [4],
      estimated_duration_seconds: 75,
      teacher_guidance: '',
    },
  ],
  preferences: {
    learning_goal: '',
    target_depth: 'balanced',
    include_simulations: true,
    include_discussions: true,
    max_scenes: 5,
  },
  error_code: '',
  error_message: '',
  retry_count: 0,
  resumable: false,
  deduplicated: false,
  created_at: '2026-12-10T00:00:00Z',
  updated_at: '2026-12-10T00:01:00Z',
  completed_at: null,
}

const COMPLETED_RUN: ClassroomRunResponse = {
  ...OUTLINE_RUN,
  deck_title: 'Custom BJT Deck Title',
  status: 'completed',
  current_stage: 'completed',
  resume_stage: 'completed',
  progress: 100,
  total_scenes: 2,
  completed_scenes: 2,
  completed_at: '2026-12-10T00:02:00Z',
}

const COMPLETED_DECK: ClassroomDeckDetailResponse = {
  id: 'deck_1',
  document_id: 'doc_bjt_01',
  document_title: 'BJT Biasing Guide',
  title: 'Custom BJT Deck Title',
  description: 'Grounded classroom',
  subject: 'Analog Electronics',
  target_depth: 'balanced',
  status: 'completed',
  schema_version: '1.0',
  outline: OUTLINE_RUN.outline,
  total_scenes: 2,
  completed_scenes: 2,
  failed_scenes: 0,
  latest_run_id: 'crun_1',
  created_at: '2026-12-10T00:00:00Z',
  updated_at: '2026-12-10T00:02:00Z',
}

const COMPLETED_SCENES: ClassroomDeckScenesResponse = {
  deck_id: 'deck_1',
  document_id: 'doc_bjt_01',
  status: 'completed',
  schema_version: '1.0',
  total_scenes: 2,
  completed_scenes: 2,
  failed_scenes: 0,
  scenes: [
    {
      scene_id: 'scene_1',
      schema_version: '1.0',
      scene_type: 'quiz',
      order_index: 0,
      title: 'Edited Scene First',
      learning_objective: 'Check emitter feedback.',
      explanation: 'Verify feedback stabilization.',
      estimated_duration_seconds: 80,
      source_refs: [{ document_id: 'doc_bjt_01', page_number: 4, section_id: null, quote_snippet: 'RE feedback stabilizes ICQ.' }],
      narration: { spoken_text: 'Let us verify.' },
      content: {
        kind: 'quiz',
        question_id: 'q1',
        question_type: 'single_choice',
        prompt: 'What stabilizes ICQ?',
        options: [
          { id: 'a', text: 'Emitter resistor RE' },
          { id: 'b', text: 'Removing VB' },
        ],
        correct_option_id: 'a',
        explanation: 'Negative feedback across RE.',
      },
    },
    {
      scene_id: 'scene_2',
      schema_version: '1.0',
      scene_type: 'lecture_slide',
      order_index: 1,
      title: 'Fixed vs Voltage-Divider Bias',
      learning_objective: 'Compare beta sensitivity.',
      explanation: 'Overview of voltage divider.',
      estimated_duration_seconds: 90,
      source_refs: [{ document_id: 'doc_bjt_01', page_number: 3, section_id: null, quote_snippet: 'Stiff divider holds VB steady.' }],
      narration: { spoken_text: 'Notice how R2 sets VB.' },
      content: {
        kind: 'lecture_slide',
        summary_bullets: ['Divider sets VB independently of beta.'],
      },
    },
  ],
  scene_records: [
    {
      id: 'rec_1',
      deck_id: 'deck_1',
      position: 0,
      scene_type: 'quiz',
      generation_status: 'completed',
      error_message: '',
      created_at: '2026-12-10T00:01:10Z',
      updated_at: '2026-12-10T00:01:20Z',
    },
    {
      id: 'rec_2',
      deck_id: 'deck_1',
      position: 1,
      scene_type: 'lecture_slide',
      generation_status: 'completed',
      error_message: '',
      created_at: '2026-12-10T00:01:25Z',
      updated_at: '2026-12-10T00:01:40Z',
    },
  ],
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('Day 2 Classroom Generation UI, Outline Editor, SSE & Recovery', () => {
  beforeEach(() => {
    MockEventSource.instances = []
    vi.stubGlobal('EventSource', MockEventSource)
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('starts run, receives outline via SSE, edits & confirms outline, handles duplicate SSE events, and opens completed deck', async () => {
    let runState: ClassroomRunResponse = { ...OUTLINE_RUN, status: 'queued', progress: 0, outline: [] }
    let eventsState: ClassroomRunEvent[] = [
      { id: 'ev1', run_id: 'crun_1', sequence_number: 1, event_type: 'run_created', payload: { message: 'Queued' }, created_at: '2026-12-10T00:00:00Z' },
    ]
    let confirmedOutlinePayload: unknown = null

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = (init?.method ?? 'GET').toUpperCase()

      if (url.endsWith('/api/classroom-runs?document_id=doc_bjt_01') && method === 'GET') {
        return jsonResponse([])
      }
      if (url.endsWith('/api/classroom-runs') && method === 'POST') {
        return jsonResponse(runState, 202)
      }
      if (url.includes('/api/classroom-runs/crun_1/events') && method === 'GET') {
        return jsonResponse({ run_id: 'crun_1', status: runState.status, last_sequence_number: eventsState[eventsState.length - 1].sequence_number, events: eventsState })
      }
      if (url.endsWith('/api/classroom-runs/crun_1/outline/confirm') && method === 'POST') {
        confirmedOutlinePayload = JSON.parse(String(init?.body ?? '{}'))
        runState = { ...OUTLINE_RUN, status: 'generating', current_stage: 'generating', progress: 35 }
        return jsonResponse(runState)
      }
      if (url.endsWith('/api/classroom-runs/crun_1') && method === 'GET') {
        return jsonResponse(runState)
      }
      if (url.endsWith('/api/classroom-decks/deck_1') && method === 'GET') {
        return jsonResponse(COMPLETED_DECK)
      }
      if (url.endsWith('/api/classroom-decks/deck_1/scenes') && method === 'GET') {
        return jsonResponse(COMPLETED_SCENES)
      }
      return jsonResponse({ detail: 'Unhandled test route: ' + url }, 404)
    })
    vi.stubGlobal('fetch', fetchMock)

    const onInspectPage = vi.fn()
    render(
      <ClassroomGenerationPanel
        initialDocumentId="doc_bjt_01"
        documents={[DOC]}
        onInspectPage={onInspectPage}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: /Build Classroom/i }))

    await waitFor(() => expect(MockEventSource.instances.length).toBeGreaterThan(0))

    // Push outline_ready event via SSE
    runState = OUTLINE_RUN
    eventsState = [
      ...eventsState,
      { id: 'ev2', run_id: 'crun_1', sequence_number: 2, event_type: 'outline_ready', payload: { sequence_number: 2, message: 'Outline ready' }, created_at: '2026-12-10T00:00:30Z' },
    ]
    act(() => {
      MockEventSource.instances[0].emit('outline_ready', { sequence_number: 2, message: 'Outline ready' }, 2)
      // Duplicate SSE sequence_number=2 must be deduplicated cleanly
      MockEventSource.instances[0].emit('outline_ready', { sequence_number: 2, message: 'Outline ready' }, 2)
    })

    await waitFor(() =>
      expect(screen.getByText('Review & Customize Teaching Outline')).toBeInTheDocument(),
    )

    // Edit title, edit item 2 title, reorder item 2 up to position 0, confirm!
    fireEvent.change(screen.getByLabelText('Classroom Title'), {
      target: { value: 'Custom BJT Deck Title' },
    })
    fireEvent.change(screen.getByLabelText('Scene 2 title'), {
      target: { value: 'Edited Scene First' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Move scene 2 up' }))
    fireEvent.click(screen.getByRole('button', { name: /Confirm & Generate Classroom/i }))

    await waitFor(() => expect(confirmedOutlinePayload).not.toBeNull())
    const sent = confirmedOutlinePayload as { title: string; outline: Array<{ title: string; position: number }> }
    expect(sent.title).toBe('Custom BJT Deck Title')
    expect(sent.outline[0].title).toBe('Edited Scene First')

    // Emit completion via SSE and open generated classroom stage!
    runState = COMPLETED_RUN
    const activeStream = MockEventSource.instances[MockEventSource.instances.length - 1]
    act(() => {
      activeStream.emit('run_completed', { sequence_number: 3, message: 'All 2 scenes done' }, 3)
    })

    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Open Classroom \(2\/2\)/i })).toBeInTheDocument(),
    )

    fireEvent.click(screen.getByRole('button', { name: /Open Classroom \(2\/2\)/i }))
    expect(screen.getByText('What stabilizes ICQ?')).toBeInTheDocument()

    // Navigate to next scene & click PDF source badge
    fireEvent.click(screen.getByRole('button', { name: /Next Scene/i }))
    expect(screen.getByText(/Divider sets VB independently/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /p\. 3/i }))
    expect(onInspectPage).toHaveBeenCalledWith(3, expect.objectContaining({ pageNumber: 3 }))
  })

  it('restores active run after reload and surfaces expired session errors cleanly during SSE reconnect', async () => {
    const pausedRun: ClassroomRunResponse = {
      ...OUTLINE_RUN,
      status: 'paused',
      current_stage: 'paused',
      resume_stage: 'generating',
      progress: 65,
      completed_scenes: 1,
      resumable: true,
      error_message: 'Paused at checkpoint.',
    }

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input)
        const method = (init?.method ?? 'GET').toUpperCase()
        if (url.endsWith('/api/classroom-runs?document_id=doc_bjt_01')) {
          return jsonResponse([pausedRun])
        }
        if (url.includes('/api/classroom-runs/crun_1/events') && method === 'GET') {
          return jsonResponse(
            { detail: 'Session expired or invalid. Please sign in again.', code: 'authentication_required' },
            401,
          )
        }
        if (url.endsWith('/api/classroom-runs/crun_1/resume') && method === 'POST') {
          return jsonResponse({ ...pausedRun, status: 'generating', error_message: '' })
        }
        if (url.endsWith('/api/classroom-decks/deck_1')) {
          return jsonResponse({ ...COMPLETED_DECK, status: 'partial', completed_scenes: 1 })
        }
        if (url.endsWith('/api/classroom-decks/deck_1/scenes')) {
          return jsonResponse({ ...COMPLETED_SCENES, status: 'partial', scenes: [COMPLETED_SCENES.scenes[0]] })
        }
        return jsonResponse({}, 200)
      }),
    )

    render(<ClassroomGenerationPanel initialDocumentId="doc_bjt_01" documents={[DOC]} />)

    await waitFor(() =>
      expect(screen.getByTestId('classroom-run-status')).toHaveTextContent(/paused/i),
    )
    expect(screen.getByRole('button', { name: /Resume/i })).toBeInTheDocument()

    // Trigger SSE error causing catch-up 401 session expiration check
    expect(MockEventSource.instances.length).toBeGreaterThan(0)
    act(() => {
      MockEventSource.instances[0].triggerError()
    })

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent(/Session expired or invalid/i),
    )
  })

  it('handles SSE reconnect catch-up, server error alert, outline removal, and ClassroomView AI Classroom navigation', async () => {
    const { ClassroomView } = await import('./components/Classroom/ClassroomView')

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = (init?.method ?? 'GET').toUpperCase()
      if (url.endsWith('/api/classroom-runs?document_id=doc_bjt_01')) {
        return jsonResponse([OUTLINE_RUN])
      }
      if (url.endsWith('/api/classroom-runs/crun_1') && method === 'GET') {
        return jsonResponse(OUTLINE_RUN)
      }
      if (url.includes('/api/classroom-runs/crun_1/events') && method === 'GET') {
        return jsonResponse({
          run_id: 'crun_1',
          status: 'awaiting_outline_confirmation',
          last_sequence_number: 2,
          events: [
            {
              id: 'ev_catchup',
              run_id: 'crun_1',
              sequence_number: 2,
              event_type: 'outline_ready',
              payload: { message: 'Caught up outline after reconnect' },
              created_at: '2026-12-10T00:00:30Z',
            },
          ],
        })
      }
      if (url.endsWith('/api/classroom-runs') && method === 'POST') {
        return jsonResponse({ detail: 'Rate limit temporarily active', code: 'rate_limit_exceeded' }, 429)
      }
      if (url.includes('/lectures')) {
        return jsonResponse([])
      }
      if (url.includes('/notes')) {
        return jsonResponse([])
      }
      return jsonResponse({}, 200)
    })
    vi.stubGlobal('fetch', fetchMock)

    const onChangeSubTab = vi.fn()
    render(
      <ClassroomView
        document={{ ...DOC, pages: [{ page_number: 1, text: 'BJT sample', char_count: 10, word_count: 2, has_meaningful_text: true, needs_ocr: false }], sections: [] }}
        documents={[DOC]}
        loadingDetail={false}
        lessons={[]}
        activeLesson={null}
        selectedTopicId={null}
        subTab="scenes"
        currentPage={1}
        returnedFromCitation={false}
        generatingLesson={false}
        generationStatus={null}
        lessonErrorInfo={null}
        onBackToExplore={() => undefined}
        onOpenLibrary={() => undefined}
        onChangeSubTab={onChangeSubTab}
        onSelectTopic={() => undefined}
        onSelectSavedLesson={() => undefined}
        onGenerate={async () => undefined}
        onInspectPage={() => undefined}
        onSelectPage={() => undefined}
        onReturnFromCitation={() => undefined}
      />,
    )

    expect(screen.getByRole('tab', { name: /AI Classroom/i })).toHaveAttribute('aria-selected', 'true')
    await waitFor(() =>
      expect(screen.getByText('Review & Customize Teaching Outline')).toBeInTheDocument(),
    )

    // Remove second scene item and switch scene 1 type to simulation
    fireEvent.click(screen.getByRole('button', { name: 'Remove scene 2' }))
    expect(screen.queryByTestId('outline-item-1')).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Scene 1 type'), {
      target: { value: 'interactive_simulation' },
    })

    // Simulate non-fatal network drop -> catches up missed events cleanly & shows reconnecting indicator
    act(() => {
      MockEventSource.instances[0].triggerError()
    })
    await waitFor(() =>
      expect(screen.getByText(/Reconnecting stream/i)).toBeInTheDocument(),
    )

    // Error state surfaced on failed run start
    fireEvent.click(screen.getByRole('button', { name: /Build Classroom/i }))
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent(/Rate limit temporarily active/i),
    )

    // Tab navigation preserves existing views
    fireEvent.click(screen.getByRole('tab', { name: /Whiteboard/i }))
    expect(onChangeSubTab).toHaveBeenCalledWith('whiteboard')
  })
})
