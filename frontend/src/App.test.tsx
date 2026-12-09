import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { DocumentDetail, DocumentSummary } from './types/document'
import type { LessonGenerationStatus, LessonPlan, LessonSummary } from './types/lesson'

const DOC_ID = 'doc-calc-1'

const SAMPLE_DOC_SUMMARY: DocumentSummary = {
  document_id: DOC_ID,
  filename: 'calculus.pdf',
  file_size_bytes: 20480,
  page_count: 2,
  extracted_characters: 210,
  section_count: 2,
  has_selectable_text: true,
  heading_source: 'toc',
  metadata: {
    title: 'Calculus Foundations',
    author: 'Ada Lovelace',
    subject: 'Calculus',
    creator: 'PyMuPDF',
  },
  created_at: '2026-12-09T12:00:00Z',
}

const SAMPLE_DOC_DETAIL: DocumentDetail = {
  ...SAMPLE_DOC_SUMMARY,
  pages: [
    {
      page_number: 1,
      text: '1. Derivatives\nDerivatives measure the instantaneous rate of change.',
      char_count: 68,
      word_count: 10,
    },
    {
      page_number: 2,
      text: '2. Integrals\nDefinite integrals accumulate signed area under a curve.',
      char_count: 68,
      word_count: 10,
    },
  ],
  sections: [
    {
      id: `${DOC_ID}:sec:0`,
      order_index: 0,
      title: '1. Derivatives',
      level: 1,
      page_start: 1,
      page_end: 1,
      source: 'toc',
      excerpt: 'Derivatives measure the instantaneous rate of change.',
    },
    {
      id: `${DOC_ID}:sec:1`,
      order_index: 1,
      title: '2. Integrals',
      level: 1,
      page_start: 2,
      page_end: 2,
      source: 'toc',
      excerpt: 'Definite integrals accumulate signed area under a curve.',
    },
  ],
  note: null,
}

const SAMPLE_LESSON: LessonPlan = {
  lesson_id: 'lesson-1',
  document_id: DOC_ID,
  document_title: 'Calculus Foundations',
  document_type: 'textbook',
  subject: 'Differential & Integral Calculus',
  overview: 'Core introduction connecting rates of change and area accumulation.',
  teaching_sequence_rationale: 'Teach derivatives before integrals to connect slopes and area.',
  source_refs: [
    {
      document_id: DOC_ID,
      page_number: 1,
      section_id: `${DOC_ID}:sec:0`,
      quote_snippet: 'instantaneous rate of change',
    },
  ],
  generation_metadata: {
    provider: 'gemini',
    model: 'gemini-3.1-flash-lite',
    latency_ms: 4200,
    context_strategy: 'full_document',
    pages_used: [1, 2],
    context_truncated: false,
    selected_section_id: null,
    input_tokens: 300,
    output_tokens: 210,
    reused_cached: false,
    fallback_used: true,
    staged_generation: true,
  },
  created_at: '2026-12-09T12:05:00Z',
  topics: [
    {
      id: 'lesson-1:topic:0',
      order_index: 0,
      title: 'Derivatives as Instantaneous Rates',
      summary: 'Explains how derivatives capture instantaneous change.',
      supplementary_guidance: 'Contrast trip average speed with a live speedometer.',
      subtopics: ['Rate of change', 'Tangent slope'],
      prerequisites: ['Linear functions'],
      estimated_minutes: 15,
      teaching_strategy: {
        approach: 'first_principles',
        rationale: 'Build intuition visually before formal rules.',
        pacing_minutes: 15,
        adaptation_notes: '',
      },
      learning_objectives: [
        {
          id: 'obj-1',
          description: 'Define instantaneous rate of change.',
          bloom_level: 'understand',
          source_refs: [
            {
              document_id: DOC_ID,
              page_number: 1,
              section_id: `${DOC_ID}:sec:0`,
              quote_snippet: 'instantaneous rate of change',
            },
          ],
        },
      ],
      key_concepts: [
        {
          term: 'Derivative',
          source_definition: 'Measure of instantaneous rate of change.',
          teacher_explanation: 'How fast a curve rises at a single x value.',
          source_refs: [
            {
              document_id: DOC_ID,
              page_number: 1,
              section_id: `${DOC_ID}:sec:0`,
              quote_snippet: '',
            },
          ],
        },
      ],
      equations: [],
      visual_suggestions: [],
      examples: [],
      quiz_questions: [
        {
          id: 'q-1',
          question_type: 'conceptual',
          prompt: 'What does a derivative tell you at a single point?',
          options: [],
          expected_answer: 'The instantaneous rate of change (slope of the tangent).',
          hint: 'Check page 1.',
          explanation: 'Page 1 defines derivatives via instantaneous rate of change.',
          source_refs: [
            {
              document_id: DOC_ID,
              page_number: 1,
              section_id: `${DOC_ID}:sec:0`,
              quote_snippet: '',
            },
          ],
        },
      ],
      source_refs: [
        {
          document_id: DOC_ID,
          page_number: 1,
          section_id: `${DOC_ID}:sec:0`,
          quote_snippet: '',
        },
      ],
    },
    {
      id: 'lesson-1:topic:1',
      order_index: 1,
      title: 'Definite Integrals & Signed Area',
      summary: 'Connects definite integration to accumulating area under curves.',
      supplementary_guidance: '',
      subtopics: ['Area accumulation'],
      prerequisites: ['Derivatives as Instantaneous Rates'],
      estimated_minutes: 20,
      teaching_strategy: {
        approach: 'visual_analogy',
        rationale: 'Accumulate thin rectangles under a graph.',
        pacing_minutes: 20,
        adaptation_notes: '',
      },
      learning_objectives: [
        {
          id: 'obj-2',
          description: 'Interpret a definite integral as signed area.',
          bloom_level: 'understand',
          source_refs: [
            {
              document_id: DOC_ID,
              page_number: 2,
              section_id: `${DOC_ID}:sec:1`,
              quote_snippet: 'signed area under a curve',
            },
          ],
        },
      ],
      key_concepts: [],
      equations: [],
      visual_suggestions: [],
      examples: [],
      quiz_questions: [
        {
          id: 'q-2',
          question_type: 'conceptual',
          prompt: 'What quantity does a definite integral accumulate?',
          options: [],
          expected_answer: 'Signed area under the curve.',
          hint: 'Look at page 2.',
          explanation: 'Page 2 states definite integrals accumulate signed area.',
          source_refs: [
            {
              document_id: DOC_ID,
              page_number: 2,
              section_id: `${DOC_ID}:sec:1`,
              quote_snippet: '',
            },
          ],
        },
      ],
      source_refs: [
        {
          document_id: DOC_ID,
          page_number: 2,
          section_id: `${DOC_ID}:sec:1`,
          quote_snippet: '',
        },
      ],
    },
  ],
}

const IDLE_STATUS: LessonGenerationStatus = {
  job_id: null,
  document_id: DOC_ID,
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

afterEach(() => {
  vi.restoreAllMocks()
})

describe('Phase 2 AI Lesson Planner workflow', () => {
  it('shows real staged progress, generates learning path, expands topics, inspects source page, and shows fallback badge', async () => {
    const user = userEvent.setup()
    let savedLessons: LessonSummary[] = []
    let currentStatus: LessonGenerationStatus = IDLE_STATUS
    let resolveGenerate: ((value: Response) => void) | null = null

    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/health')) {
        return Promise.resolve(
          jsonResponse({ status: 'ok', app: 'AI Learning Studio', version: '0.2.0', database: 'ok' }),
        )
      }
      if (url.endsWith('/api/documents') && method === 'GET') {
        return Promise.resolve(jsonResponse([SAMPLE_DOC_SUMMARY]))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}`) && method === 'GET') {
        return Promise.resolve(jsonResponse(SAMPLE_DOC_DETAIL))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lessons`) && method === 'GET') {
        return Promise.resolve(jsonResponse(savedLessons))
      }
      if (url.endsWith(`/api/lessons/${SAMPLE_LESSON.lesson_id}`) && method === 'GET') {
        return Promise.resolve(jsonResponse(SAMPLE_LESSON))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lesson-status`) && method === 'GET') {
        return Promise.resolve(jsonResponse(currentStatus))
      }
      if (url.endsWith('/api/lessons/generate') && method === 'POST') {
        currentStatus = {
          job_id: 'job-1',
          document_id: DOC_ID,
          status: 'running',
          stage: 'generating_topics',
          message: 'Stage 2 of 2: Generating topic 2 of 2 — Definite Integrals & Signed Area',
          total_topics: 2,
          completed_topics: 1,
          current_topic_title: 'Definite Integrals & Signed Area',
          active_model: 'gemini-3.1-flash-lite',
          resumed_from_partial: false,
          error_code: '',
          error_detail: '',
          lesson_id: null,
          updated_at: '2026-12-09T12:04:00Z',
        }
        savedLessons = [
          {
            lesson_id: SAMPLE_LESSON.lesson_id,
            document_id: DOC_ID,
            document_title: SAMPLE_LESSON.document_title,
            document_type: SAMPLE_LESSON.document_type,
            subject: SAMPLE_LESSON.subject,
            overview: SAMPLE_LESSON.overview,
            topic_count: 2,
            selected_section_id: null,
            provider: 'gemini',
            model: 'gemini-3.1-flash-lite',
            created_at: SAMPLE_LESSON.created_at,
          },
        ]
        return new Promise<Response>((resolve) => {
          resolveGenerate = resolve
        })
      }
      return Promise.resolve(jsonResponse({ detail: `Unhandled ${method} ${url}` }, 404))
    })

    render(<App />)

    await screen.findByText('Calculus Foundations')
    await user.click(screen.getByRole('button', { name: /Prepare Whiteboard Lesson/i }))

    expect(
      await screen.findByRole('heading', { name: 'Calculus Foundations' }),
    ).toBeInTheDocument()

    const generateButton = screen.getByRole('button', { name: /Generate Learning Path/i })
    await user.click(generateButton)

    // Real SQLite-backed staged progress appears without fake percentages
    expect(
      await screen.findByText(/Stage 2 of 2: Generating topic 2 of 2/i),
    ).toBeInTheDocument()
    expect(screen.getByText('1 of 2 topics saved')).toBeInTheDocument()
    expect(screen.getByText(/Active model: gemini-3\.1-flash-lite/i)).toBeInTheDocument()

    currentStatus = {
      ...currentStatus,
      status: 'completed',
      stage: 'completed',
      completed_topics: 2,
      lesson_id: SAMPLE_LESSON.lesson_id,
      message: 'Learning path verified and saved to SQLite.',
    }
    resolveGenerate!(jsonResponse(SAMPLE_LESSON, 201))

    expect(
      (await screen.findAllByText('Differential & Integral Calculus')).length,
    ).toBeGreaterThanOrEqual(1)

    // Switch to Lesson Path curriculum view to test full outline expansion & upcoming notes
    await user.click(screen.getByRole('tab', { name: /Lesson Path/i }))

    expect(
      await screen.findByRole('heading', { name: 'Differential & Integral Calculus' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Fallback model')).toBeInTheDocument()
    expect(
      screen.getAllByText('Derivatives as Instantaneous Rates').length,
    ).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('Definite Integrals & Signed Area')).toBeInTheDocument()

    // Expand second topic and inspect its learning objective
    await user.click(
      screen.getByRole('button', { name: /Definite Integrals & Signed Area/i }),
    )
    expect(
      await screen.findByText('Interpret a definite integral as signed area.'),
    ).toBeInTheDocument()

    // Select second topic for future studio & verify upcoming modules are honestly labeled
    await user.click(screen.getByRole('button', { name: /^Select Topic$/i }))
    expect(
      screen.getByText(/PREPARED TOPIC FOR UPCOMING LEARNING STUDIO/i),
    ).toBeInTheDocument()
    expect(screen.getByText('Upcoming · Phase 3')).toBeInTheDocument()

    // Click a page 2 citation badge and verify PageTextExplorer opens on Page 2
    const page2Badges = screen.getAllByRole('button', { name: /p\. 2/i })
    await user.click(page2Badges[0])
    expect(await screen.findByText('PAGE 2 OF 2')).toBeInTheDocument()
    expect(screen.getByText(/Inspecting source citation on Page 2\./i)).toBeInTheDocument()
  })

  it('displays clear overload guidance and partial resume option when backend reports partial failure', async () => {
    const user = userEvent.setup()
    let statusPayload: LessonGenerationStatus = IDLE_STATUS

    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/health')) {
        return Promise.resolve(
          jsonResponse({ status: 'ok', app: 'AI Learning Studio', version: '0.2.0', database: 'ok' }),
        )
      }
      if (url.endsWith('/api/documents')) {
        return Promise.resolve(jsonResponse([SAMPLE_DOC_SUMMARY]))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}`)) {
        return Promise.resolve(jsonResponse(SAMPLE_DOC_DETAIL))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lessons`)) {
        return Promise.resolve(jsonResponse([]))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lesson-status`)) {
        return Promise.resolve(jsonResponse(statusPayload))
      }
      if (url.endsWith('/api/lessons/generate') && method === 'POST') {
        statusPayload = {
          job_id: 'job-partial',
          document_id: DOC_ID,
          status: 'partial_failed',
          stage: 'failed',
          message: 'All configured AI models are temporarily overloaded.',
          total_topics: 2,
          completed_topics: 1,
          current_topic_title: 'Definite Integrals',
          active_model: 'gemini-3.1-flash-lite',
          resumed_from_partial: false,
          error_code: 'ai_provider_overloaded',
          error_detail: 'All configured AI models are temporarily overloaded.',
          lesson_id: null,
          updated_at: '2026-12-09T12:04:00Z',
        }
        return Promise.resolve(
          jsonResponse(
            {
              detail: 'All configured AI models are temporarily overloaded.',
              code: 'ai_provider_overloaded',
            },
            503,
          ),
        )
      }
      return Promise.resolve(jsonResponse({ detail: 'Not found' }, 404))
    })

    render(<App />)
    await screen.findByText('Calculus Foundations')
    await user.click(screen.getByRole('button', { name: /Prepare Whiteboard Lesson/i }))
    await screen.findByRole('heading', { name: 'Calculus Foundations' })

    await user.click(screen.getByRole('button', { name: /Generate Learning Path/i }))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Temporary AI Provider Overload/i)
    })
    expect(screen.getByText(/1 of 2 topics were completed and verified/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Resume Learning Path/i })).toBeInTheDocument()
  })
})
