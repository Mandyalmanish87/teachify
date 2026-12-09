import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { DocumentDetail, DocumentSummary } from './types/document'
import type { LessonPlan, LessonSummary } from './types/lesson'
import type { GroundedAnswerResponse } from './types/qa'

const DOC_ID = 'doc-qa-bjt'

const BJT_SUMMARY: DocumentSummary = {
  document_id: DOC_ID,
  filename: 'BJT_Biasing_Problems.pdf',
  file_size_bytes: 341600,
  page_count: 2,
  extracted_characters: 420,
  section_count: 2,
  has_selectable_text: true,
  heading_source: 'toc',
  text_page_count: 2,
  empty_page_count: 0,
  ocr_needed_page_count: 0,
  extraction_status: 'completed',
  extractor_version: '2.0',
  metadata: {
    title: 'BJT Biasing Problems',
    author: 'Instructor',
    subject: 'Analog Electronics',
    creator: 'LaTeX',
  },
  created_at: '2026-12-09T12:00:00Z',
}

const BJT_DETAIL: DocumentDetail = {
  ...BJT_SUMMARY,
  pages: [
    {
      page_number: 1,
      text: '1. Fixed-Bias Circuit\nCollector current ICQ depends directly on beta.',
      char_count: 68,
      word_count: 10,
      has_meaningful_text: true,
      needs_ocr: false,
    },
    {
      page_number: 2,
      text: '2. Voltage-Divider Bias\nThevenin equivalent Vth = Vcc * R2 / (R1 + R2) stabilizes Q-point.',
      char_count: 90,
      word_count: 14,
      has_meaningful_text: true,
      needs_ocr: false,
    },
  ],
  sections: [
    {
      id: `${DOC_ID}:sec:0`,
      order_index: 0,
      title: '1. Fixed-Bias Circuit',
      level: 1,
      page_start: 1,
      page_end: 1,
      source: 'toc',
      excerpt: 'Collector current depends on beta.',
    },
    {
      id: `${DOC_ID}:sec:1`,
      order_index: 1,
      title: '2. Voltage-Divider Bias',
      level: 1,
      page_start: 2,
      page_end: 2,
      source: 'toc',
      excerpt: 'Thevenin equivalent stabilizes Q-point.',
    },
  ],
  note: null,
}

const LESSON_SUMMARY: LessonSummary = {
  lesson_id: 'lesson-qa-1',
  document_id: DOC_ID,
  document_title: 'BJT Biasing Problems',
  document_type: 'textbook',
  subject: 'BJT DC Biasing Analysis',
  overview: 'Core biasing circuits.',
  topic_count: 1,
  selected_section_id: null,
  provider: 'gemini',
  model: 'gemini-3.7-flash',
  created_at: '2026-12-09T12:05:00Z',
}

const LESSON_PLAN: LessonPlan = {
  lesson_id: LESSON_SUMMARY.lesson_id,
  document_id: DOC_ID,
  document_title: 'BJT Biasing Problems',
  document_type: 'textbook',
  subject: LESSON_SUMMARY.subject,
  overview: LESSON_SUMMARY.overview,
  teaching_sequence_rationale: 'Progress from fixed bias to voltage-divider bias.',
  source_refs: [{ document_id: DOC_ID, page_number: 1, section_id: `${DOC_ID}:sec:0`, quote_snippet: '' }],
  generation_metadata: {
    provider: 'gemini',
    model: 'gemini-3.7-flash',
    latency_ms: 900,
    context_strategy: 'full_document',
    pages_used: [1, 2],
    context_truncated: false,
    selected_section_id: null,
    input_tokens: 200,
    output_tokens: 120,
    reused_cached: true,
    fallback_used: false,
    staged_generation: true,
  },
  created_at: LESSON_SUMMARY.created_at,
  topics: [
    {
      id: 'topic-qa-1',
      order_index: 0,
      title: 'Voltage-Divider Bias',
      summary: 'Stabilizing the operating point.',
      supplementary_guidance: '',
      subtopics: ['Thevenin divider'],
      prerequisites: ['KVL'],
      estimated_minutes: 10,
      teaching_strategy: {
        approach: 'worked_example',
        rationale: 'Reduce divider first.',
        pacing_minutes: 10,
        adaptation_notes: '',
      },
      learning_objectives: [],
      key_concepts: [],
      equations: [],
      visual_suggestions: [],
      examples: [],
      quiz_questions: [],
      source_refs: [{ document_id: DOC_ID, page_number: 1, section_id: `${DOC_ID}:sec:0`, quote_snippet: '' }],
    },
  ],
}

const GROUNDED_ANSWER: GroundedAnswerResponse = {
  document_id: DOC_ID,
  document_title: 'BJT Biasing Problems',
  question: 'How is Vth calculated?',
  grounding_status: 'grounded',
  main_explanation: 'Thevenin voltage Vth is computed as Vcc * R2 / (R1 + R2) at the open base terminal.',
  supplementary_explanation: 'Think of R1 and R2 as a potentiometer before base loading.',
  document_evidence_summary: 'Page 2 states the voltage-divider equation directly.',
  key_concepts: [],
  equations: [
    {
      label: 'Thevenin Base Voltage',
      latex: 'V_{th} = V_{CC} \\cdot R_2 / (R_1 + R_2)',
      meaning: 'Divider node voltage.',
      source_refs: [{ document_id: DOC_ID, page_number: 2, section_id: `${DOC_ID}:sec:1`, quote_snippet: '' }],
    },
  ],
  examples: [],
  source_refs: [{ document_id: DOC_ID, page_number: 2, section_id: `${DOC_ID}:sec:1`, quote_snippet: '' }],
  follow_up_suggestions: ['Why does RE stabilize ICQ?'],
  retrieval: {
    total_pages: 2,
    text_pages_searched: 2,
    ocr_needed_pages_skipped: [],
    empty_pages_skipped: [],
    pages_retrieved: [2],
    matched_keywords: ['vth', 'divider'],
    context_chars: 90,
    truncated: false,
    has_relevant_matches: true,
  },
  provider: 'gemini',
  model: 'gemini-3.7-flash',
  latency_ms: 620,
  fallback_used: false,
  input_tokens: 180,
  output_tokens: 95,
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

describe('Day 5 Document-Grounded Tutor QA UI', () => {
  it('handles provider error + retry, displays grounded explanation with equation & page citation, and navigates to cited PDF page', async () => {
    const user = userEvent.setup()
    let askAttempts = 0

    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/health')) {
        return Promise.resolve(
          jsonResponse({ status: 'ok', app: 'AI Learning Studio', version: '0.2.0', database: 'ok' }),
        )
      }
      if (url.endsWith('/api/documents')) {
        return Promise.resolve(jsonResponse([BJT_SUMMARY]))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}`)) {
        return Promise.resolve(jsonResponse(BJT_DETAIL))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lessons`)) {
        return Promise.resolve(jsonResponse([LESSON_SUMMARY]))
      }
      if (url.endsWith(`/api/lessons/${LESSON_SUMMARY.lesson_id}`)) {
        return Promise.resolve(jsonResponse(LESSON_PLAN))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lesson-status`)) {
        return Promise.resolve(
          jsonResponse({
            job_id: null,
            document_id: DOC_ID,
            status: 'idle',
            stage: 'idle',
            message: 'Idle',
            total_topics: 0,
            completed_topics: 0,
            current_topic_title: '',
            active_model: '',
            resumed_from_partial: false,
            error_code: '',
            error_detail: '',
            lesson_id: null,
            updated_at: '',
          }),
        )
      }
      if (url.endsWith('/api/ai/ask') && method === 'POST') {
        askAttempts += 1
        if (askAttempts === 1) {
          return Promise.resolve(
            jsonResponse(
              { detail: 'Model timed out while generating answer.', code: 'ai_timeout' },
              504,
            ),
          )
        }
        return Promise.resolve(jsonResponse(GROUNDED_ANSWER))
      }
      return Promise.resolve(jsonResponse({ detail: 'Not found' }, 404))
    })

    render(<App />)

    await user.click(await screen.findByRole('button', { name: /Enter board/i }))
    const input = await screen.findByRole('textbox', { name: /Ask a follow-up question/i })
    await user.type(input, 'How is Vth calculated?')
    await user.click(screen.getByRole('button', { name: /Ask AI Tutor/i }))

    // Attempt 1 error banner + Retry Answer preserving query
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/Model timed out while generating answer\./i)

    await user.click(screen.getByRole('button', { name: /Retry Answer/i }))

    const answerCard = await screen.findByRole('status', { name: /Grounded AI Tutor Answer/i })
    expect(within(answerCard).getByText('Grounded in PDF')).toBeInTheDocument()
    expect(within(answerCard).getByText('Retrieved p. 2')).toBeInTheDocument()
    expect(
      within(answerCard).getByText(/Thevenin voltage Vth is computed as/i),
    ).toBeInTheDocument()
    expect(within(answerCard).getByText(/Supplementary Intuition/i)).toBeInTheDocument()
    expect(within(answerCard).getByText('Thevenin Base Voltage')).toBeInTheDocument()

    // Clicking cited p. 2 opens Source PDF Reader on exact page 2
    await user.click(within(answerCard).getByRole('button', { name: /p\. 2/i }))
    expect(await screen.findByText('PAGE 2 OF 2')).toBeInTheDocument()
    expect(screen.getByText(/Inspecting source citation on Page 2\./i)).toBeInTheDocument()
  })
})
