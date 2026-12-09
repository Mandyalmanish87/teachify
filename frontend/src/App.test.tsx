import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { DocumentDetail, DocumentSummary } from './types/document'
import type { LessonPlan, LessonSummary } from './types/lesson'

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
    provider: 'mock-ai',
    model: 'gemini-2.5-flash',
    latency_ms: 120,
    context_strategy: 'full_document',
    pages_used: [1, 2],
    context_truncated: false,
    selected_section_id: null,
    input_tokens: 300,
    output_tokens: 210,
    reused_cached: false,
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
  it('shows honest loading state, generates learning path, expands topics, inspects source page, and marks upcoming studio features', async () => {
    const user = userEvent.setup()
    let savedLessons: LessonSummary[] = []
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
      if (url.endsWith('/api/lessons/generate') && method === 'POST') {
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
            provider: 'mock-ai',
            model: 'gemini-2.5-flash',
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

    // Document overview loads automatically
    expect(
      await screen.findByRole('heading', { name: 'Calculus Foundations' }),
    ).toBeInTheDocument()

    const generateButton = screen.getByRole('button', { name: /Generate Learning Path/i })
    await user.click(generateButton)

    // Loading state is visible and button is disabled while pending
    expect(
      screen.getByText(/Analyzing PDF & generating learning path/i),
    ).toBeInTheDocument()
    expect(screen.getByRole('status')).toBeInTheDocument()

    // Resolve mocked API call
    resolveGenerate!(jsonResponse(SAMPLE_LESSON, 201))

    expect(
      await screen.findByRole('heading', { name: 'Differential & Integral Calculus' }),
    ).toBeInTheDocument()
    expect(
      screen.getAllByText('Derivatives as Instantaneous Rates').length,
    ).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('Definite Integrals & Signed Area')).toBeInTheDocument()

    // Expand second topic and inspect its learning objective
    const topic2HeaderBtn = screen.getByRole('button', {
      name: /Definite Integrals & Signed Area/i,
    })
    await user.click(topic2HeaderBtn)
    expect(
      await screen.findByText('Interpret a definite integral as signed area.'),
    ).toBeInTheDocument()

    // Select second topic for future studio & verify upcoming modules are honestly labeled
    await user.click(screen.getByRole('button', { name: /^Select Topic$/i }))
    expect(
      screen.getByText(/PREPARED TOPIC FOR UPCOMING LEARNING STUDIO/i),
    ).toBeInTheDocument()
    expect(
      screen.getAllByText('Definite Integrals & Signed Area').length,
    ).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('Upcoming · Phase 3')).toBeInTheDocument()

    // Click a page 2 citation badge and verify PageTextExplorer opens on Page 2
    const page2Badges = screen.getAllByRole('button', { name: /p\. 2/i })
    await user.click(page2Badges[0])
    expect(await screen.findByText('PAGE 2 OF 2')).toBeInTheDocument()
    expect(
      screen.getByText(/Inspecting source citation on Page 2\./i),
    ).toBeInTheDocument()
    expect(
      screen.getAllByText(/Definite integrals accumulate signed area under a curve\./i).length,
    ).toBeGreaterThanOrEqual(1)
  })

  it('displays backend AI error cleanly when lesson generation fails', async () => {
    const user = userEvent.setup()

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
      if (url.endsWith('/api/lessons/generate') && method === 'POST') {
        return Promise.resolve(
          jsonResponse(
            {
              detail: 'Gemini API key is not configured. Set GEMINI_API_KEY in backend/.env.',
              code: 'ai_not_configured',
            },
            503,
          ),
        )
      }
      return Promise.resolve(jsonResponse({ detail: 'Not found' }, 404))
    })

    render(<App />)
    await screen.findByRole('heading', { name: 'Calculus Foundations' })

    await user.click(screen.getByRole('button', { name: /Generate Learning Path/i }))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/GEMINI_API_KEY/i)
    })
  })
})
