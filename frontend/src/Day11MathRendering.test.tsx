import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { MathRenderer } from './components/Math/MathRenderer'
import { RichMathText } from './components/Math/RichMathText'
import { parseMathSegments, prepareLatexForKatex } from './components/Math/mathUtils'
import { WhiteboardCanvas } from './components/Classroom/WhiteboardCanvas'
import { TeachingWhiteboard } from './components/Classroom/TeachingWhiteboard'
import { KnowledgeExplorer } from './components/Knowledge/KnowledgeExplorer'
import { TutorPanel } from './components/Classroom/TutorPanel'
import { reconstructSceneAtStep } from './components/Classroom/whiteboardSceneReducer'
import type { DocumentDetail } from './types/document'
import type { WhiteboardFrameScene } from './types/whiteboard'
import type { LessonPlan, LessonTopic } from './types/lesson'

const SAMPLE_DOC: DocumentDetail = {
  document_id: 'doc_bjt',
  filename: 'BJT_Biasing_Problems.pdf',
  file_size_bytes: 1024,
  page_count: 10,
  extracted_characters: 5000,
  section_count: 1,
  has_selectable_text: true,
  heading_source: 'toc',
  extraction_status: 'completed',
  created_at: '2026-01-01T00:00:00Z',
  metadata: {
    title: 'BJT Biasing',
    author: 'Test',
    subject: 'Electronics',
    creator: 'LaTeX',
    producer: 'pdf',
  },
  pages: [],
  sections: [],
}

const SAMPLE_TOPIC: LessonTopic = {
  id: 'top_vdb',
  order_index: 0,
  title: 'Voltage-Divider Bias',
  summary: 'Stabilize Q-point using \\( V_{TH} = V_{CC} \\frac{R_2}{R_1 + R_2} \\).',
  supplementary_guidance: '',
  subtopics: [],
  estimated_minutes: 12,
  prerequisites: [],
  teaching_strategy: {
    approach: 'Step-by-step circuit analysis',
    rationale: 'Focuses on Thévenin reduction.',
    pacing_minutes: 12,
    adaptation_notes: '',
  },
  learning_objectives: [
    {
      id: 'obj_1',
      description: 'Compute \\( I_B \\) from Thévenin equivalent.',
      bloom_level: 'apply',
      source_refs: [{ document_id: 'doc_bjt', page_number: 5, section_id: null, quote_snippet: '' }],
    },
  ],
  key_concepts: [],
  equations: [
    {
      label: 'Base Current Equation',
      latex: 'I_B = \\frac{V_{TH} - V_{BE}}{R_{TH} + (\\beta + 1)R_E}',
      meaning: 'Exact DC base current with reflected emitter resistance \\( (\\beta+1)R_E \\).',
      source_refs: [{ document_id: 'doc_bjt', page_number: 5, section_id: null, quote_snippet: '' }],
    },
  ],
  examples: [],
  visual_suggestions: [],
  quiz_questions: [],
  source_refs: [{ document_id: 'doc_bjt', page_number: 5, section_id: null, quote_snippet: '' }],
}

describe('Day 11 Mathematical Rendering Engine (KaTeX)', () => {
  it('renders inline, display, fractions, subscripts, superscripts, Greek symbols, matrices, integrals, aligned derivations, and numbered equations', () => {
    const { container, rerender } = render(
      <div>
        <MathRenderer latex="I_C = \beta I_B + x^2" />
        <MathRenderer
          latex="\int_0^1 x^2\,dx = \frac{1}{3}"
          displayMode
          label="Definite Integral"
          number={1}
        />
        <MathRenderer
          latex="\begin{bmatrix} 1 & 2 \\ 3 & 4 \end{bmatrix}"
          displayMode
          label="Matrix"
        />
        <MathRenderer
          latex="\begin{aligned} V_{TH} &= V_{CC}\frac{R_2}{R_1+R_2} \\ I_C &= \beta I_B \end{aligned}"
          displayMode
          label="Aligned Derivation"
          number={2}
        />
      </div>,
    )

    const katexNodes = container.querySelectorAll('[data-math-renderer="katex"]')
    expect(katexNodes).toHaveLength(4)
    expect(container.querySelectorAll('.katex').length).toBe(4)
    expect(screen.getByText('Definite Integral')).toBeInTheDocument()
    expect(screen.getByText('(1)')).toBeInTheDocument()
    expect(screen.getByText('(2)')).toBeInTheDocument()

    // Re-rendering with same props stays stable
    rerender(
      <div>
        <MathRenderer latex="I_C = \beta I_B + x^2" />
      </div>,
    )
    expect(container.querySelectorAll('.katex').length).toBe(1)
  })

  it('safely handles malformed LaTeX, unsafe commands, empty strings, and excessive nesting without crashing', () => {
    const onErr = vi.fn()
    const { container, rerender } = render(
      <div>
        <MathRenderer latex="\frac{a}{" displayMode label="Malformed Fraction" onError={onErr} />
        <MathRenderer latex="\href{javascript:alert(1)}{click}" displayMode label="Unsafe Href" />
        <MathRenderer latex="\includegraphics{secret.png}" displayMode label="Unsafe Img" />
        <MathRenderer latex={'{'.repeat(20) + 'x' + '}'.repeat(20)} displayMode label="Too Deep" />
        <MathRenderer latex="   " displayMode label="Empty" />
      </div>,
    )

    expect(onErr).toHaveBeenCalled()
    expect(container.querySelectorAll('a, img, script')).toHaveLength(0)
    expect(screen.getByText('\\frac{a}{')).toBeInTheDocument()
    expect(screen.getAllByText(/Displayed as source notation/i).length).toBeGreaterThanOrEqual(4)

    // Recovery from malformed to valid LaTeX renders KaTeX cleanly on update
    rerender(<MathRenderer latex="V_{BE} = 0.7\,\mathrm{V}" displayMode label="Recovered" />)
    expect(container.querySelectorAll('.katex').length).toBe(1)
  })

  it('parses inline \\(...\\), display \\[...\\], excludes code blocks, currency $100, shell vars $HOME, URLs, and normalizes Unicode deterministically', () => {
    const sample =
      'Costs $100 or $200 on $HOME. URL https://example.com/(x+y). ' +
      'Inline `V_{TH}` in code and ```I_B = 5``` stay code. ' +
      'Divider subscript $R_2$ and $I_C$. ' +
      'Actual math: \\( I_C = \\beta I_B \\) and display \\[ V_{TH} = V_{CC}\\frac{R_2}{R_1+R_2} \\].'

    const segs = parseMathSegments(sample)
    const mathSegs = segs.filter((s) => s.type === 'math')
    const codeSegs = segs.filter((s) => s.type === 'code')

    expect(mathSegs).toHaveLength(4)
    expect(mathSegs[0]).toMatchObject({ content: 'R_2', displayMode: false })
    expect(mathSegs[1]).toMatchObject({ content: 'I_C', displayMode: false })
    expect(mathSegs[2]).toMatchObject({ content: 'I_C = \\beta I_B', displayMode: false })
    expect(mathSegs[3]).toMatchObject({
      content: 'V_{TH} = V_{CC}\\frac{R_2}{R_1+R_2}',
      displayMode: true,
    })
    expect(codeSegs).toHaveLength(2)

    const { container } = render(<RichMathText text={sample} />)
    expect(container.querySelectorAll('.katex').length).toBe(4)
    expect(container.textContent).toContain('$100 or $200 on $HOME')
    expect(container.textContent).toContain('https://example.com/(x+y)')

    // Deterministic Unicode normalization keeps original string untouched
    const norm = prepareLatexForKatex('(β+1)R_E ≥ 10 R_{TH}')
    expect(norm.original).toBe('(β+1)R_E ≥ 10 R_{TH}')
    expect(norm.normalized).toBe('(\\beta +1)R_E \\ge 10 R_{TH}')
    expect(norm.valid).toBe(true)
  })

  it('renders KaTeX equations inside WhiteboardCanvas SVG cards and TeachingWhiteboard step view (including reduced motion)', () => {
    const sceneFrames: WhiteboardFrameScene[] = [
      {
        id: 'f1',
        step_number: 1,
        title: 'Base Current KVL',
        explanation: 'Using \\( V_{TH} \\), compute \\( I_B \\).',
        events: [
          {
            event_type: 'reveal_equation',
            object: {
              id: 'eq_ib',
              type: 'equation',
              x: 420,
              y: 120,
              width: 340,
              height: 70,
              label: 'Base Current',
              latex: 'I_B = \\frac{V_{TH} - V_{BE}}{R_{TH} + (\\beta + 1)R_E}',
              description: 'Emitter stabilization included',
              color: 'terracotta',
              z_index: 5,
            },
          },
        ],
        evidence_refs: [],
        duration_ms: 4000,
        equation_refs: [],
        checkpoint: null,
      },
    ]

    const reconstructed = reconstructSceneAtStep(sceneFrames, 0)
    const { container: svgContainer } = render(
      <WhiteboardCanvas
        title="Base Current KVL"
        sceneState={reconstructed}
        animate={false}
        reducedMotion={true}
        activeTool="none"
        annotationsVisible={false}
        annotations={[]}
        onAddAnnotation={() => {}}
      />,
    )
    const eqGroup = svgContainer.querySelector('[data-object-id="eq_ib"]')
    expect(eqGroup).not.toBeNull()
    expect(eqGroup?.getAttribute('data-equation-latex')).toContain('\\frac{V_{TH} - V_{BE}}')
    expect(eqGroup?.querySelector('.katex')).not.toBeNull()

    const { container: wbContainer } = render(
      <TeachingWhiteboard
        lessonSubject="Analog Electronics"
        topic={SAMPLE_TOPIC}
        topicIndex={0}
        totalTopics={1}
        sections={[]}
        frames={[
          {
            id: 'step_eq',
            kind: 'equation',
            title: 'Base Current Equation',
            stepLabel: 'Equation',
            equation: SAMPLE_TOPIC.equations[0],
            sourceRefs: SAMPLE_TOPIC.source_refs,
          },
        ]}
        activeStepIndex={0}
        showAllSteps={false}
        isPlaying={false}
        interactionMode="text"
        onSelectStep={() => {}}
        onToggleShowAll={() => {}}
        onTogglePlay={() => {}}
        onSwitchMode={() => {}}
        onPrevTopic={() => {}}
        onNextTopic={() => {}}
        onInspectPage={() => {}}
      />,
    )
    const wb = within(wbContainer).getByLabelText('Teaching whiteboard')
    expect(wb.querySelectorAll('.katex').length).toBeGreaterThanOrEqual(2)
  })

  it('renders extracted PDF equations and variable symbols with KaTeX in KnowledgeExplorer', () => {
    const { container } = render(
      <KnowledgeExplorer
        document={SAMPLE_DOC}
        knowledge={{
          overview: {
            document_id: 'doc_bjt',
            title: 'BJT Biasing',
            subject: 'Electronics',
            document_type: 'problem_set',
            short_description: 'DC biasing guide.',
            learning_level: 'undergraduate',
            language: 'en',
            total_pages: 10,
            chapter_count: 1,
            topic_count: 1,
            concept_count: 0,
            equation_count: 1,
            dependency_count: 0,
            structural_authority: 'toc',
            understanding_status: 'completed',
            understanding_version: '1.0',
            extractor_version: '1.0',
            generated_at: '2026-01-01T00:00:00Z',
            provider: 'gemini',
            model: 'gemini-3.7-flash',
          },
          chapters: [
            {
              id: 'ch_1',
              title: 'Voltage Divider',
              description: 'Bias stabilization',
              order_index: 0,
              start_page: 5,
              end_page: 6,
              source_type: 'toc',
              source_section_id: null,
              topics: [
                {
                  id: 'kt_1',
                  title: 'Voltage-divider Bias',
                  description: 'Uses \\( V_{TH} \\).',
                  chapter_id: 'ch_1',
                  start_page: 5,
                  end_page: 6,
                  order_index: 0,
                  source_type: 'toc',
                  source_pages: [5, 6],
                  learning_objectives: ['Apply \\( I_B = \\frac{V_{TH} - V_{BE}}{R_{TH} + (\\beta+1)R_E} \\).'],
                  worked_examples: [],
                  key_concepts: [],
                  equations: [
                    {
                      id: 'keq_1',
                      name: 'Thévenin Base Voltage',
                      latex: 'V_{TH} = V_{CC} \\frac{R_2}{R_1 + R_2}',
                      description: 'Equivalent voltage divider source.',
                      topic_id: 'kt_1',
                      source_pages: [5],
                      variables: [
                        { symbol: 'V_{TH}', name: 'Thévenin Voltage', meaning: 'Open-circuit base voltage', unit: 'V' },
                        { symbol: '\\beta', name: 'Current Gain', meaning: 'Forward DC gain', unit: null },
                      ],
                    },
                  ],
                  prerequisites: [],
                },
              ],
            },
          ],
          prerequisites: [],
          reused_cached: true,
        }}
        status={null}
        busy={false}
        error=""
        onAnalyze={async () => {}}
        onRetry={async () => {}}
        onInspectPage={() => {}}
      />,
    )

    expect(container.querySelectorAll('.katex').length).toBeGreaterThanOrEqual(4)
    expect(screen.getByText('Thévenin Base Voltage')).toBeInTheDocument()
  })

  it('renders inline math, aligned derivations, structured equations, and malformed fallbacks inside TutorPanel', async () => {
    const lesson: LessonPlan = {
      lesson_id: 'les_bjt_math',
      document_id: 'doc_bjt',
      document_title: 'BJT_Biasing_Problems.pdf',
      document_type: 'lecture_notes',
      subject: 'Analog Electronics',
      overview: 'BJT Biasing',
      teaching_sequence_rationale: 'Ordered by voltage divider prerequisites',
      topics: [SAMPLE_TOPIC],
      source_refs: [{ document_id: 'doc_bjt', page_number: 5, section_id: null, quote_snippet: '' }],
      created_at: '2026-01-01T00:00:00Z',
      generation_metadata: {
        provider: 'mock',
        model: 'mock-v1',
        latency_ms: 10,
        context_strategy: 'section_focused',
        pages_used: [5],
        context_truncated: false,
        selected_section_id: null,
        input_tokens: 100,
        output_tokens: 80,
        fallback_used: false,
        reused_cached: true,
      },
    }

    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/conversations')) {
        return new Response(
          JSON.stringify([
            {
              id: 'conv_math_1',
              document_id: 'doc_bjt',
              curriculum_id: null,
              lesson_id: 'les_bjt_math',
              topic_id: 'top_vdb',
              title: 'BJT Equations',
              status: 'active',
              teaching_mode: 'step_by_step',
              message_count: 2,
              created_at: '2026-01-01T00:00:00Z',
              updated_at: '2026-01-01T00:00:00Z',
            },
          ]),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.includes('/conversations/conv_math_1')) {
        return new Response(
          JSON.stringify({
            id: 'conv_math_1',
            document_id: 'doc_bjt',
            curriculum_id: null,
            lesson_id: 'les_bjt_math',
            topic_id: 'top_vdb',
            title: 'BJT Equations',
            status: 'active',
            teaching_mode: 'step_by_step',
            created_at: '2026-01-01T00:00:00Z',
            updated_at: '2026-01-01T00:00:00Z',
            messages: [
              {
                id: 'msg_1',
                conversation_id: 'conv_math_1',
                role: 'user',
                content: 'Derive voltage-divider bias current.',
                teaching_mode: 'step_by_step',
                sequence_number: 1,
                created_at: '2026-01-01T00:00:00Z',
                citations: [],
              },
              {
                id: 'msg_2',
                conversation_id: 'conv_math_1',
                role: 'assistant',
                content: 'Using KVL',
                teaching_mode: 'step_by_step',
                sequence_number: 2,
                created_at: '2026-01-01T00:00:00Z',
                citations: [],
                structured_response: {
                  grounding_status: 'grounded',
                  evidence_status: 'strong_support',
                  evidence_status_explanation: '',
                  follow_up_resolution: '',
                  main_explanation:
                    'Base current follows \\( I_B = \\frac{V_{TH} - V_{BE}}{R_{TH} + (\\beta+1)R_E} \\) with derivation: \\[ \\begin{aligned} V_{TH} &= V_{CC}\\frac{R_2}{R_1+R_2} \\\\ I_C &= \\beta I_B \\end{aligned} \\]',
                  claims: [],
                  steps: ['Find \\( R_{TH} = R_1 \\parallel R_2 \\).'],
                  supplementary_explanation: '',
                  document_evidence_summary: '',
                  key_concepts: [],
                  equations: [
                    {
                      label: 'Collector Gain',
                      latex: 'I_C = \\beta I_B',
                      meaning: 'Active region collector current',
                      source_refs: [{ document_id: 'doc_bjt', page_number: 5, section_id: null, quote_snippet: '' }],
                    },
                    {
                      label: 'Broken Formula Fallback',
                      latex: '\\frac{V_{TH}}{',
                      meaning: 'Deliberately malformed check',
                      source_refs: [{ document_id: 'doc_bjt', page_number: 5, section_id: null, quote_snippet: '' }],
                    },
                  ],
                  examples: [],
                  key_takeaways: ['Emitter feedback reduces sensitivity to \\( \\beta \\).'],
                  check_question: '',
                  source_refs: [],
                  follow_up_suggestions: [],
                  retrieved_pages: [5],
                },
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      return new Response('{}', { status: 404 })
    })

    try {
      const { container } = render(
        <TutorPanel
          document={SAMPLE_DOC}
          lesson={lesson}
          activeTopic={SAMPLE_TOPIC}
          sections={[]}
          frames={[]}
          activeStepIndex={0}
          generating={false}
          onSelectTopic={() => {}}
          onSelectStep={() => {}}
          onInspectPage={() => {}}
          onFocusRegenerate={async () => {}}
        />,
      )

      const answerCard = await screen.findByLabelText('Grounded AI Tutor Answer')
      expect(within(answerCard).getByText('Collector Gain')).toBeInTheDocument()
      expect(within(answerCard).getByText('Broken Formula Fallback')).toBeInTheDocument()
      expect(within(answerCard).getByText('\\frac{V_{TH}}{')).toBeInTheDocument()
      expect(container.querySelectorAll('.katex').length).toBeGreaterThanOrEqual(5)
    } finally {
      fetchSpy.mockRestore()
    }
  })
})
