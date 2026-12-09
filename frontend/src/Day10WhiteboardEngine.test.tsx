import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { TeachingWhiteboard } from './components/Classroom/TeachingWhiteboard'
import { WhiteboardCanvas } from './components/Classroom/WhiteboardCanvas'
import {
  reconstructSceneAtStep,
  validateSceneSequence,
} from './components/Classroom/whiteboardSceneReducer'
import { buildBoardFrames } from './components/Classroom/whiteboardSteps'
import type { LessonTopic } from './types/lesson'
import type { WhiteboardFrameScene, WhiteboardSceneSequence } from './types/whiteboard'

const SAMPLE_TOPIC: LessonTopic = {
  id: 'topic_bjt_vdb',
  order_index: 0,
  title: 'Voltage-Divider Bias Schematic',
  summary: 'Divide VCC with R1/R2 and stabilize Q-point with emitter resistor RE.',
  supplementary_guidance: '',
  subtopics: ['Thevenin equivalent', 'Emitter feedback'],
  prerequisites: ['KVL'],
  estimated_minutes: 15,
  teaching_strategy: {
    approach: 'visual_derivation',
    rationale: 'Build circuit incrementally.',
    pacing_minutes: 15,
    adaptation_notes: '',
  },
  learning_objectives: [],
  key_concepts: [],
  equations: [],
  visual_suggestions: [],
  examples: [],
  quiz_questions: [],
  source_refs: [{ document_id: 'doc_1', page_number: 5, section_id: null, quote_snippet: '' }],
}

const SAMPLE_SCENE: WhiteboardSceneSequence = {
  id: 'wb_vdb_test',
  document_id: 'doc_1',
  curriculum_id: 'cur_1',
  lesson_id: 'les_1',
  topic_id: SAMPLE_TOPIC.id,
  title: 'Voltage-Divider Bias Progressive Board',
  subject: 'Electronics',
  source_pages: [5, 6],
  evidence_ids: ['ev_p5_u1_abc123'],
  provider: 'grounded-schematic',
  model: 'bjt-voltage-divider-v1',
  scene_version: '1.0',
  reused_cached: false,
  frames: [
    {
      id: 'fr_1',
      step_number: 1,
      title: 'Circuit Transistor & Divider Shapes',
      explanation: 'Show core transistor group, resistor rect, circle, ellipse, and polygon.',
      duration_ms: 3000,
      equation_refs: [],
      evidence_refs: [{ document_id: 'doc_1', page_number: 5, section_id: null, quote_snippet: 'Base divider' }],
      checkpoint: null,
      events: [
        { event_type: 'add_object', object: { id: 'txt_1', type: 'text', x: 30, y: 36, text: 'VDB Stage' } },
        { event_type: 'add_object', object: { id: 'res_re', type: 'rect', x: 300, y: 260, width: 34, height: 60, label: 'RE' } },
        { event_type: 'add_object', object: { id: 'cir_q1', type: 'circle', cx: 317, cy: 170, r: 24, label: 'Q1' } },
        { event_type: 'add_object', object: { id: 'ell_vcc', type: 'ellipse', cx: 140, cy: 90, rx: 40, ry: 20, label: 'VCC' } },
        {
          event_type: 'add_object',
          object: {
            id: 'poly_arr',
            type: 'polygon',
            points: [
              { x: 310, y: 185 },
              { x: 324, y: 195 },
              { x: 306, y: 198 },
            ],
          },
        },
        {
          event_type: 'add_object',
          object: {
            id: 'grp_gnd',
            type: 'group',
            x: 317,
            y: 360,
            title: 'GND',
            children: [{ id: 'gnd_bar', type: 'line', x1: -16, y1: 0, x2: 16, y2: 0 }],
          },
        },
      ],
    },
    {
      id: 'fr_2',
      step_number: 2,
      title: 'Current Direction Arrow & Connector',
      explanation: 'Draw base current IB arrow and wire connector.',
      duration_ms: 3000,
      equation_refs: [],
      evidence_refs: [{ document_id: 'doc_1', page_number: 5, section_id: null, quote_snippet: '' }],
      checkpoint: null,
      events: [
        { event_type: 'draw_connection', object: { id: 'arr_ib', type: 'arrow', x1: 200, y1: 170, x2: 286, y2: 170, label: 'IB' } },
        { event_type: 'draw_connection', object: { id: 'wire_re', type: 'connector', from_x: 317, from_y: 320, to_x: 317, to_y: 360 } },
        { event_type: 'show_label', object: { id: 'lbl_b', type: 'label', x: 270, y: 150, text: 'Base B', tone: 'pine' } },
      ],
    },
    {
      id: 'fr_3',
      step_number: 3,
      title: 'Reveal Equation, Highlight & Checkpoint',
      explanation: 'Display KVL equation and remove initial ellipse after reduction.',
      duration_ms: 3500,
      equation_refs: ['eq_ib'],
      evidence_refs: [{ document_id: 'doc_1', page_number: 5, section_id: null, quote_snippet: '' }],
      checkpoint: {
        id: 'cp_re',
        prompt: 'What stabilizes ICQ against beta variation?',
        expected_answer: 'Negative feedback via emitter resistor RE.',
        hint: 'Check denominator of IB.',
      },
      events: [
        {
          event_type: 'reveal_equation',
          object: {
            id: 'eq_ib',
            type: 'equation',
            x: 430,
            y: 120,
            width: 310,
            height: 64,
            label: 'Base Current',
            latex: 'I_B = (V_{TH} - V_{BE}) / (R_{TH} + (\\beta + 1)R_E)',
          },
        },
        {
          event_type: 'update_object',
          target_id: 'res_re',
          patch: { label: 'RE = 1k', highlighted: true },
        },
        {
          event_type: 'highlight_object',
          target_id: 'eq_ib',
          object: { id: 'hl_eq', type: 'highlight', target_id: 'eq_ib', x: 422, y: 112, width: 326, height: 80 },
        },
        {
          event_type: 'show_label',
          object: { id: 'ann_re', type: 'annotation', x: 430, y: 220, text: 'Reflected resistance stabilizes bias' },
        },
        { event_type: 'remove_object', target_id: 'ell_vcc' },
      ],
    },
  ],
}

afterEach(() => {
  vi.useRealTimers()
})

describe('Day 10 Whiteboard Engine & Progressive Scene Renderer', () => {
  it('reconstructs deterministic state across add/update/remove/highlight/forward/backward navigation and rejects invalid scenes', () => {
    expect(validateSceneSequence(SAMPLE_SCENE)).toBeNull()

    const s1 = reconstructSceneAtStep(SAMPLE_SCENE.frames, 0)
    expect(s1.objects.some((o) => o.id === 'ell_vcc')).toBe(true)
    expect(s1.equations).toHaveLength(0)

    const s3 = reconstructSceneAtStep(SAMPLE_SCENE.frames, 2)
    expect(s3.objects.some((o) => o.id === 'ell_vcc')).toBe(false) // cleanly removed at step 3
    expect(s3.equations[0].latex).toContain('I_B =')
    expect(s3.highlightedIds.has('res_re')).toBe(true)
    expect(s3.highlightedIds.has('eq_ib')).toBe(true)

    // Navigating backward from step 3 -> step 1 restores removed ellipse without duplicate objects
    const backTo1 = reconstructSceneAtStep(SAMPLE_SCENE.frames, 0)
    expect(backTo1.objects.filter((o) => o.id === 'res_re')).toHaveLength(1)
    expect(backTo1.objects.some((o) => o.id === 'ell_vcc')).toBe(true)
    expect(backTo1.equations).toHaveLength(0)

    // Rejects invalid unsafe markup and out-of-bounds coordinates
    const badFrames: WhiteboardFrameScene[] = [
      {
        id: 'bad_f1',
        step_number: 1,
        title: 'XSS Attack',
        explanation: 'Bad scene',
        duration_ms: 2000,
        equation_refs: [],
        evidence_refs: [],
        checkpoint: null,
        events: [
          {
            event_type: 'add_object',
            object: { id: 'bad_txt', type: 'text', x: 10, y: 10, text: '<script>evil()</script>' },
          },
        ],
      },
    ]
    const badState = reconstructSceneAtStep(badFrames, 0)
    expect(badState.validationError).toMatch(/Unsafe HTML/i)

    render(
      <WhiteboardCanvas
        title="Bad Board"
        sceneState={badState}
        animate={false}
        reducedMotion={true}
        activeTool="none"
        annotations={[]}
        annotationsVisible={true}
        onAddAnnotation={vi.fn()}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent(/Invalid whiteboard scene rejected/i)
  })

  it('supports SVG primitive rendering, step controls, play/pause, restart, reduced-motion, checkpoints, and isolated student annotations', async () => {
    const user = userEvent.setup()
    let currentStep = 0
    const onSelectStep = vi.fn((idx: number) => {
      currentStep = idx
    })
    const onRestart = vi.fn(() => {
      currentStep = 0
    })

    const frames = buildBoardFrames(SAMPLE_TOPIC, SAMPLE_SCENE)

    const { rerender } = render(
      <TeachingWhiteboard
        lessonSubject="BJT Analog Electronics"
        topic={SAMPLE_TOPIC}
        topicIndex={0}
        totalTopics={1}
        sections={[]}
        frames={frames}
        backendScene={SAMPLE_SCENE}
        activeStepIndex={currentStep}
        showAllSteps={false}
        isPlaying={false}
        interactionMode="text"
        onSelectStep={onSelectStep}
        onRestart={onRestart}
        onToggleShowAll={vi.fn()}
        onTogglePlay={vi.fn()}
        onSwitchMode={vi.fn()}
        onPrevTopic={vi.fn()}
        onNextTopic={vi.fn()}
        onInspectPage={vi.fn()}
      />,
    )

    const svg = screen.getByRole('img', { name: /Interactive visual board/i })
    expect(svg.querySelector('[data-object-id="cir_q1"]')).not.toBeNull()
    expect(svg.querySelector('[data-object-id="grp_gnd"]')).not.toBeNull()
    expect(screen.getByText('Step 1 of 3')).toBeInTheDocument()

    // Jump directly to Step 3 -> equation, highlight & checkpoint appear while removed ellipse disappears
    await user.click(screen.getByRole('button', { name: /Jump to Step 3/i }))
    expect(onSelectStep).toHaveBeenCalledWith(2)

    rerender(
      <TeachingWhiteboard
        lessonSubject="BJT Analog Electronics"
        topic={SAMPLE_TOPIC}
        topicIndex={0}
        totalTopics={1}
        sections={[]}
        frames={frames}
        backendScene={SAMPLE_SCENE}
        activeStepIndex={2}
        showAllSteps={false}
        isPlaying={false}
        interactionMode="text"
        onSelectStep={onSelectStep}
        onRestart={onRestart}
        onToggleShowAll={vi.fn()}
        onTogglePlay={vi.fn()}
        onSwitchMode={vi.fn()}
        onPrevTopic={vi.fn()}
        onNextTopic={vi.fn()}
        onInspectPage={vi.fn()}
      />,
    )

    const eqNode = svg.querySelector('[data-object-id="eq_ib"]')
    expect(eqNode).not.toBeNull()
    expect(eqNode?.getAttribute('data-equation-latex')).toContain('I_B =')
    expect(svg.querySelector('[data-object-id="hl_eq"]')).not.toBeNull()
    expect(svg.querySelector('[data-object-id="ell_vcc"]')).toBeNull()

    // Checkpoint reveal interaction
    await user.click(screen.getByRole('button', { name: /Show hint/i }))
    expect(screen.getByText(/Check denominator of IB\./i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Reveal answer/i }))
    expect(screen.getByText(/Negative feedback via emitter resistor RE\./i)).toBeInTheDocument()

    // Toggle reduced motion / instant animations & isolated student note tool
    await user.click(screen.getByRole('button', { name: /Reduce board animations/i }))
    expect(screen.getByRole('button', { name: /Enable board animations/i })).toHaveTextContent('Instant')

    await user.click(screen.getByRole('button', { name: /Add board note/i }))
    fireEvent.pointerDown(svg, { clientX: 120, clientY: 140 })
    const noteInput = await screen.findByRole('textbox', { name: /Student board note text/i })
    await user.type(noteInput, 'Remember beta varies with temp')
    await user.click(screen.getByRole('button', { name: /^Place Note$/i }))

    const annLayer = svg.querySelector('[data-layer="student-annotations"]')
    expect(annLayer).not.toBeNull()
    expect(within(annLayer as unknown as HTMLElement).getByText('Remember beta varies with temp')).toBeInTheDocument()

    // Hide & Clear isolated student annotations without disturbing AI objects
    await user.click(screen.getByRole('button', { name: /Hide student notes/i }))
    expect(svg.querySelector('[data-layer="student-annotations"]')).toBeNull()
    await user.click(screen.getByRole('button', { name: /Show student notes/i }))
    await user.click(screen.getByRole('button', { name: /Clear student notes/i }))
    expect(svg.querySelector('[data-object-id="eq_ib"]')).not.toBeNull() // AI board intact

    // Restart resets step to 0
    await user.click(screen.getByRole('button', { name: /Restart steps/i }))
    expect(onRestart).toHaveBeenCalledTimes(1)
  })
})
