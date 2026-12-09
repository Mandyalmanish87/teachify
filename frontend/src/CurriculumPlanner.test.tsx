import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { Curriculum, CurriculumGenerationStatus } from './types/curriculum'
import type { DocumentDetail } from './types/document'
import type { DocumentKnowledgeResponse, UnderstandingJobStatus } from './types/knowledge'

const DOC_ID = 'doc-day7-curriculum'

const SAMPLE_DOC: DocumentDetail = {
  document_id: DOC_ID,
  filename: 'BJT_Guide.pdf',
  file_size_bytes: 196608,
  page_count: 6,
  extracted_characters: 3200,
  section_count: 2,
  has_selectable_text: true,
  heading_source: 'toc',
  text_page_count: 6,
  empty_page_count: 0,
  ocr_needed_page_count: 0,
  extraction_status: 'completed',
  extractor_version: '2.0',
  extracted_at: '2026-12-09T18:00:00Z',
  extraction_error: '',
  metadata: {
    title: 'BJT Circuit Mastery',
    author: 'Prof. Sedra',
    subject: 'Microelectronics',
    creator: 'LaTeX',
  },
  created_at: '2026-12-09T17:55:00Z',
  pages: Array.from({ length: 6 }, (_, i) => ({
    page_number: i + 1,
    text: `Page ${i + 1}: Voltage-divider Thevenin analysis VTH = VCC * R2 / (R1 + R2).`,
    char_count: 72,
    word_count: 10,
    has_meaningful_text: true,
    needs_ocr: false,
  })),
  sections: [
    {
      id: `${DOC_ID}:sec:0`,
      order_index: 0,
      title: '1. Terminal Currents',
      level: 1,
      page_start: 1,
      page_end: 3,
      source: 'toc',
      excerpt: 'Beta gain and KCL.',
    },
    {
      id: `${DOC_ID}:sec:1`,
      order_index: 1,
      title: '2. Voltage-Divider Bias',
      level: 1,
      page_start: 4,
      page_end: 6,
      source: 'toc',
      excerpt: 'Thevenin reduction.',
    },
  ],
  note: null,
}

const SAMPLE_KNOWLEDGE: DocumentKnowledgeResponse = {
  overview: {
    document_id: DOC_ID,
    title: 'BJT Circuit Mastery',
    subject: 'Analog Electronics',
    document_type: 'textbook',
    short_description: 'From terminal current gains to Thevenin Q-point stability.',
    learning_level: 'Undergraduate',
    language: 'English',
    total_pages: 6,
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
      title: '1. Terminal Currents',
      description: 'Foundational terminal relations.',
      order_index: 0,
      start_page: 1,
      end_page: 3,
      source_type: 'toc',
      source_section_id: `${DOC_ID}:sec:0`,
      topics: [
        {
          id: 'top_1',
          title: 'Active Current Gain',
          description: 'Relates IC and IB using beta.',
          chapter_id: 'ch_1',
          start_page: 1,
          end_page: 3,
          order_index: 0,
          source_type: 'toc',
          source_pages: [1, 2],
          learning_objectives: ['Compute IC from IB and beta'],
          worked_examples: [],
          key_concepts: [
            {
              id: 'con_1',
              name: 'Beta Gain',
              definition: 'IC / IB in the active region.',
              explanation: '',
              topic_id: 'top_1',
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
      description: 'Thevenin base reduction.',
      order_index: 1,
      start_page: 4,
      end_page: 6,
      source_type: 'toc',
      source_section_id: `${DOC_ID}:sec:1`,
      topics: [
        {
          id: 'top_2',
          title: 'Thevenin Equivalent Biasing',
          description: 'Converts R1-R2 divider into VTH and RTH.',
          chapter_id: 'ch_2',
          start_page: 4,
          end_page: 6,
          order_index: 1,
          source_type: 'toc',
          source_pages: [5],
          learning_objectives: ['Derive VTH for a divider network'],
          worked_examples: ['Worked divider problem on p. 5'],
          key_concepts: [
            {
              id: 'con_2',
              name: 'Thevenin Voltage (VTH)',
              definition: 'Open-circuit voltage at the base node.',
              explanation: 'Independent of transistor beta when divider is stiff.',
              topic_id: 'top_2',
              source_pages: [5],
              importance: 'core',
            },
          ],
          equations: [
            {
              id: 'eq_1',
              name: 'Thevenin Voltage Divider',
              latex: 'V_{TH} = V_{CC} \\frac{R_2}{R_1 + R_2}',
              description: 'Open-circuit base potential.',
              variables: [
                { symbol: 'V_TH', name: 'Thevenin Voltage', meaning: 'Open-circuit base voltage', unit: 'V' },
              ],
              topic_id: 'top_2',
              source_pages: [5],
            },
          ],
          prerequisites: [
            {
              source_topic_id: 'top_2',
              prerequisite_topic_id: 'top_1',
              relationship_reason: 'Solving IB requires beta gain.',
              confidence: 0.92,
            },
          ],
        },
      ],
    },
  ],
  prerequisites: [
    {
      source_topic_id: 'top_2',
      prerequisite_topic_id: 'top_1',
      relationship_reason: 'Solving IB requires beta gain.',
      confidence: 0.92,
    },
  ],
  reused_cached: false,
}

const SAMPLE_CURRICULUM: Curriculum = {
  id: 'cur_test_1',
  document_id: DOC_ID,
  title: 'Dependency-Ordered BJT Curriculum',
  description: 'Builds from active current relations to Thevenin Q-point stability.',
  subject: 'Analog Electronics',
  learning_level: 'Undergraduate',
  total_lessons: 2,
  estimated_total_minutes: 35,
  learning_objectives: ['Compute active currents', 'Apply Thevenin theorem to divider bias'],
  sequence_rationale: 'Current gain foundations precede divider analysis.',
  status: 'ready',
  preferences: {
    depth: 'beginner_friendly',
    focus: 'exam_oriented',
    lesson_length: 'short',
    study_time_minutes: null,
  },
  lessons: [
    {
      id: 'les_1',
      curriculum_id: 'cur_test_1',
      title: 'Lesson 1: Transistor Current Laws',
      short_description: 'Active-region IC and IB fundamentals.',
      detailed_description: 'Establishes current gain foundations.',
      order_index: 0,
      difficulty: 'beginner',
      estimated_minutes: 15,
      chapter_ids: ['ch_1'],
      topic_ids: ['top_1'],
      concept_ids: ['con_1'],
      equation_ids: [],
      learning_objectives: ['Compute IC from IB and beta'],
      prerequisites: [],
      source_pages: [1, 2],
      checkpoints: [
        {
          id: 'cp_1',
          question: 'Why does high beta lower required base current?',
          expected_learning_outcome: 'Explains IB = IC / beta cleanly.',
          topic_ids: ['top_1'],
          difficulty: 'beginner',
        },
      ],
      teaching_strategy: {
        approach: 'Concept First',
        rationale: 'Starts with terminal current Intuition.',
      },
    },
    {
      id: 'les_2',
      curriculum_id: 'cur_test_1',
      title: 'Lesson 2: Voltage-Divider Thevenin Bias',
      short_description: 'Simplifies base divider with VTH and RTH.',
      detailed_description: 'Derives and solves exact divider Q-point problems.',
      order_index: 1,
      difficulty: 'intermediate',
      estimated_minutes: 20,
      chapter_ids: ['ch_2'],
      topic_ids: ['top_2'],
      concept_ids: ['con_2'],
      equation_ids: ['eq_1'],
      learning_objectives: ['Derive VTH for a divider network'],
      prerequisites: [
        {
          source_topic_id: 'top_2',
          prerequisite_topic_id: 'top_1',
          relationship_reason: 'Solving IB requires beta gain.',
          confidence: 0.92,
        },
      ],
      source_pages: [5],
      checkpoints: [
        {
          id: 'cp_2',
          question: 'Write the expression for VTH at an open base node.',
          expected_learning_outcome: 'States VTH = VCC * R2 / (R1 + R2).',
          topic_ids: ['top_2'],
          difficulty: 'intermediate',
        },
      ],
      teaching_strategy: {
        approach: 'Worked Examples',
        rationale: 'Applies Thevenin formula directly.',
      },
    },
  ],
  planner_version: '1.0',
  knowledge_version: '1.0',
  provider: 'gemini',
  model: 'gemini-3.7-flash',
  created_at: '2026-12-09T18:20:00Z',
  updated_at: '2026-12-09T18:20:00Z',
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

describe('Day 7 Intelligent Curriculum Planner UI & Classroom Integration', () => {
  it('customizes preferences, handles failure + retry, inspects lesson details, jumps to source page, and opens lesson in Classroom', async () => {
    const user = userEvent.setup()
    let curriculumBuilt = false
    let buildAttempt = 0
    let capturedPreferences: Record<string, unknown> | null = null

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
        const uStatus: UnderstandingJobStatus = {
          job_id: 'ujob_1',
          document_id: DOC_ID,
          status: 'completed',
          stage: 'completed',
          message: 'Ready.',
          completed_batches: 2,
          total_batches: 2,
          current_batch_label: '',
          understanding_version: '1.0',
          provider: 'gemini',
          active_model: 'gemini-3.7-flash',
          fallback_used: false,
          resumed_from_partial: false,
          needs_reprocessing: false,
          error_code: '',
          error_detail: '',
          updated_at: '',
        }
        return Promise.resolve(jsonResponse(uStatus))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/knowledge`)) {
        return Promise.resolve(jsonResponse(SAMPLE_KNOWLEDGE))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/curriculum-status`)) {
        const cStatus: CurriculumGenerationStatus = curriculumBuilt
          ? {
              job_id: 'cjob_1',
              document_id: DOC_ID,
              status: 'ready',
              stage: 'completed',
              message: 'Ready.',
              completed_steps: 2,
              total_steps: 2,
              curriculum_id: SAMPLE_CURRICULUM.id,
              planner_version: '1.0',
              provider: 'gemini',
              active_model: 'gemini-3.7-flash',
              fallback_used: false,
              resumed_from_partial: true,
              error_code: '',
              error_detail: '',
              updated_at: '',
            }
          : buildAttempt > 0
            ? {
                job_id: 'cjob_1',
                document_id: DOC_ID,
                status: 'failed',
                stage: 'failed',
                message: 'Transient timeout.',
                completed_steps: 0,
                total_steps: 2,
                curriculum_id: null,
                planner_version: '1.0',
                provider: 'gemini',
                active_model: 'gemini-3.7-flash',
                fallback_used: false,
                resumed_from_partial: false,
                error_code: 'ai_timeout',
                error_detail: 'AI timed out during sequence design.',
                updated_at: '',
              }
            : {
                job_id: '',
                document_id: DOC_ID,
                status: 'not_started',
                stage: 'not_started',
                message: 'Not built.',
                completed_steps: 0,
                total_steps: 0,
                curriculum_id: null,
                planner_version: '1.0',
                provider: '',
                active_model: '',
                fallback_used: false,
                resumed_from_partial: false,
                error_code: '',
                error_detail: '',
                updated_at: '',
              }
        return Promise.resolve(jsonResponse(cStatus))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/curriculum`) && (!init?.method || init.method === 'GET')) {
        if (!curriculumBuilt) {
          return Promise.resolve(jsonResponse({ detail: 'Not built', code: 'curriculum_not_found' }, 404))
        }
        return Promise.resolve(jsonResponse(SAMPLE_CURRICULUM))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/curriculum`) && init?.method === 'POST') {
        buildAttempt += 1
        capturedPreferences = JSON.parse(String(init.body)).preferences
        if (buildAttempt === 1) {
          return Promise.resolve(
            jsonResponse({ detail: 'AI timed out during sequence design.', code: 'ai_timeout' }, 504),
          )
        }
        curriculumBuilt = true
        return Promise.resolve(jsonResponse(SAMPLE_CURRICULUM, 201))
      }
      return Promise.reject(new Error(`Unexpected fetch: ${url}`))
    })

    render(<App />)

    // Enter Classroom from Study Materials and navigate to Lesson Path tab
    const libraryBtn = await screen.findByRole('button', { name: /Study Materials/i })
    await user.click(libraryBtn)

    await user.click(await screen.findByRole('button', { name: /Generate Lesson/i }))
    const lessonPathTab = await screen.findByRole('tab', { name: /Lesson Path/i })
    await user.click(lessonPathTab)

    const planner = await screen.findByLabelText('Curriculum Planner')

    // Select custom preferences
    await user.selectOptions(within(planner).getByLabelText(/Learning Depth/i), 'beginner_friendly')
    await user.selectOptions(within(planner).getByLabelText(/Teaching Focus/i), 'exam_oriented')
    await user.selectOptions(within(planner).getByLabelText(/Lesson Duration Preference/i), 'short')

    await user.click(within(planner).getByRole('button', { name: /Build Curriculum/i }))

    // Verify failure alert & Retry recovery
    const alert = await within(planner).findByRole('alert')
    expect(within(alert).getByText(/AI timed out during sequence design/i)).toBeInTheDocument()

    await user.click(within(alert).getByRole('button', { name: /Retry/i }))

    expect(
      await within(planner).findByText(/Dependency-Ordered BJT Curriculum/i),
    ).toBeInTheDocument()
    expect(capturedPreferences).toEqual({
      depth: 'beginner_friendly',
      focus: 'exam_oriented',
      lesson_length: 'short',
      study_time_minutes: null,
    })
    expect(within(planner).getByText(/~35 min/i)).toBeInTheDocument()
    expect(within(planner).getByText(/DAG Verified/i)).toBeInTheDocument()

    // Expand Lesson 2 details, inspect checkpoint & source page jump
    const lesson2Heading = within(planner).getByText(/Lesson 2: Voltage-Divider Thevenin Bias/i)
    const lesson2Card = lesson2Heading.closest('article')!
    await user.click(within(lesson2Card).getByRole('button', { name: /^Details$/i }))

    expect(within(lesson2Card).getByText(/Thevenin Voltage Divider/i)).toBeInTheDocument()
    expect(
      within(lesson2Card).getByText(/Write the expression for VTH at an open base node/i),
    ).toBeInTheDocument()

    // Open Lesson 2 straight onto Classroom Teaching Whiteboard
    await user.click(within(lesson2Card).getByRole('button', { name: /Open in Classroom/i }))

    const board = await screen.findByLabelText('Teaching whiteboard')
    expect(board).toBeInTheDocument()
    expect(
      within(board).getByRole('heading', { name: /Thevenin Equivalent Biasing/i }),
    ).toBeInTheDocument()
    expect(within(board).getByText(/TOPIC 1 OF 1/i)).toBeInTheDocument()
  })
})
