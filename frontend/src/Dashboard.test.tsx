import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { DocumentDetail, DocumentSummary } from './types/document'
import type { LessonGenerationStatus, LessonPlan, LessonSummary } from './types/lesson'

const DOC_BJT_ID = 'doc-bjt-1'
const DOC_THERMO_ID = 'doc-thermo-2'

const DOC_BJT_SUMMARY: DocumentSummary = {
  document_id: DOC_BJT_ID,
  filename: 'BJT_Biasing_Problems.pdf',
  file_size_bytes: 512000,
  page_count: 75,
  extracted_characters: 18420,
  section_count: 22,
  has_selectable_text: true,
  heading_source: 'toc',
  metadata: {
    title: 'BJT Biasing Problems',
    author: 'Boylestad',
    subject: 'Analog Electronics',
    creator: 'PyMuPDF',
  },
  created_at: '2026-12-09T10:00:00Z',
}

const DOC_THERMO_SUMMARY: DocumentSummary = {
  document_id: DOC_THERMO_ID,
  filename: 'Thermodynamics_Notes.pdf',
  file_size_bytes: 204800,
  page_count: 14,
  extracted_characters: 6400,
  section_count: 4,
  has_selectable_text: true,
  heading_source: 'typography',
  metadata: {
    title: 'Thermodynamics First Law',
    author: 'Cengel',
    subject: 'Mechanical Engineering',
    creator: 'PyMuPDF',
  },
  created_at: '2026-12-08T09:00:00Z',
}

const DOC_BJT_DETAIL: DocumentDetail = {
  ...DOC_BJT_SUMMARY,
  pages: [
    {
      page_number: 1,
      text: '1. Fixed-Bias Circuit\nDC analysis determines Q-point collector current ICQ and VCEQ.',
      char_count: 78,
      word_count: 12,
    },
    {
      page_number: 2,
      text: '2. Voltage-Divider Bias\nThevenin equivalent simplifies base loop analysis.',
      char_count: 74,
      word_count: 10,
    },
  ],
  sections: [
    {
      id: `${DOC_BJT_ID}:sec:0`,
      order_index: 0,
      title: '1. Fixed-Bias Circuit',
      level: 1,
      page_start: 1,
      page_end: 1,
      source: 'toc',
      excerpt: 'DC analysis determines Q-point collector current.',
    },
  ],
  note: null,
}

const LESSON_SUMMARY_1: LessonSummary = {
  lesson_id: 'lesson-bjt-1',
  document_id: DOC_BJT_ID,
  document_title: 'BJT Biasing Problems',
  document_type: 'textbook',
  subject: 'BJT DC Biasing Analysis',
  overview: 'Q-point calculation across fixed-bias and emitter-stabilized circuits.',
  topic_count: 4,
  selected_section_id: null,
  provider: 'gemini',
  model: 'gemini-3.7-flash',
  created_at: '2026-12-09T12:00:00Z',
}

const LESSON_SUMMARY_2: LessonSummary = {
  lesson_id: 'lesson-bjt-2',
  document_id: DOC_BJT_ID,
  document_title: 'BJT Biasing Problems',
  document_type: 'textbook',
  subject: 'Voltage-Divider Biasing Design',
  overview: 'Step-by-step Thevenin base loop analysis and stability criteria.',
  topic_count: 3,
  selected_section_id: `${DOC_BJT_ID}:sec:0`,
  provider: 'gemini',
  model: 'gemini-3.7-flash',
  created_at: '2026-12-09T11:00:00Z',
}

const LESSON_PLAN_1: LessonPlan = {
  lesson_id: LESSON_SUMMARY_1.lesson_id,
  document_id: DOC_BJT_ID,
  document_title: 'BJT Biasing Problems',
  document_type: 'textbook',
  subject: LESSON_SUMMARY_1.subject,
  overview: LESSON_SUMMARY_1.overview,
  teaching_sequence_rationale: 'Progress from fixed-bias loops to voltage-divider stability.',
  source_refs: [],
  generation_metadata: {
    provider: 'gemini',
    model: 'gemini-3.7-flash',
    latency_ms: 1500,
    context_strategy: 'full_document',
    pages_used: [1],
    context_truncated: false,
    selected_section_id: null,
    input_tokens: 400,
    output_tokens: 300,
    reused_cached: true,
    fallback_used: false,
    staged_generation: true,
  },
  created_at: LESSON_SUMMARY_1.created_at,
  topics: [
    {
      id: 'topic-bjt-1',
      order_index: 0,
      title: 'Fixed-Bias Base Loop',
      summary: 'Apply KVL around the base-emitter loop.',
      supplementary_guidance: '',
      subtopics: ['Base current'],
      prerequisites: ['Ohms Law'],
      estimated_minutes: 10,
      teaching_strategy: {
        approach: 'worked_example',
        rationale: 'Establish IB first before IC.',
        pacing_minutes: 10,
        adaptation_notes: '',
      },
      learning_objectives: [],
      key_concepts: [],
      equations: [],
      visual_suggestions: [],
      examples: [],
      quiz_questions: [],
      source_refs: [{ document_id: DOC_BJT_ID, page_number: 1, section_id: null, quote_snippet: '' }],
    },
  ],
}

const LESSON_PLAN_2: LessonPlan = {
  ...LESSON_PLAN_1,
  lesson_id: LESSON_SUMMARY_2.lesson_id,
  subject: LESSON_SUMMARY_2.subject,
  overview: LESSON_SUMMARY_2.overview,
  created_at: LESSON_SUMMARY_2.created_at,
  topics: [
    {
      ...LESSON_PLAN_1.topics[0],
      id: 'topic-vdiv-1',
      title: 'Thevenin Base Reduction',
      summary: 'Reduce dual bias resistors to Rth and Vth.',
    },
  ],
}

const IDLE_STATUS: LessonGenerationStatus = {
  job_id: null,
  document_id: DOC_BJT_ID,
  status: 'idle',
  stage: 'idle',
  message: 'No lesson generation job running.',
  total_topics: 0,
  completed_topics: 0,
  current_topic_title: '',
  active_model: '',
  resumed_from_partial: false,
  error_code: '',
  error_detail: '',
  lesson_id: null,
  updated_at: '',
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function mockWorkspaceApi(options?: {
  docs?: DocumentSummary[]
  lessonsByDoc?: Record<string, LessonSummary[]>
  failOnce?: boolean
}) {
  let failed = false
  const docs = options?.docs ?? [DOC_BJT_SUMMARY, DOC_THERMO_SUMMARY]
  const lessonsByDoc = options?.lessonsByDoc ?? {
    [DOC_BJT_ID]: [LESSON_SUMMARY_1, LESSON_SUMMARY_2],
    [DOC_THERMO_ID]: [],
  }

  return vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
    const url = typeof input === 'string' ? input : input.toString()

    if (url.endsWith('/api/health')) {
      return Promise.resolve(
        jsonResponse({ status: 'ok', app: 'AI Learning Studio', version: '0.2.0', database: 'ok' }),
      )
    }
    if (url.endsWith('/api/documents')) {
      if (options?.failOnce && !failed) {
        failed = true
        return Promise.resolve(jsonResponse({ detail: 'Database temporarily busy' }, 500))
      }
      return Promise.resolve(jsonResponse(docs))
    }
    if (url.endsWith(`/api/documents/${DOC_BJT_ID}`)) {
      return Promise.resolve(jsonResponse(DOC_BJT_DETAIL))
    }
    if (url.endsWith(`/api/documents/${DOC_THERMO_ID}`)) {
      return Promise.resolve(jsonResponse({ ...DOC_THERMO_SUMMARY, pages: [], sections: [], note: null }))
    }
    if (url.endsWith(`/api/documents/${DOC_BJT_ID}/lessons`)) {
      return Promise.resolve(jsonResponse(lessonsByDoc[DOC_BJT_ID] ?? []))
    }
    if (url.endsWith(`/api/documents/${DOC_THERMO_ID}/lessons`)) {
      return Promise.resolve(jsonResponse(lessonsByDoc[DOC_THERMO_ID] ?? []))
    }
    if (url.endsWith(`/api/documents/${DOC_BJT_ID}/lesson-status`)) {
      return Promise.resolve(jsonResponse(IDLE_STATUS))
    }
    if (url.endsWith(`/api/lessons/${LESSON_SUMMARY_1.lesson_id}`)) {
      return Promise.resolve(jsonResponse(LESSON_PLAN_1))
    }
    if (url.endsWith(`/api/lessons/${LESSON_SUMMARY_2.lesson_id}`)) {
      return Promise.resolve(jsonResponse(LESSON_PLAN_2))
    }
    return Promise.resolve(jsonResponse({ detail: `Unhandled ${url}` }, 404))
  })
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('Day 2 Dashboard UI', () => {
  it('renders welcome section, real overview counts, quick actions, documents, lessons, and recent activity', async () => {
    mockWorkspaceApi()
    render(<App />)

    expect(
      await screen.findByRole('heading', { name: /Welcome to your learning space/i }),
    ).toBeInTheDocument()

    // Overview counts from real backend records: 2 docs, 2 lessons, 4+3=7 topics
    expect(screen.getByText('Total documents')).toBeInTheDocument()
    expect(screen.getByText('Generated lessons')).toBeInTheDocument()
    expect(screen.getByText('Available topics')).toBeInTheDocument()
    expect(screen.getByText('7')).toBeInTheDocument()

    // Quick action cards
    expect(screen.getByText('Upload a PDF')).toBeInTheDocument()
    expect(screen.getByText('Explore Documents')).toBeInTheDocument()
    expect(screen.getAllByText('Continue Learning').length).toBeGreaterThanOrEqual(1)

    // Real document cards & lessons
    expect(screen.getByRole('heading', { name: 'BJT Biasing Problems' })).toBeInTheDocument()
    expect(screen.getByText('75 pages')).toBeInTheDocument()
    expect(screen.getByText('2 lessons available')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Thermodynamics First Law' })).toBeInTheDocument()

    expect(screen.getByRole('heading', { name: 'BJT DC Biasing Analysis' })).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Voltage-Divider Biasing Design' }),
    ).toBeInTheDocument()

    // Real timestamp-derived activity entries
    expect(screen.getByText('Added BJT Biasing Problems')).toBeInTheDocument()
    expect(screen.getByText('Generated BJT DC Biasing Analysis')).toBeInTheDocument()
  })

  it('displays honest empty states when SQLite has no documents or lessons', async () => {
    mockWorkspaceApi({ docs: [] })
    render(<App />)

    expect(await screen.findByText('No documents uploaded yet')).toBeInTheDocument()
    expect(screen.getByText('No generated lessons yet')).toBeInTheDocument()
    expect(screen.getByText('No recent activity')).toBeInTheDocument()
  })

  it('displays error banner and recovers cleanly when Retry succeeds', async () => {
    const user = userEvent.setup()
    mockWorkspaceApi({ failOnce: true })
    render(<App />)

    const alerts = await screen.findAllByRole('alert')
    expect(alerts[0]).toHaveTextContent(/Database temporarily busy/i)

    const retryButtons = screen.getAllByRole('button', { name: /Retry/i })
    await user.click(retryButtons[0])

    expect(
      await screen.findByRole('heading', { name: 'BJT Biasing Problems' }),
    ).toBeInTheDocument()
  })

  it('filters documents and lessons live via header search input', async () => {
    const user = userEvent.setup()
    mockWorkspaceApi()
    render(<App />)

    await screen.findByRole('heading', { name: 'BJT Biasing Problems' })

    const searchInput = screen.getByRole('searchbox', {
      name: /Search documents or lessons/i,
    })
    await user.type(searchInput, 'Thermodynamics')

    expect(
      screen.getByRole('heading', { name: 'Thermodynamics First Law' }),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: 'BJT Biasing Problems' }),
    ).not.toBeInTheDocument()
    expect(
      screen.getByText(/No lessons match "Thermodynamics"/i),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Clear search/i }))
    expect(
      await screen.findByRole('heading', { name: 'BJT Biasing Problems' }),
    ).toBeInTheDocument()
  })

  it('navigates directly to selected lesson in Studio and supports sidebar/mobile drawer toggles', async () => {
    const user = userEvent.setup()
    mockWorkspaceApi()
    render(<App />)

    await screen.findByRole('heading', { name: 'Voltage-Divider Biasing Design' })

    // Sidebar collapse toggle
    const collapseBtn = screen.getByRole('button', { name: /Collapse sidebar/i })
    await user.click(collapseBtn)
    expect(screen.getByRole('button', { name: /Expand sidebar/i })).toBeInTheDocument()

    // Mobile drawer toggle & Escape close
    await user.click(screen.getByRole('button', { name: /Open navigation menu/i }))
    const drawer = await screen.findByRole('dialog', { name: /Mobile navigation/i })
    expect(within(drawer).getByText('Dashboard')).toBeInTheDocument()
    await user.keyboard('{Escape}')
    await waitFor(() => {
      expect(
        screen.queryByRole('dialog', { name: /Mobile navigation/i }),
      ).not.toBeInTheDocument()
    })

    // Click Continue Learning specifically on the second lesson (Voltage-Divider Biasing Design)
    const secondLessonHeading = screen.getByRole('heading', {
      name: 'Voltage-Divider Biasing Design',
    })
    const secondLessonCard = secondLessonHeading.closest('article')
    expect(secondLessonCard).not.toBeNull()
    await user.click(
      within(secondLessonCard!).getByRole('button', { name: /Continue Learning/i }),
    )

    expect(
      await screen.findByRole('heading', { name: 'Voltage-Divider Biasing Design' }),
    ).toBeInTheDocument()
    expect(
      (await screen.findAllByText('Thevenin Base Reduction')).length,
    ).toBeGreaterThanOrEqual(1)
  })
})
