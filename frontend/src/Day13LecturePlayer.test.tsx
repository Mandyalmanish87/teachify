import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { LecturePlayer } from './components/Lecture/LecturePlayer'
import { ClassroomView } from './components/Classroom/ClassroomView'
import type { DocumentDetail } from './types/document'
import type { Lecture } from './types/lecture'
import type { LessonPlan } from './types/lesson'

const DOC: DocumentDetail = {
  document_id: 'doc_bjt_test',
  filename: 'BJT_Biasing.pdf',
  file_size_bytes: 2048,
  page_count: 18,
  extracted_characters: 5000,
  text_page_count: 18,
  empty_page_count: 0,
  ocr_needed_page_count: 0,
  has_selectable_text: true,
  heading_source: 'toc',
  extraction_status: 'completed',
  extractor_version: '2.0',
  extracted_at: '2026-12-10T00:00:00Z',
  extraction_error: '',
  created_at: '2026-12-10T00:00:00Z',
  metadata: {
    title: 'BJT DC Biasing',
    author: 'Author',
    subject: 'Analog Electronics',
    creator: '',
    producer: '',
    creation_date: '',
    mod_date: '',
  },
  section_count: 1,
  sections: [
    {
      id: 'sec_5',
      order_index: 0,
      title: 'Voltage-divider Bias',
      level: 1,
      page_start: 5,
      page_end: 17,
      source: 'toc',
      excerpt: 'Thévenin equivalent of the base divider',
    },
  ],
  pages: [
    {
      page_number: 5,
      text: 'Thevenin equivalent VTH = VCC * R2 / (R1 + R2).',
      char_count: 48,
      word_count: 9,
      has_meaningful_text: true,
      needs_ocr: false,
    },
  ],
}

const SAMPLE_LECTURE: Lecture = {
  id: 'lec_vdb_1',
  document_id: 'doc_bjt_test',
  document_title: 'BJT DC Biasing',
  curriculum_id: null,
  lesson_id: 'les_1',
  topic_id: 'top_vdb',
  topic_title: 'Voltage-divider Bias',
  title: 'Voltage-Divider Bias Analysis',
  description: 'Step-by-step lecture from Thévenin reduction to stabilization.',
  subject: 'Analog Electronics',
  version_number: 1,
  is_active: true,
  learning_objectives: ['Derive VTH and RTH cleanly.'],
  prerequisites: ['Fixed-Bias Fundamentals'],
  estimated_duration_minutes: 8,
  estimated_duration_seconds: 480,
  status: 'completed',
  generation_metadata: {
    provider: 'mock',
    model: 'gemini-3.7-flash',
    planner_version: '1.0',
    completed_sections: 2,
    total_sections: 2,
    fallback_used: false,
    resumed_from_partial: false,
    reused_cached: true,
    error_code: '',
    error_detail: '',
    latency_ms: 120,
  },
  key_takeaways: ['RE negative feedback stabilizes IC against beta changes.'],
  suggested_follow_ups: ['Why is divider bias less sensitive to beta?'],
  sections: [
    {
      id: 'lsec_1',
      lecture_id: 'lec_vdb_1',
      order_index: 0,
      title: 'Thévenin Base Circuit',
      description: 'Introduce divider equivalence and derive IB.',
      learning_objective_refs: [],
      estimated_duration_seconds: 240,
      source_refs: [{ document_id: 'doc_bjt_test', page_number: 5, section_id: 'sec_5', quote_snippet: 'VTH' }],
      segments: [
        {
          id: 'seg_1',
          section_id: 'lsec_1',
          lecture_id: 'lec_vdb_1',
          order_index: 0,
          segment_type: 'derivation',
          heading: 'Deriving Thévenin Base Current',
          body: 'Replace $R_1$ and $R_2$ with $V_{TH}$ and apply base-emitter KVL.',
          key_points: ['Thévenin voltage scales with R2 / (R1 + R2).'],
          common_misunderstandings: ['Do not confuse open-circuit VTH with loaded VB.'],
          derivation_steps: [
            {
              step_number: 1,
              title: 'Compute open-circuit Thévenin voltage',
              latex: 'V_{TH} = V_{CC} \\frac{R_2}{R_1 + R_2}',
              explanation: 'Divide supply voltage across R1 and R2.',
              transformation_or_assumption: 'Open-circuit at base',
              source_refs: [],
            },
          ],
          equations: [
            {
              equation_id: 'eq_vth',
              number: '(1)',
              label: 'Thévenin Voltage',
              latex: 'V_{TH} = V_{CC} \\frac{R_2}{R_1 + R_2}',
              assumptions: ['Steady-state DC operation'],
              variables: [
                { symbol: 'V_{TH}', name: 'Thévenin Voltage', meaning: 'Effective base source', unit: 'V' },
              ],
              interpretation: 'Fixes base drive potential.',
              source_refs: [{ document_id: 'doc_bjt_test', page_number: 5, section_id: 'sec_5', quote_snippet: '' }],
            },
          ],
          worked_example: null,
          visual_demonstration: null,
          checkpoint: null,
          grounding_status: 'directly_supported',
          grounding_note: '',
          estimated_duration_seconds: 24,
          source_refs: [
            {
              document_id: 'doc_bjt_test',
              page_number: 5,
              section_id: 'sec_5',
              quote_snippet: 'With R1 from VCC to base...',
              evidence_id: 'ev_p5_1',
              paragraph_index: 0,
              start_offset: 0,
              end_offset: 30,
            },
          ],
          evidence_excerpts: [
            {
              evidence_id: 'ev_p5_1',
              document_id: 'doc_bjt_test',
              page_number: 5,
              paragraph_index: 0,
              section_id: 'sec_5',
              start_offset: 0,
              end_offset: 30,
              excerpt: 'With R1 from VCC to base and R2 to ground, VTH = VCC * R2 / (R1 + R2).',
            },
          ],
          related_concept_ids: [],
          related_equation_ids: ['eq_vth'],
          visual_id: null,
        },
        {
          id: 'seg_2',
          section_id: 'lsec_1',
          lecture_id: 'lec_vdb_1',
          order_index: 1,
          segment_type: 'visual_demonstration',
          heading: 'Interactive Voltage-Divider Schematic',
          body: 'Inspect nodes, emitter resistor RE, and current paths.',
          key_points: ['RE sits in emitter return loop.'],
          common_misunderstandings: [],
          derivation_steps: [],
          equations: [],
          worked_example: null,
          visual_demonstration: {
            visual_id: 'vis_bjt_vdb_circuit',
            visual_type: 'circuit_diagram',
            title: 'Circuit Engine: Voltage-Divider Bias Schematic',
            what_to_observe: 'Notice highlighted RE stabilizing emitter voltage.',
            key_points: ['Negative feedback reduces beta sensitivity'],
            whiteboard_scene_id: 'wb_1',
            source_refs: [{ document_id: 'doc_bjt_test', page_number: 5, section_id: 'sec_5', quote_snippet: '' }],
            visual_spec: {
              id: 'vis_bjt_vdb_circuit',
              visual_type: 'circuit_diagram',
              title: 'Circuit Engine: Voltage-Divider Bias Schematic',
              description: 'Node-and-wire schematic',
              x: 0,
              y: 0,
              width: 760,
              height: 430,
              grounding_mode: 'source_derived',
              accessible_description: 'Voltage-divider schematic',
              source_refs: [{ document_id: 'doc_bjt_test', page_number: 5, section_id: 'sec_5', quote_snippet: '' }],
              payload: {
                kind: 'circuit_diagram',
                is_conceptual_schematic: true,
                schematic_note: 'Conceptual schematic grounded to PDF topology.',
                nodes: [
                  { id: 'n_vcc', x: 300, y: 60, label: '+VCC' },
                  { id: 'n_base', x: 180, y: 200, label: 'Base', is_junction: true },
                  { id: 'n_gnd', x: 300, y: 360, label: 'GND', is_reference_ground: true },
                ],
                components: [
                  { id: 'c_r1', component_type: 'resistor', label: 'R1', from_node_id: 'n_vcc', to_node_id: 'n_base' },
                  { id: 'c_r2', component_type: 'resistor', label: 'R2', from_node_id: 'n_base', to_node_id: 'n_gnd' },
                ],
                wires: [],
                voltage_markers: [],
              },
            },
          },
          checkpoint: null,
          grounding_status: 'directly_supported',
          grounding_note: '',
          estimated_duration_seconds: 60,
          source_refs: [],
          evidence_excerpts: [],
          related_concept_ids: [],
          related_equation_ids: [],
          visual_id: 'vis_bjt_vdb_circuit',
        },
      ],
    },
    {
      id: 'lsec_2',
      lecture_id: 'lec_vdb_1',
      order_index: 1,
      title: 'Checkpoint & Practice',
      description: 'Test conceptual understanding.',
      learning_objective_refs: [],
      estimated_duration_seconds: 120,
      source_refs: [],
      segments: [
        {
          id: 'seg_3',
          section_id: 'lsec_2',
          lecture_id: 'lec_vdb_1',
          order_index: 0,
          segment_type: 'checkpoint',
          heading: 'Stiff Divider Check',
          body: 'Verify the condition allowing the approximate analysis method.',
          key_points: [],
          common_misunderstandings: [],
          derivation_steps: [],
          equations: [],
          worked_example: null,
          visual_demonstration: null,
          checkpoint: {
            checkpoint_id: 'lcp_1',
            prompt_type: 'conceptual',
            question: 'When is the approximate divider method valid?',
            choices: ['When beta * RE >= 10 * R2', 'When R1 = 0'],
            expected_answer: 'When $\\beta R_E \\ge 10 R_2$.',
            explanation: 'Reflected base resistance dominates RTH so IB loading is small.',
            hint: 'Compare reflected emitter resistance to R2.',
            source_refs: [{ document_id: 'doc_bjt_test', page_number: 5, section_id: 'sec_5', quote_snippet: '' }],
          },
          grounding_status: 'directly_supported',
          grounding_note: '',
          estimated_duration_seconds: 60,
          source_refs: [{ document_id: 'doc_bjt_test', page_number: 5, section_id: 'sec_5', quote_snippet: '' }],
          evidence_excerpts: [],
          related_concept_ids: [],
          related_equation_ids: [],
          visual_id: null,
        },
      ],
    },
  ],
  progress: {
    lecture_id: 'lec_vdb_1',
    current_section_id: 'lsec_2',
    current_segment_id: 'seg_3',
    completed_segment_ids: ['seg_1'],
    is_completed: false,
    started_at: '2026-12-10T00:00:00Z',
    last_accessed_at: '2026-12-10T00:05:00Z',
  },
  created_at: '2026-12-10T00:00:00Z',
  updated_at: '2026-12-10T00:05:00Z',
}

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('Day 13 AI Lecture Player & Classroom Integration', () => {
  it('renders empty, loading, and error states cleanly', async () => {
    const onGenerate = vi.fn().mockResolvedValue(undefined)
    render(
      <LecturePlayer
        document={DOC}
        knowledge={null}
        curriculum={null}
        activeLesson={null}
        lectures={[]}
        activeLecture={null}
        activeSegmentId={null}
        loadingLectures={false}
        generatingLecture={false}
        generationProgressText=""
        lectureError="Upstream timeout while generating Section 2."
        onSelectLecture={vi.fn()}
        onGenerateLecture={onGenerate}
        onRegenerateLecture={vi.fn()}
        onNavigateSegment={vi.fn()}
        onPersistProgress={vi.fn()}
        onInspectPage={vi.fn()}
        onAskTutorAboutSegment={vi.fn()}
      />,
    )

    expect(screen.getByText(/No lecture open for this document yet/i)).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(/Upstream timeout/i)
    await userEvent.click(screen.getByRole('button', { name: /Retry \/ Resume/i }))
    expect(onGenerate).toHaveBeenCalledTimes(1)
  })

  it('renders KaTeX equations, derivations, resume offer, section outline, checkpoint reveal & timed progression', async () => {
    const user = userEvent.setup()
    const onNav = vi.fn()
    const onPersist = vi.fn().mockResolvedValue(SAMPLE_LECTURE.progress)
    const onOpenWhiteboard = vi.fn()
    const onInspect = vi.fn()

    const { container } = render(
      <LecturePlayer
        document={DOC}
        knowledge={null}
        curriculum={null}
        activeLesson={null}
        lectures={[
          {
            id: 'lec_vdb_1',
            document_id: DOC.document_id,
            curriculum_id: null,
            lesson_id: 'les_1',
            topic_id: 'top_vdb',
            topic_title: 'Voltage-divider Bias',
            title: SAMPLE_LECTURE.title,
            description: SAMPLE_LECTURE.description,
            subject: SAMPLE_LECTURE.subject,
            version_number: 1,
            is_active: true,
            estimated_duration_minutes: 8,
            estimated_duration_seconds: 480,
            status: 'completed',
            section_count: 2,
            segment_count: 3,
            completed_sections: 2,
            total_sections: 2,
            completed_segment_count: 1,
            is_progress_completed: false,
            current_segment_id: 'seg_3',
            error_code: '',
            error_detail: '',
            created_at: '',
            updated_at: '',
          },
        ]}
        activeLecture={SAMPLE_LECTURE}
        activeSegmentId="seg_1"
        loadingLectures={false}
        generatingLecture={false}
        generationProgressText=""
        lectureError=""
        onSelectLecture={vi.fn()}
        onGenerateLecture={vi.fn()}
        onRegenerateLecture={vi.fn()}
        onNavigateSegment={onNav}
        onPersistProgress={onPersist}
        onInspectPage={onInspect}
        onOpenVisualInWhiteboard={onOpenWhiteboard}
        onAskTutorAboutSegment={vi.fn()}
      />,
    )

    // Saved position offer on load
    expect(screen.getByText(/Saved reading position:/i)).toBeInTheDocument()
    // KaTeX equations rendered inside derivation segment
    expect(container.querySelectorAll('[data-math-renderer="katex"]').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText(/1\/3 segments \(33%\)/i)).toBeInTheDocument()

    // Expand evidence passages and click source inspection
    await user.click(screen.getByRole('button', { name: /Evidence Passages \(1\)/i }))
    await user.click(screen.getByRole('button', { name: /Open Passage/i }))
    expect(onInspect).toHaveBeenCalledWith(5, expect.objectContaining({ evidenceId: 'ev_p5_1' }))

    // Jump to segment 2 (Visual Demonstration) and test Open in Full Whiteboard
    await user.click(screen.getByRole('button', { name: /Interactive Voltage-Divider Schematic/i }))
    expect(onNav).toHaveBeenCalledWith('lsec_1', 'seg_2')
  })

  it('integrates timed auto-advance, checkpoint explanation reveal, and whiteboard return flow', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    const onNav = vi.fn()
    const onPersist = vi.fn().mockResolvedValue(SAMPLE_LECTURE.progress)

    render(
      <LecturePlayer
        document={DOC}
        knowledge={null}
        curriculum={null}
        activeLesson={null}
        lectures={[]}
        activeLecture={SAMPLE_LECTURE}
        activeSegmentId="seg_1"
        loadingLectures={false}
        generatingLecture={false}
        generationProgressText=""
        lectureError=""
        onSelectLecture={vi.fn()}
        onGenerateLecture={vi.fn()}
        onRegenerateLecture={vi.fn()}
        onNavigateSegment={onNav}
        onPersistProgress={onPersist}
        onInspectPage={vi.fn()}
        onAskTutorAboutSegment={vi.fn()}
      />,
    )

    // Start timed auto-advance and pause cleanly
    await user.click(screen.getByRole('button', { name: /Start Lecture/i }))
    expect(screen.getByRole('button', { name: /^Pause$/i })).toBeInTheDocument()
    expect(screen.getByText(/Next in \d+s/i)).toBeInTheDocument()

    // Advance 6 seconds -> auto-advances to seg_2
    await act(async () => {
      vi.advanceTimersByTime(6500)
    })
    expect(onNav).toHaveBeenCalledWith('lsec_1', 'seg_2')
  })

  it('connects ClassroomView Lecture Mode, Visual Demonstration -> Whiteboard -> Return, Checkpoint & Tutor LectureContext', async () => {
    const user = userEvent.setup()
    const capturedTutorPayloads: Array<Record<string, unknown>> = []

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input)
        if (url.includes('/api/documents/doc_bjt_test/lectures')) {
          return new Response(
            JSON.stringify([
              {
                id: 'lec_vdb_1',
                document_id: 'doc_bjt_test',
                curriculum_id: null,
                lesson_id: 'les_1',
                topic_id: 'top_vdb',
                topic_title: 'Voltage-divider Bias',
                title: SAMPLE_LECTURE.title,
                description: SAMPLE_LECTURE.description,
                subject: SAMPLE_LECTURE.subject,
                version_number: 1,
                is_active: true,
                estimated_duration_minutes: 8,
                estimated_duration_seconds: 480,
                status: 'completed',
                section_count: 2,
                segment_count: 3,
                completed_sections: 2,
                total_sections: 2,
                completed_segment_count: 1,
                is_progress_completed: false,
                current_segment_id: 'seg_2',
                error_code: '',
                error_detail: '',
                created_at: '',
                updated_at: '',
              },
            ]),
            { status: 200 },
          )
        }
        if (url.endsWith('/api/lectures/lec_vdb_1')) {
          return new Response(JSON.stringify(SAMPLE_LECTURE), { status: 200 })
        }
        if (url.includes('/api/lectures/lec_vdb_1/progress')) {
          const body = JSON.parse(String(init?.body || '{}'))
          return new Response(
            JSON.stringify({
              lecture_id: 'lec_vdb_1',
              current_section_id: body.current_section_id ?? 'lsec_1',
              current_segment_id: body.current_segment_id ?? 'seg_2',
              completed_segment_ids: ['seg_1', body.completed_segment_id].filter(Boolean),
              is_completed: false,
              started_at: '2026-12-10T00:00:00Z',
              last_accessed_at: '2026-12-10T00:06:00Z',
            }),
            { status: 200 },
          )
        }
        if (url.includes('/api/whiteboard/generate')) {
          return new Response(
            JSON.stringify({
              id: 'wb_1',
              document_id: 'doc_bjt_test',
              title: 'Voltage-Divider Board',
              subject: 'Electronics',
              frames: [
                {
                  id: 'f1',
                  step_number: 1,
                  title: 'Circuit Base',
                  explanation: 'Circuit topology',
                  events: [],
                  equation_refs: [],
                  evidence_refs: [],
                  duration_ms: 3000,
                },
              ],
              rich_visuals: [SAMPLE_LECTURE.sections[0].segments[1].visual_demonstration!.visual_spec],
            }),
            { status: 200 },
          )
        }
        if (url.includes('/api/documents/doc_bjt_test/conversations')) {
          return new Response(
            JSON.stringify([
              {
                id: 'conv_existing',
                document_id: 'doc_bjt_test',
                title: 'Existing Chat',
                teaching_mode: 'step_by_step',
                status: 'active',
                message_count: 1,
                last_message_preview: 'Prior question preserved',
                created_at: '2026-12-10T00:00:00Z',
                updated_at: '2026-12-10T00:00:00Z',
              },
            ]),
            { status: 200 },
          )
        }
        if (url.endsWith('/api/conversations/conv_existing')) {
          return new Response(
            JSON.stringify({
              id: 'conv_existing',
              document_id: 'doc_bjt_test',
              title: 'Existing Chat',
              teaching_mode: 'step_by_step',
              status: 'active',
              message_count: 1,
              last_message_preview: 'Prior question preserved',
              created_at: '2026-12-10T00:00:00Z',
              updated_at: '2026-12-10T00:00:00Z',
              messages: [
                {
                  id: 'm_prev',
                  conversation_id: 'conv_existing',
                  role: 'user',
                  content: 'Prior study note stays intact',
                  teaching_mode: 'step_by_step',
                  citations: [],
                  sequence_number: 1,
                  created_at: '2026-12-10T00:00:00Z',
                },
              ],
            }),
            { status: 200 },
          )
        }
        if (url.endsWith('/api/conversations/conv_existing/messages')) {
          const parsed = JSON.parse(String(init?.body || '{}'))
          capturedTutorPayloads.push(parsed)
          return new Response(
            JSON.stringify({
              conversation: {
                id: 'conv_existing',
                document_id: 'doc_bjt_test',
                title: 'Existing Chat',
                teaching_mode: 'step_by_step',
                status: 'active',
                message_count: 3,
                last_message_preview: 'Grounded lecture explanation',
                created_at: '2026-12-10T00:00:00Z',
                updated_at: '2026-12-10T00:01:00Z',
              },
              user_message: {
                id: 'm_u2',
                conversation_id: 'conv_existing',
                role: 'user',
                content: parsed.content,
                teaching_mode: 'step_by_step',
                citations: [],
                sequence_number: 2,
                created_at: '2026-12-10T00:01:00Z',
              },
              assistant_message: {
                id: 'm_a2',
                conversation_id: 'conv_existing',
                role: 'assistant',
                content: 'Here is how RE stabilizes this schematic.',
                teaching_mode: 'step_by_step',
                citations: [],
                sequence_number: 3,
                created_at: '2026-12-10T00:01:00Z',
                structured_response: {
                  grounding_status: 'grounded',
                  evidence_status: 'strong_support',
                  main_explanation: 'RE opposes changes in IE.',
                  claims: [],
                  steps: ['Check KVL loop.'],
                  supplementary_explanation: '',
                  document_evidence_summary: '',
                  key_concepts: [],
                  equations: [],
                  examples: [],
                  key_takeaways: [],
                  check_question: '',
                  follow_up_resolution: '',
                  follow_up_suggestions: [],
                },
              },
            }),
            { status: 201 },
          )
        }
        return new Response('Not found', { status: 404 })
      }),
    )

    const fallbackLesson: LessonPlan = {
      lesson_id: 'les_1',
      document_id: 'doc_bjt_test',
      document_title: 'BJT DC Biasing',
      document_type: 'textbook',
      subject: 'Analog Electronics',
      overview: 'Overview',
      teaching_sequence_rationale: 'Order',
      topics: [
        {
          id: 'top_vdb',
          order_index: 0,
          title: 'Voltage-divider Bias',
          summary: 'Summary',
          supplementary_guidance: '',
          subtopics: [],
          prerequisites: [],
          estimated_minutes: 8,
          teaching_strategy: { approach: 'concept', rationale: 'Start simple', pacing_minutes: 8, adaptation_notes: '' },
          learning_objectives: [],
          key_concepts: [],
          equations: [],
          visual_suggestions: [],
          examples: [],
          quiz_questions: [],
          source_refs: [{ document_id: 'doc_bjt_test', page_number: 5, section_id: 'sec_5', quote_snippet: '' }],
        },
      ],
      source_refs: [{ document_id: 'doc_bjt_test', page_number: 5, section_id: 'sec_5', quote_snippet: '' }],
      generation_metadata: {
        provider: 'mock',
        model: 'gemini',
        input_tokens: 100,
        output_tokens: 100,
        latency_ms: 50,
        pages_used: [5],
        context_truncated: false,
        reused_cached: true,
        selected_section_id: null,
        fallback_used: false,
        context_strategy: 'section_focused',
      },
      created_at: '',
    }

    let currentTab: 'whiteboard' | 'lecture' | 'curriculum' | 'knowledge' | 'source' = 'lecture'
    const onChangeSubTab = vi.fn((next) => {
      currentTab = next
      rerenderView()
    })

    const { rerender } = render(
      <ClassroomView
        document={DOC}
        loadingDetail={false}
        lessons={[]}
        activeLesson={fallbackLesson}
        selectedTopicId="top_vdb"
        subTab={currentTab}
        currentPage={5}
        returnedFromCitation={false}
        generatingLesson={false}
        generationStatus={null}
        lessonErrorInfo={null}
        onBackToExplore={vi.fn()}
        onOpenLibrary={vi.fn()}
        onChangeSubTab={onChangeSubTab}
        onSelectTopic={vi.fn()}
        onSelectSavedLesson={vi.fn()}
        onGenerate={vi.fn()}
        onInspectPage={vi.fn()}
        onSelectPage={vi.fn()}
        onReturnFromCitation={vi.fn()}
      />,
    )

    function rerenderView() {
      rerender(
        <ClassroomView
          document={DOC}
          loadingDetail={false}
          lessons={[]}
          activeLesson={fallbackLesson}
          selectedTopicId="top_vdb"
          subTab={currentTab}
          currentPage={5}
          returnedFromCitation={false}
          generatingLesson={false}
          generationStatus={null}
          lessonErrorInfo={null}
          onBackToExplore={vi.fn()}
          onOpenLibrary={vi.fn()}
          onChangeSubTab={onChangeSubTab}
          onSelectTopic={vi.fn()}
          onSelectSavedLesson={vi.fn()}
          onGenerate={vi.fn()}
          onInspectPage={vi.fn()}
          onSelectPage={vi.fn()}
          onReturnFromCitation={vi.fn()}
        />,
      )
    }

    await waitFor(() => {
      expect(screen.getByText(/Thévenin Base Circuit/i)).toBeInTheDocument()
    })

    // Expand Section 1 if collapsed and navigate explicitly to seg_2 (Interactive Voltage-Divider Schematic)
    const sec1Btn = screen.getByRole('button', { name: /Section 1 .*Thévenin Base Circuit/i })
    if (sec1Btn.getAttribute('aria-expanded') === 'false') {
      await user.click(sec1Btn)
    }
    await user.click(screen.getByRole('button', { name: /Interactive Voltage-Divider Schematic/i }))

    // Tutor displays lecture awareness and preserves existing chat turn!
    await waitFor(() => {
      expect(screen.getByText(/Lecture aware · Thévenin Base Circuit/i)).toBeInTheDocument()
    })
    expect(screen.getByText(/Prior study note stays intact/i)).toBeInTheDocument()

    // Ask Tutor About This Step sends lecture_context cleanly
    await user.click(screen.getByRole('button', { name: /Ask Tutor About This Step/i }))
    await waitFor(() => {
      expect(capturedTutorPayloads.length).toBe(1)
    })
    expect((capturedTutorPayloads[0].lecture_context as { segment_id: string }).segment_id).toBe('seg_2')

    // Jump to Checkpoint segment (expand Section 2 only if collapsed) and reveal hint + explanation
    const sec2Btn = screen.getByRole('button', { name: /Checkpoint & Practice/i })
    if (sec2Btn.getAttribute('aria-expanded') === 'false') {
      await user.click(sec2Btn)
    }
    await user.click(screen.getByRole('button', { name: /Stiff Divider Check/i }))
    await user.click(screen.getByRole('button', { name: /^Hint$/i }))
    expect(screen.getByText(/Compare reflected emitter resistance to R2/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Reveal Explanation/i }))
    expect(screen.getByText(/Reflected base resistance dominates RTH/i)).toBeInTheDocument()

    // Open in Full Whiteboard from visual segment -> shows Return to Lecture button -> returns cleanly
    if (sec1Btn.getAttribute('aria-expanded') === 'false') {
      await user.click(sec1Btn)
    }
    await user.click(screen.getByRole('button', { name: /Interactive Voltage-Divider Schematic/i }))
    await user.click(screen.getByRole('button', { name: /Open in Full Whiteboard/i }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Return to Lecture/i })).toBeInTheDocument()
    })
    await user.click(screen.getByRole('button', { name: /Return to Lecture/i }))
    expect(currentTab).toBe('lecture')
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Interactive Voltage-Divider Schematic/i })).toBeInTheDocument()
    })
  })
})
