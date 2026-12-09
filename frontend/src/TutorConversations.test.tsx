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

const DOC_ID = 'doc-day8-conv'

const DOC_SUMMARY: DocumentSummary = {
  document_id: DOC_ID,
  filename: 'BJT_Biasing.pdf',
  file_size_bytes: 204800,
  page_count: 3,
  extracted_characters: 512,
  section_count: 1,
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
  created_at: '2026-12-09T12:00:00Z',
}

const DOC_DETAIL: DocumentDetail = {
  ...DOC_SUMMARY,
  pages: [
    {
      page_number: 1,
      text: 'Fixed bias fundamentals.',
      char_count: 25,
      word_count: 3,
      has_meaningful_text: true,
      needs_ocr: false,
    },
    {
      page_number: 2,
      text: 'Voltage-divider bias sets VTH = VCC * R2 / (R1 + R2) and stabilizes Q-point.',
      char_count: 78,
      word_count: 14,
      has_meaningful_text: true,
      needs_ocr: false,
    },
    {
      page_number: 3,
      text: 'Worked divider example: VTH = 2.45 V.',
      char_count: 40,
      word_count: 8,
      has_meaningful_text: true,
      needs_ocr: false,
    },
  ],
  sections: [
    {
      id: `${DOC_ID}:sec:0`,
      order_index: 0,
      title: 'Voltage-Divider Bias',
      level: 1,
      page_start: 2,
      page_end: 3,
      source: 'toc',
      excerpt: 'Voltage-divider bias fundamentals.',
    },
  ],
  note: null,
}

const LESSON_SUMMARY: LessonSummary = {
  lesson_id: 'les-day8-1',
  document_id: DOC_ID,
  document_title: 'BJT Biasing Guide',
  document_type: 'textbook',
  subject: 'Voltage-Divider Bias Analysis',
  overview: 'Q-point stabilization.',
  topic_count: 1,
  selected_section_id: null,
  provider: 'gemini',
  model: 'gemini-3.7-flash',
  created_at: '2026-12-09T12:05:00Z',
}

const LESSON_PLAN: LessonPlan = {
  lesson_id: LESSON_SUMMARY.lesson_id,
  document_id: DOC_ID,
  document_title: 'BJT Biasing Guide',
  document_type: 'textbook',
  subject: LESSON_SUMMARY.subject,
  overview: LESSON_SUMMARY.overview,
  teaching_sequence_rationale: 'Starts with divider intuition.',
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
      id: 'topic-vdb-1',
      order_index: 0,
      title: 'Voltage-Divider Stability',
      summary: 'Why RE and divider base network stabilize ICQ.',
      supplementary_guidance: '',
      subtopics: ['Thevenin equivalent'],
      prerequisites: [],
      estimated_minutes: 15,
      teaching_strategy: {
        approach: 'Step by step',
        rationale: 'Clear circuit reduction.',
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

describe('Day 8 Persistent Tutor Conversations UI', () => {
  it(
    'supports conversation creation, teaching modes, error retry, multi-turn history, rename, delete, and page citation jump',
    async () => {
      const user = userEvent.setup()
    let conversations: ConversationDetail[] = []
    let msgAttempt = 0
    let seqCounter = 0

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
        const body = JSON.parse(String(init?.body))
        const conv: ConversationDetail = {
          id: `conv_${conversations.length + 1}`,
          document_id: DOC_ID,
          curriculum_id: body.curriculum_id ?? null,
          lesson_id: body.lesson_id ?? null,
          topic_id: body.topic_id ?? null,
          title: 'BJT Study Session',
          teaching_mode: body.teaching_mode ?? 'step_by_step',
          status: 'active',
          message_count: 0,
          last_message_preview: '',
          created_at: '2026-12-09T18:30:00Z',
          updated_at: '2026-12-09T18:30:00Z',
          messages: [],
        }
        conversations = [conv, ...conversations]
        return Promise.resolve(jsonResponse(conv, 201))
      }
      if (url.match(/\/api\/conversations\/[^/]+$/) && method === 'GET') {
        const id = url.split('/').pop()!
        const found = conversations.find((c) => c.id === id)
        if (!found) return Promise.resolve(jsonResponse({ detail: 'Not found' }, 404))
        return Promise.resolve(jsonResponse(found))
      }
      if (url.match(/\/api\/conversations\/[^/]+$/) && method === 'PATCH') {
        const id = url.split('/').pop()!
        const body = JSON.parse(String(init?.body))
        const idx = conversations.findIndex((c) => c.id === id)
        conversations[idx] = {
          ...conversations[idx],
          ...(body.title ? { title: body.title } : {}),
          ...(body.teaching_mode ? { teaching_mode: body.teaching_mode } : {}),
        }
        const { messages: _, ...summary } = conversations[idx]
        return Promise.resolve(jsonResponse(summary))
      }
      if (url.match(/\/api\/conversations\/[^/]+$/) && method === 'DELETE') {
        const id = url.split('/').pop()!
        conversations = conversations.filter((c) => c.id !== id)
        return Promise.resolve(jsonResponse({ conversation_id: id, deleted: true }))
      }
      if (url.match(/\/api\/conversations\/[^/]+\/messages$/) && method === 'POST') {
        msgAttempt += 1
        if (msgAttempt === 1) {
          return Promise.resolve(
            jsonResponse(
              { detail: 'Temporary model overload (503).', code: 'ai_provider_overloaded' },
              503,
            ),
          )
        }
        const id = url.split('/')[url.split('/').length - 2]
        const body = JSON.parse(String(init?.body))
        const conv = conversations.find((c) => c.id === id)!
        const seq1 = ++seqCounter
        const seq2 = ++seqCounter
        const userMsg: ConversationMessage = {
          id: `m_${seq1}`,
          conversation_id: id,
          role: 'user',
          content: body.content,
          teaching_mode: body.teaching_mode ?? conv.teaching_mode,
          structured_response: null,
          citations: [],
          sequence_number: seq1,
          created_at: '2026-12-09T18:31:00Z',
        }
        const isFollowup = conv.messages.length > 0
        const asstMsg: ConversationMessage = {
          id: `m_${seq2}`,
          conversation_id: id,
          role: 'assistant',
          content: isFollowup
            ? 'It is more stable because VTH fixes the base voltage and RE adds negative feedback.'
            : 'Voltage-divider bias uses R1 and R2 at the base to establish VTH.',
          teaching_mode: body.teaching_mode ?? conv.teaching_mode,
          structured_response: {
            grounding_status: 'grounded',
            teaching_mode: body.teaching_mode ?? conv.teaching_mode,
            main_explanation: isFollowup
              ? 'It is more stable because VTH fixes the base voltage and RE adds negative feedback.'
              : 'Voltage-divider bias uses R1 and R2 at the base to establish VTH.',
            steps: ['Find VTH = VCC * R2 / (R1 + R2).', 'Find RTH = R1 || R2.'],
            supplementary_explanation: 'Think of RE as an automatic brake on IC changes.',
            document_evidence_summary: 'Supported by page 2.',
            key_concepts: [],
            equations: [
              {
                label: 'Thevenin Voltage',
                latex: 'V_{TH} = V_{CC} R_2 / (R_1 + R_2)',
                meaning: 'Open-circuit base bias voltage.',
                source_refs: [{ document_id: DOC_ID, page_number: 2, section_id: null, quote_snippet: '' }],
              },
            ],
            examples: [],
            key_takeaways: ['RE stabilizes ICQ against beta shifts.'],
            check_question: 'Why does a stiff divider isolate base bias from beta?',
            follow_up_resolution: isFollowup ? 'Refers to voltage-divider bias from turn 1.' : '',
            follow_up_suggestions: ['Show a numerical example'],
            retrieval: {
              total_pages: 3,
              text_pages_searched: 3,
              ocr_needed_pages_skipped: [],
              empty_pages_skipped: [],
              pages_retrieved: [2, 3],
              matched_keywords: ['voltage', 'divider'],
              context_chars: 110,
              truncated: false,
              has_relevant_matches: true,
            },
            provider: 'gemini',
            model: 'gemini-3.7-flash',
            latency_ms: 420,
            fallback_used: false,
          },
          citations: [{ document_id: DOC_ID, page_number: 2, section_id: `${DOC_ID}:sec:0`, quote_snippet: '' }],
          sequence_number: seq2,
          created_at: '2026-12-09T18:31:02Z',
        }
        conv.messages.push(userMsg, asstMsg)
        conv.message_count = conv.messages.length
        const { messages: _m, ...summary } = conv
        return Promise.resolve(
          jsonResponse({
            conversation: summary,
            user_message: userMsg,
            assistant_message: asstMsg,
            reused_duplicate: false,
          }),
        )
      }
      return Promise.resolve(jsonResponse({ detail: `Unhandled ${url}` }, 404))
    })

    render(<App />)

    await user.click(await screen.findByRole('button', { name: /Enter board/i }))

    // Starter prompts visible in empty state + Teaching mode pill works
    expect(await screen.findByText(/Starter Prompts for This Topic/i)).toBeInTheDocument()
    await user.click(screen.getByRole('radio', { name: /Explain simply/i }))

    // Submit Turn 1 via multiline textbox + button -> simulate 503 failure & Retry
    const input = screen.getByRole('textbox', { name: /Ask a follow-up question/i })
    await user.type(input, 'Explain voltage-divider bias')
    await user.click(screen.getByRole('button', { name: /Ask AI Tutor/i }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/Temporary model overload/i)

    await user.click(within(alert).getByRole('button', { name: /Retry Answer/i }))

    const card = await screen.findByRole('status', { name: /Grounded AI Tutor Answer/i })
    expect(within(card).getByText(/Voltage-divider bias uses R1 and R2/i)).toBeInTheDocument()
    expect(within(card).getByText(/Find VTH = VCC \* R2/i)).toBeInTheDocument()
    expect(within(card).getByText(/Check Understanding/i)).toBeInTheDocument()

    // Switch mode to Deep dive & ask multi-turn follow-up using Enter key
    await user.click(screen.getByRole('radio', { name: /Deep dive/i }))
    await user.type(input, 'Why is it more stable?{Enter}')

    expect(
      await screen.findByText(/It is more stable because VTH fixes the base voltage/i),
    ).toBeInTheDocument()

    // Rename conversation
    await user.click(screen.getByRole('button', { name: /Rename conversation/i }))
    const renameInput = screen.getByRole('textbox', { name: /Rename conversation title/i })
    await user.clear(renameInput)
    await user.type(renameInput, 'Divider Stability Thread')
    await user.click(screen.getByRole('button', { name: /^Save$/i }))

    expect(
      await screen.findByRole('option', { name: /Divider Stability Thread/i }),
    ).toBeInTheDocument()

    // Jump to cited Source PDF page 2
    const latestCard = screen.getByRole('status', { name: /Grounded AI Tutor Answer/i })
    await user.click(within(latestCard).getByRole('button', { name: /p\. 2/i }))
    expect(await screen.findByText(/Inspecting source citation on Page 2\./i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Back to Whiteboard/i }))

    // Delete conversation with explicit confirmation
    await user.click(await screen.findByRole('button', { name: /Delete conversation/i }))
    expect(screen.getByText(/Delete this conversation permanently\?/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Confirm Delete/i }))

    expect(await screen.findByText(/Starter Prompts for This Topic/i)).toBeInTheDocument()
    },
    15000,
  )
})
