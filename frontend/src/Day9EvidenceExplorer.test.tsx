import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type {
  ConversationDetail,
  ConversationMessage,
  ConversationSummary,
} from './types/conversation'
import type { DocumentDetail, DocumentSummary } from './types/document'
import type { LessonPlan, LessonSummary } from './types/lesson'

const DOC_ID = 'doc-day9-ui'

const PAGE_1_TEXT = 'Part 1 — Fixed Bias Fundamentals.\nBase current obeys IB = (VCC - VBE) / RB.'
const PAGE_2_TEXT =
  'Part 2 — Voltage-Divider Bias\n' +
  'Voltage-divider bias uses R1 and R2 to compute VTH = VCC * R2 / (R1 + R2).\n\n' +
  'Negative feedback from RE makes ICQ less sensitive to transistor beta variations.'
const PAGE_3_TEXT =
  'Approximate Analysis Limits\n' +
  'The error grows quickly when R1 and R2 are large compared to beta * RE.'

const DOC_SUMMARY: DocumentSummary = {
  document_id: DOC_ID,
  filename: 'BJT_Biasing.pdf',
  file_size_bytes: 210000,
  page_count: 3,
  extracted_characters: PAGE_1_TEXT.length + PAGE_2_TEXT.length + PAGE_3_TEXT.length,
  section_count: 2,
  has_selectable_text: true,
  heading_source: 'toc',
  text_page_count: 3,
  empty_page_count: 0,
  ocr_needed_page_count: 0,
  extraction_status: 'completed',
  extractor_version: '2.0',
  metadata: {
    title: 'BJT Biasing Guide',
    author: 'Instructor',
    subject: 'Electronics',
    creator: 'LaTeX',
  },
  created_at: '2026-12-10T00:00:00Z',
}

const DOC_DETAIL: DocumentDetail = {
  ...DOC_SUMMARY,
  pages: [
    {
      page_number: 1,
      text: PAGE_1_TEXT,
      char_count: PAGE_1_TEXT.length,
      word_count: 14,
      has_meaningful_text: true,
      needs_ocr: false,
    },
    {
      page_number: 2,
      text: PAGE_2_TEXT,
      char_count: PAGE_2_TEXT.length,
      word_count: 24,
      has_meaningful_text: true,
      needs_ocr: false,
    },
    {
      page_number: 3,
      text: PAGE_3_TEXT,
      char_count: PAGE_3_TEXT.length,
      word_count: 14,
      has_meaningful_text: true,
      needs_ocr: false,
    },
  ],
  sections: [
    {
      id: `${DOC_ID}:sec:0`,
      order_index: 0,
      title: 'Part 2 — Voltage-Divider Bias',
      level: 1,
      page_start: 2,
      page_end: 2,
      source: 'toc',
      excerpt: 'Voltage-divider bias uses R1 and R2.',
    },
    {
      id: `${DOC_ID}:sec:1`,
      order_index: 1,
      title: 'Approximate Analysis Limits',
      level: 1,
      page_start: 3,
      page_end: 3,
      source: 'toc',
      excerpt: 'Error grows when R1 and R2 are large.',
    },
  ],
  note: null,
}

const LESSON_SUMMARY: LessonSummary = {
  lesson_id: 'les-day9-1',
  document_id: DOC_ID,
  document_title: 'BJT Biasing Guide',
  document_type: 'textbook',
  subject: 'Voltage-Divider Bias',
  overview: 'Q-point stabilization.',
  topic_count: 1,
  selected_section_id: null,
  provider: 'gemini',
  model: 'gemini-3.7-flash',
  created_at: '2026-12-10T00:05:00Z',
}

const LESSON_PLAN: LessonPlan = {
  lesson_id: LESSON_SUMMARY.lesson_id,
  document_id: DOC_ID,
  document_title: 'BJT Biasing Guide',
  document_type: 'textbook',
  subject: LESSON_SUMMARY.subject,
  overview: LESSON_SUMMARY.overview,
  teaching_sequence_rationale: 'Starts with divider bias stability.',
  source_refs: [{ document_id: DOC_ID, page_number: 2, section_id: `${DOC_ID}:sec:0`, quote_snippet: '' }],
  generation_metadata: {
    provider: 'gemini',
    model: 'gemini-3.7-flash',
    latency_ms: 400,
    context_strategy: 'full_document',
    pages_used: [2, 3],
    context_truncated: false,
    selected_section_id: null,
    input_tokens: 150,
    output_tokens: 100,
    reused_cached: true,
    fallback_used: false,
    staged_generation: true,
  },
  created_at: LESSON_SUMMARY.created_at,
  topics: [
    {
      id: 'topic-day9-vdb',
      order_index: 0,
      title: 'Voltage-Divider Bias Stability',
      summary: 'Why RE stabilizes ICQ.',
      supplementary_guidance: '',
      subtopics: ['Stiff divider check'],
      prerequisites: [],
      estimated_minutes: 15,
      teaching_strategy: {
        approach: 'Step by step',
        rationale: 'Check stiffness before approximating.',
        pacing_minutes: 15,
        adaptation_notes: '',
      },
      learning_objectives: [],
      key_concepts: [],
      equations: [],
      visual_suggestions: [],
      examples: [],
      quiz_questions: [],
      source_refs: [{ document_id: DOC_ID, page_number: 2, section_id: `${DOC_ID}:sec:0`, quote_snippet: '' }],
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

describe('Day 9 Claim Evidence & Source Explorer UI', () => {
  it('renders claim-level evidence badges, expands multiple citations, highlights exact passages in Source Explorer, and falls back gracefully on shifted offsets', async () => {
    const user = userEvent.setup()

    const p2Target = 'Negative feedback from RE makes ICQ less sensitive to transistor beta variations.'
    const p2Start = PAGE_2_TEXT.indexOf(p2Target)
    const p2End = p2Start + p2Target.length

    const p3Target = 'The error grows quickly when R1 and R2 are large compared to beta * RE.'
    const p3Start = PAGE_3_TEXT.indexOf(p3Target)
    const p3End = p3Start + p3Target.length

    let conversations: ConversationDetail[] = []

    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/health')) {
        return Promise.resolve(
          jsonResponse({ status: 'ok', app: 'AI Learning Studio', version: '0.2.0', database: 'ok' }),
        )
      }
      if (url.endsWith('/api/documents')) {
        return Promise.resolve(jsonResponse([DOC_SUMMARY]))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}`)) {
        return Promise.resolve(jsonResponse(DOC_DETAIL))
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
            message: '',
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
      if (url.endsWith(`/api/documents/${DOC_ID}/understanding`)) {
        return Promise.resolve(jsonResponse({ document_id: DOC_ID, status: 'not_started' }))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/curriculum-status`)) {
        return Promise.resolve(jsonResponse({ document_id: DOC_ID, status: 'not_started' }))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/conversations`) && method === 'GET') {
        const summaries: ConversationSummary[] = conversations.map(({ messages, ...rest }) => ({
          ...rest,
          message_count: messages.length,
        }))
        return Promise.resolve(jsonResponse(summaries))
      }
      if (url.endsWith('/api/conversations') && method === 'POST') {
        const conv: ConversationDetail = {
          id: 'conv_day9_1',
          document_id: DOC_ID,
          curriculum_id: null,
          lesson_id: LESSON_PLAN.lesson_id,
          topic_id: LESSON_PLAN.topics[0].id,
          title: 'Day 9 Evidence Thread',
          teaching_mode: 'step_by_step',
          status: 'active',
          message_count: 0,
          last_message_preview: '',
          created_at: '2026-12-10T00:10:00Z',
          updated_at: '2026-12-10T00:10:00Z',
          messages: [],
        }
        conversations = [conv]
        return Promise.resolve(jsonResponse(conv, 201))
      }
      if (url.endsWith('/api/conversations/conv_day9_1') && method === 'GET') {
        return Promise.resolve(jsonResponse(conversations[0]))
      }
      if (url.endsWith('/api/conversations/conv_day9_1/messages') && method === 'POST') {
        const conv = conversations[0]
        const uMsg: ConversationMessage = {
          id: 'm_u1',
          conversation_id: conv.id,
          role: 'user',
          content: 'Why is voltage-divider bias more stable, and what limits exist?',
          teaching_mode: 'step_by_step',
          structured_response: null,
          citations: [],
          sequence_number: 1,
          created_at: '2026-12-10T00:11:00Z',
        }
        const aMsg: ConversationMessage = {
          id: 'm_a1',
          conversation_id: conv.id,
          role: 'assistant',
          content:
            'Negative feedback from RE stabilizes ICQ against beta shifts, while thermal drift limitations are not fully detailed.',
          teaching_mode: 'step_by_step',
          structured_response: {
            grounding_status: 'partially_grounded',
            evidence_status: 'partial_support',
            evidence_status_explanation:
              'Partial source support: foundational stabilization claims cite the PDF, while extra design limits go beyond verbatim text.',
            teaching_mode: 'step_by_step',
            main_explanation:
              'Negative feedback from RE stabilizes ICQ against beta shifts, while high-frequency and thermal limits go beyond this PDF.',
            claims: [
              {
                claim_id: 'clm_1',
                claim_text: 'Voltage-divider bias reduces sensitivity of ICQ to beta variations.',
                support_type: 'direct_pdf',
                evidence_status: 'strong_support',
                evidence_ids: ['ev_p2_u1_111111', 'ev_p3_u0_222222'],
                citations: [
                  {
                    evidence_id: 'ev_p2_u1_111111',
                    document_id: DOC_ID,
                    page_number: 2,
                    paragraph_index: 1,
                    section_id: `${DOC_ID}:sec:0`,
                    start_offset: p2Start,
                    end_offset: p2End,
                    excerpt: p2Target,
                  },
                  {
                    evidence_id: 'ev_p3_u0_222222',
                    document_id: DOC_ID,
                    page_number: 3,
                    paragraph_index: 1,
                    section_id: `${DOC_ID}:sec:1`,
                    start_offset: p3Start,
                    end_offset: p3End,
                    excerpt: p3Target,
                  },
                ],
                supplementary_note: '',
                warning: '',
              },
              {
                claim_id: 'clm_2',
                claim_text: 'Noise figure and microwave cutoff frequency trade-offs are not covered in this PDF.',
                support_type: 'supplementary',
                evidence_status: 'supplementary',
                evidence_ids: [],
                citations: [],
                supplementary_note: 'Added general analog design context not stated in the PDF.',
                warning: 'Retrieved passages do not analyze every RF or noise limitation.',
              },
            ],
            steps: [],
            supplementary_explanation: 'Lower divider stiffness wastes less quiescent bias power.',
            document_evidence_summary: 'Pages 2 and 3 document divider stability and stiffness error.',
            key_concepts: [],
            equations: [],
            examples: [],
            key_takeaways: [],
            check_question: '',
            follow_up_resolution: '',
            follow_up_suggestions: [],
            retrieval: {
              total_pages: 3,
              text_pages_searched: 3,
              ocr_needed_page_skipped: [],
              empty_pages_skipped: [],
              pages_retrieved: [2, 3],
              matched_keywords: ['voltage', 'divider', 'beta'],
              context_chars: 210,
              truncated: false,
              has_relevant_matches: true,
              knowledge_matches: ['Topic: Voltage-Divider Bias Stability'],
              retrieved_evidence: [
                {
                  evidence_id: 'ev_p2_u1_111111',
                  page_number: 2,
                  paragraph_index: 1,
                  section_id: `${DOC_ID}:sec:0`,
                  start_offset: p2Start,
                  end_offset: p2End,
                  excerpt: p2Target,
                  score: 18.5,
                  score_reasons: ['Keyword match (3)', 'Exact phrase match'],
                },
              ],
            } as any,
            provider: 'gemini',
            model: 'gemini-3.7-flash',
            latency_ms: 410,
            fallback_used: false,
          },
          citations: [
            {
              document_id: DOC_ID,
              page_number: 2,
              section_id: `${DOC_ID}:sec:0`,
              quote_snippet: p2Target,
              evidence_id: 'ev_p2_u1_111111',
              paragraph_index: 1,
              start_offset: p2Start,
              end_offset: p2End,
            },
          ],
          sequence_number: 2,
          created_at: '2026-12-10T00:11:02Z',
        }
        conv.messages.push(uMsg, aMsg)
        conv.message_count = 2
        const { messages: _m, ...summary } = conv
        return Promise.resolve(
          jsonResponse({
            conversation: summary,
            user_message: uMsg,
            assistant_message: aMsg,
            reused_duplicate: false,
          }),
        )
      }

      return Promise.resolve(jsonResponse({ detail: `Unhandled ${url}` }, 404))
    })

    render(<App />)

    await user.click(await screen.findByRole('button', { name: /Enter board/i }))
    const input = await screen.findByRole('textbox', { name: /Ask a follow-up question/i })
    await user.type(input, 'Why is voltage-divider bias more stable, and what limits exist?')
    await user.click(screen.getByRole('button', { name: /Ask AI Tutor/i }))

    const card = await screen.findByRole('status', { name: /Grounded AI Tutor Answer/i })

    // 1. Transparent status & claim-by-claim badges render (with zero percentage decoration)
    expect(within(card).getByText('Partial Source Support')).toBeInTheDocument()
    expect(within(card).getByText(/Partial source support: foundational stabilization claims/i)).toBeInTheDocument()
    expect(within(card).getByText('Direct PDF Evidence')).toBeInTheDocument()
    expect(within(card).getByText('Supplementary Explanation')).toBeInTheDocument()
    expect(
      within(card).getByText(/Retrieved passages do not analyze every RF or noise limitation\./i),
    ).toBeInTheDocument()

    // 2. Expand evidence drawer for multi-citation claim -> both Page 2 and Page 3 excerpts render
    await user.click(within(card).getByRole('button', { name: /View evidence \(2\)/i }))
    expect(within(card).getByText(/Page 2 · Paragraph 2/i)).toBeInTheDocument()
    expect(within(card).getByText(/Page 3 · Paragraph 2/i)).toBeInTheDocument()

    // 3. Click Page 2 multi-citation button -> opens Source Explorer with exact <mark> highlight & multi-passage switcher
    await user.click(within(card).getByRole('button', { name: /Inspect Page 2 · ¶2/i }))

    const reader = await screen.findByRole('region', { name: /Extracted Page Reader/i })
    expect(within(reader).getByText('PAGE 2 OF 3')).toBeInTheDocument()
    const mark2 = within(reader).getByTestId('evidence-highlight')
    expect(mark2).toHaveTextContent(/Negative feedback from RE makes ICQ less sensitive/i)

    // Source Explorer header shows claim + sibling passage pills
    expect(screen.getByText(/Inspecting source citation on Page 2\./i)).toBeInTheDocument()
    expect(
      screen.getByText(/Voltage-divider bias reduces sensitivity of ICQ to beta variations\./i),
    ).toBeInTheDocument()
    expect(screen.getByText(/All claim passages \(2\):/i)).toBeInTheDocument()

    // 4. Switch to sibling Page 3 evidence passage inside Source Explorer -> jumps page & highlights Page 3
    await user.click(screen.getByRole('button', { name: /Page 3 · ¶2/i }))
    expect(within(reader).getByText('PAGE 3 OF 3')).toBeInTheDocument()
    const mark3 = within(reader).getByTestId('evidence-highlight')
    expect(mark3).toHaveTextContent(/The error grows quickly when R1 and R2 are large/i)
  })

  it('falls back cleanly to verified excerpt callout when exact character offsets cannot align', async () => {
    const user = userEvent.setup()
    const { PageTextExplorer } = await import('./components/PageTextExplorer')
    render(
      <PageTextExplorer
        pages={DOC_DETAIL.pages}
        currentPage={2}
        highlightTarget={{
          pageNumber: 2,
          startOffset: null,
          endOffset: null,
          excerpt: 'Normalized mathematical formulation completely altered after OCR re-layout',
        }}
        onSelectPage={vi.fn()}
      />,
    )
    expect(screen.getByText(/Verified Excerpt \(exact offset unavailable after formatting\)/i)).toBeInTheDocument()
    expect(
      screen.getByText(/Normalized mathematical formulation completely altered after OCR re-layout/i),
    ).toBeInTheDocument()
    expect(screen.queryByTestId('evidence-highlight')).not.toBeInTheDocument()
    // Ensure interactive page selector still works cleanly
    await user.click(screen.getByRole('button', { name: /Next/i }))
  })
})
