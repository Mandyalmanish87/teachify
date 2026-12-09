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
      text: '2. Voltage-Divider Bias\nThevenin equivalent simplifies base loop analysis with RE emitter stability.',
      char_count: 92,
      word_count: 14,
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
    {
      id: `${DOC_BJT_ID}:sec:1`,
      order_index: 1,
      title: '2. Voltage-Divider Bias',
      level: 1,
      page_start: 2,
      page_end: 2,
      source: 'toc',
      excerpt: 'Thevenin equivalent simplifies base loop analysis.',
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
  topic_count: 2,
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
  topic_count: 1,
  selected_section_id: `${DOC_BJT_ID}:sec:1`,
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
    pages_used: [1, 2],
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
      supplementary_guidance: 'Notice how beta variation directly shifts ICQ.',
      subtopics: ['Base current'],
      prerequisites: ['Ohms Law'],
      estimated_minutes: 10,
      teaching_strategy: {
        approach: 'worked_example',
        rationale: 'Establish IB first before IC.',
        pacing_minutes: 10,
        adaptation_notes: '',
      },
      learning_objectives: [
        {
          id: 'obj-1',
          description: 'Compute IBQ and ICQ using base-emitter KVL.',
          bloom_level: 'apply',
          source_refs: [],
        },
      ],
      key_concepts: [
        {
          term: 'Q-Point',
          source_definition: 'DC operating point (ICQ, VCEQ) without AC signal.',
          teacher_explanation: 'Sets where the transistor sits on its load line.',
          source_refs: [
            { document_id: DOC_BJT_ID, page_number: 1, section_id: null, quote_snippet: '' },
          ],
        },
      ],
      equations: [
        {
          label: 'Base Current Equation',
          latex: 'I_B = (V_{CC} - V_{BE}) / R_B',
          meaning: 'Fixed-bias base current set directly by VCC and RB.',
          source_refs: [
            { document_id: DOC_BJT_ID, page_number: 1, section_id: null, quote_snippet: '' },
          ],
        },
      ],
      visual_suggestions: [],
      examples: [],
      quiz_questions: [
        {
          id: 'q-1',
          question_type: 'conceptual',
          prompt: 'Which parameter strongly shifts fixed-bias ICQ?',
          options: [],
          expected_answer: 'Transistor current gain beta.',
          hint: 'Think about IC = beta * IB.',
          explanation: 'Because IB is constant, collector current changes proportionally with beta.',
          source_refs: [],
        },
      ],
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
      summary: 'Reduce dual bias resistors to Rth and Vth for stability.',
      equations: [
        {
          label: 'Thevenin Voltage',
          latex: 'V_{TH} = V_{CC} \\cdot R_2 / (R_1 + R_2)',
          meaning: 'Open-circuit voltage at the base divider node.',
          source_refs: [
            { document_id: DOC_BJT_ID, page_number: 2, section_id: null, quote_snippet: '' },
          ],
        },
      ],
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

describe('AI Learning Studio Ahaboard-Inspired Redesign', () => {
  it('renders question-first Explore landing with subject shortcuts, saved classrooms, and recent PDFs', async () => {
    const user = userEvent.setup()
    mockWorkspaceApi()
    render(<App />)

    expect(
      await screen.findByRole('heading', { name: /Turn any PDF or question/i }),
    ).toBeInTheDocument()

    const questionInput = screen.getByPlaceholderText(
      /What would you like to understand today\?/i,
    )
    expect(questionInput).toBeInTheDocument()

    // Subject shortcuts populate question composer
    await user.click(screen.getByRole('button', { name: 'Physics' }))
    expect((questionInput as HTMLTextAreaElement).value).toMatch(/fundamental laws/i)

    // Saved lessons and real PDFs appear cleanly below
    expect(await screen.findByRole('heading', { name: 'BJT DC Biasing Analysis' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Voltage-Divider Biasing Design' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'BJT Biasing Problems' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Thermodynamics First Law' })).toBeInTheDocument()
  })

  it('displays honest empty states and recovers via Retry when API errors', async () => {
    const user = userEvent.setup()
    mockWorkspaceApi({ failOnce: true })
    render(<App />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/Database temporarily busy/i)

    await user.click(screen.getByRole('button', { name: /Retry/i }))
    expect(
      await screen.findByRole('heading', { name: 'BJT Biasing Problems' }),
    ).toBeInTheDocument()
  })

  it('enters Teaching Whiteboard from Continue Learning with progressive step controls, mode toggle, and grounded follow-up search', async () => {
    const user = userEvent.setup()
    mockWorkspaceApi()
    render(<App />)

    const lessonHeading = await screen.findByRole('heading', {
      name: 'Voltage-Divider Biasing Design',
    })
    const card = lessonHeading.closest('article')
    expect(card).not.toBeNull()
    await user.click(within(card!).getByRole('button', { name: /Enter board/i }))

    const whiteboard = await screen.findByRole('region', { name: /Teaching whiteboard/i })
    expect(within(whiteboard).getByText('Thevenin Base Reduction')).toBeInTheDocument()
    expect(within(whiteboard).getByText('Step 1 of 4')).toBeInTheDocument()

    // Progressive step reveal advances from overview to concept & equation
    await user.click(within(whiteboard).getByRole('button', { name: /Next Step/i }))
    expect(within(whiteboard).getByText('Step 2 of 4')).toBeInTheDocument()
    expect(within(whiteboard).getByText('Q-Point')).toBeInTheDocument()

    await user.click(within(whiteboard).getByRole('button', { name: /Next Step/i }))
    expect(within(whiteboard).getByText('Step 3 of 4')).toBeInTheDocument()
    expect(within(whiteboard).getByText('Thevenin Voltage')).toBeInTheDocument()

    // Text vs honest upcoming Voice mode toggle
    await user.click(within(whiteboard).getByRole('button', { name: /Voice \(Upcoming\)/i }))
    expect(
      within(whiteboard).getByText(/Synchronized TTS voice lecture playback arrives/i),
    ).toBeInTheDocument()

    // Grounded follow-up lookup matches real PDF pages without hallucinating answers
    const followUpInput = screen.getByRole('textbox', {
      name: /Ask a follow-up question/i,
    })
    await user.type(followUpInput, 'emitter stability')
    await user.click(screen.getByRole('button', { name: /Find in Lesson & PDF/i }))
    expect(await screen.findByText(/PDF matches:/i)).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'p. 2' }).length).toBeGreaterThanOrEqual(2)
  })

  it('supports filtering uploaded study materials in Library view and responsive mobile navigation', async () => {
    const user = userEvent.setup()
    mockWorkspaceApi()
    render(<App />)

    // Mobile menu opens cleanly
    await user.click(screen.getByRole('button', { name: /Open navigation menu/i }))
    const mobileNav = screen.getByRole('navigation', { name: /Mobile navigation/i })
    await user.click(within(mobileNav).getByRole('button', { name: /Study Materials/i }))

    expect(
      await screen.findByRole('heading', { name: /Your Study Library/i }),
    ).toBeInTheDocument()

    const filterInput = screen.getByRole('searchbox', {
      name: /Filter study materials and lessons/i,
    })
    await user.type(filterInput, 'Thermodynamics')

    await waitFor(() => {
      expect(screen.queryByRole('heading', { name: 'BJT Biasing Problems' })).not.toBeInTheDocument()
    })
    expect(
      screen.getByRole('heading', { name: 'Thermodynamics First Law' }),
    ).toBeInTheDocument()
  })
})
