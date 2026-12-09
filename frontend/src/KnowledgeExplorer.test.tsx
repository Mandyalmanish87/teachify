import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { DocumentDetail } from './types/document'
import type { DocumentKnowledgeResponse, UnderstandingJobStatus } from './types/knowledge'

const DOC_ID = 'doc-day6-knowledge'

const SAMPLE_DOC: DocumentDetail = {
  document_id: DOC_ID,
  filename: 'BJT_Sample.pdf',
  file_size_bytes: 204800,
  page_count: 10,
  extracted_characters: 5400,
  section_count: 2,
  has_selectable_text: true,
  heading_source: 'toc',
  text_page_count: 10,
  empty_page_count: 0,
  ocr_needed_page_count: 0,
  extraction_status: 'completed',
  extractor_version: '2.0',
  extracted_at: '2026-12-09T18:00:00Z',
  extraction_error: '',
  metadata: {
    title: 'BJT Biasing Guide',
    author: 'Prof. Boylestad',
    subject: 'Electronics',
    creator: 'LaTeX',
  },
  created_at: '2026-12-09T17:55:00Z',
  pages: Array.from({ length: 10 }, (_, idx) => ({
    page_number: idx + 1,
    text:
      idx + 1 === 5
        ? 'Voltage-divider bias calculates Thevenin VTH = VCC * R2 / (R1 + R2).'
        : `Page ${idx + 1}: DC Biasing content.`,
    char_count: 68,
    word_count: 10,
    has_meaningful_text: true,
    needs_ocr: false,
  })),
  sections: [
    {
      id: `${DOC_ID}:sec:0`,
      order_index: 0,
      title: '1. Transistor Currents',
      level: 1,
      page_start: 1,
      page_end: 4,
      source: 'toc',
      excerpt: 'Base and collector current fundamentals.',
    },
    {
      id: `${DOC_ID}:sec:1`,
      order_index: 1,
      title: '2. Voltage-Divider Bias',
      level: 1,
      page_start: 5,
      page_end: 10,
      source: 'toc',
      excerpt: 'Thevenin equivalent simplifies divider bias.',
    },
  ],
  note: null,
}

const SAMPLE_KNOWLEDGE: DocumentKnowledgeResponse = {
  overview: {
    document_id: DOC_ID,
    title: 'BJT Biasing Guide',
    subject: 'Analog Electronics',
    document_type: 'textbook',
    short_description: 'Covers BJT DC current fundamentals and Voltage-Divider Bias.',
    learning_level: 'Undergraduate',
    language: 'English',
    total_pages: 10,
    chapter_count: 2,
    topic_count: 2,
    concept_count: 2,
    equation_count: 1,
    dependency_count: 1,
    structural_authority: 'toc',
    understanding_status: 'completed',
    understanding_version: '1.0',
    extractor_version: '2.0',
    generated_at: '2026-12-09T18:10:00Z',
    provider: 'gemini',
    model: 'gemini-3.7-flash',
  },
  chapters: [
    {
      id: 'ch_1',
      title: '1. Transistor Currents',
      description: 'Foundational DC terminal current relations.',
      order_index: 0,
      start_page: 1,
      end_page: 4,
      source_type: 'toc',
      source_section_id: `${DOC_ID}:sec:0`,
      topics: [
        {
          id: 'top_currents',
          title: 'Terminal Current Gains',
          description: 'Relates IC, IB, and IE using beta and alpha.',
          chapter_id: 'ch_1',
          start_page: 1,
          end_page: 4,
          order_index: 0,
          source_type: 'toc',
          source_pages: [1, 2],
          learning_objectives: ['Relate IC to IB using beta'],
          worked_examples: [],
          key_concepts: [
            {
              id: 'con_beta',
              name: 'DC Current Gain',
              definition: 'Ratio IC / IB in the active region.',
              explanation: 'Higher beta lowers required base current.',
              topic_id: 'top_currents',
              source_pages: [1],
              importance: 'foundational',
            },
          ],
          equations: [],
          prerequisites: [],
        },
      ],
    },
    {
      id: 'ch_2',
      title: '2. Voltage-Divider Bias',
      description: 'Independent bias stabilization via Thevenin equivalent.',
      order_index: 1,
      start_page: 5,
      end_page: 10,
      source_type: 'toc',
      source_section_id: `${DOC_ID}:sec:1`,
      topics: [
        {
          id: 'top_vdb',
          title: 'Thevenin Equivalent Bias',
          description: 'Converts R1 and R2 divider into VTH and RTH.',
          chapter_id: 'ch_2',
          start_page: 5,
          end_page: 7,
          order_index: 1,
          source_type: 'toc',
          source_pages: [5, 6],
          learning_objectives: ['Compute VTH and RTH'],
          worked_examples: ['Divider example on p. 5'],
          key_concepts: [
            {
              id: 'con_vth',
              name: 'Thevenin Voltage (VTH)',
              definition: 'Open-circuit voltage at the base node.',
              explanation: 'Simplifies base-emitter KVL loop.',
              topic_id: 'top_vdb',
              source_pages: [5],
              importance: 'core',
            },
          ],
          equations: [
            {
              id: 'eq_vth',
              name: 'Thevenin Open-Circuit Voltage',
              latex: 'V_{TH} = V_{CC} \\frac{R_2}{R_1 + R_2}',
              description: 'Base divider open-circuit potential.',
              variables: [
                {
                  symbol: 'V_TH',
                  name: 'Thevenin Voltage',
                  meaning: 'Equivalent base supply potential',
                  unit: 'V',
                },
              ],
              topic_id: 'top_vdb',
              source_pages: [5],
            },
          ],
          prerequisites: [
            {
              source_topic_id: 'top_vdb',
              prerequisite_topic_id: 'top_currents',
              relationship_reason: 'Solving IB from VTH requires active current gain.',
              confidence: 0.92,
            },
          ],
        },
      ],
    },
  ],
  prerequisites: [
    {
      source_topic_id: 'top_vdb',
      prerequisite_topic_id: 'top_currents',
      relationship_reason: 'Solving IB from VTH requires active current gain.',
      confidence: 0.92,
    },
  ],
  reused_cached: false,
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

describe('Day 6 Document Understanding & Knowledge Explorer UI', () => {
  it('handles partial batch failure + retry recovery, expands chapters, inspects equations/variables, and jumps to cited page', async () => {
    const user = userEvent.setup()
    let analyzed = false
    let understandAttempt = 0

    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      if (url.endsWith('/api/health')) {
        return Promise.resolve(
          jsonResponse({ status: 'ok', app: 'AI Learning Studio', version: '0.2.0', database: 'ok' }),
        )
      }
      if (url.endsWith('/api/documents')) {
        return Promise.resolve(jsonResponse([SAMPLE_DOC]))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}`)) {
        return Promise.resolve(jsonResponse(SAMPLE_DOC))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lessons`)) {
        return Promise.resolve(jsonResponse([]))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lesson-status`)) {
        return Promise.resolve(
          jsonResponse({ document_id: DOC_ID, status: 'idle', stage: 'idle', message: '' }),
        )
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/understanding`)) {
        const statusPayload: UnderstandingJobStatus = analyzed
          ? {
              job_id: 'ujob_1',
              document_id: DOC_ID,
              status: 'completed',
              stage: 'completed',
              message: 'Knowledge structure verified and saved.',
              completed_batches: 2,
              total_batches: 2,
              current_batch_label: '',
              understanding_version: '1.0',
              provider: 'gemini',
              active_model: 'gemini-3.7-flash',
              fallback_used: false,
              resumed_from_partial: true,
              needs_reprocessing: false,
              error_code: '',
              error_detail: '',
              updated_at: '2026-12-09T18:10:00Z',
            }
          : understandAttempt > 0
            ? {
                job_id: 'ujob_1',
                document_id: DOC_ID,
                status: 'partially_completed',
                stage: 'partially_completed',
                message: 'Paused after 1 batch(es); click Retry to resume.',
                completed_batches: 1,
                total_batches: 2,
                current_batch_label: 'Chapter 2',
                understanding_version: '1.0',
                provider: 'gemini',
                active_model: 'gemini-3.7-flash',
                fallback_used: false,
                resumed_from_partial: false,
                needs_reprocessing: false,
                error_code: 'ai_provider_overloaded',
                error_detail: 'Gemini batch 2 transiently overloaded.',
                updated_at: '2026-12-09T18:05:00Z',
              }
            : {
                job_id: '',
                document_id: DOC_ID,
                status: 'not_started',
                stage: 'not_started',
                message: 'Not analyzed yet.',
                completed_batches: 0,
                total_batches: 0,
                current_batch_label: '',
                understanding_version: '1.0',
                provider: '',
                active_model: '',
                fallback_used: false,
                resumed_from_partial: false,
                needs_reprocessing: false,
                error_code: '',
                error_detail: '',
                updated_at: '',
              }
        return Promise.resolve(jsonResponse(statusPayload))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/knowledge`)) {
        if (!analyzed) {
          return Promise.resolve(
            jsonResponse({ detail: 'Not generated', code: 'knowledge_not_found' }, 404),
          )
        }
        return Promise.resolve(jsonResponse(SAMPLE_KNOWLEDGE))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/understand`) && init?.method === 'POST') {
        understandAttempt += 1
        return Promise.resolve(
          jsonResponse(
            {
              detail: 'Gemini batch 2 transiently overloaded.',
              code: 'ai_provider_overloaded',
            },
            503,
          ),
        )
      }
      if (url.includes(`/api/documents/${DOC_ID}/understanding/retry`) && init?.method === 'POST') {
        analyzed = true
        return Promise.resolve(jsonResponse(SAMPLE_KNOWLEDGE))
      }
      return Promise.reject(new Error(`Unexpected fetch: ${url}`))
    })

    render(<App />)

    // Navigate from Study Materials directly into the Knowledge tab via Knowledge button
    const libraryBtn = await screen.findByRole('button', { name: /Study Materials/i })
    await user.click(libraryBtn)

    const openKnowledgeBtn = await screen.findByRole('button', { name: /^Knowledge$/i })
    await user.click(openKnowledgeBtn)

    // Empty state + Analyze button
    expect(
      await screen.findByText(/No knowledge structure saved for this PDF yet/i),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Analyze Knowledge/i }))

    // First run fails at batch 2 cleanly showing paused batch checkpoint and retry action
    const alert = await screen.findByRole('alert')
    expect(within(alert).getByText(/Gemini batch 2 transiently overloaded/i)).toBeInTheDocument()
    expect(screen.getByText(/Paused · 1\/2 batches saved/i)).toBeInTheDocument()

    // Resume via Retry / Resume recovers completed structure
    await user.click(within(alert).getByRole('button', { name: /Retry \/ Resume/i }))

    expect(await screen.findByText(/Analog Electronics/i)).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: /Terminal Current Gains/i }),
    ).toBeInTheDocument()

    // Expand Chapter 2 and select Thevenin Equivalent Bias topic inside hierarchy
    const hierarchy = screen.getByLabelText('Chapter and Topic Hierarchy')
    const ch2Toggle = within(hierarchy).getByRole('button', {
      name: /2\. Voltage-Divider Bias/i,
    })
    await user.click(ch2Toggle)
    await user.click(
      within(hierarchy).getByRole('button', { name: /Thevenin Equivalent Bias/i }),
    )

    // Verify equation, variable table (symbol + unit), prerequisite link, and page jump
    expect(screen.getByText(/Thevenin Open-Circuit Voltage/i)).toBeInTheDocument()
    const symbolEl = screen.getByText('V_TH')
    expect(symbolEl).toBeInTheDocument()
    const varRow = symbolEl.closest('tr')
    expect(varRow).not.toBeNull()
    expect(within(varRow as HTMLElement).getByText('V', { selector: 'td' })).toBeInTheDocument()
    expect(screen.getByText(/92% match/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Open Source Page 5/i }))

    expect(await screen.findByText(/Inspecting source citation on Page 5\./i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Back to Knowledge/i })).toBeInTheDocument()
  })
})
