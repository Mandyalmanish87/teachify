import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ClassroomSceneRenderer } from './components/Scenes/ClassroomSceneRenderer'
import type { ClassroomScene } from './types/classroomScene'

const SLIDE_SCENE: ClassroomScene = {
  scene_id: 'scene_bjt_slide_01',
  schema_version: '1.0',
  scene_type: 'lecture_slide',
  order_index: 0,
  title: 'Why Voltage-Divider Bias Stabilizes the Q-Point',
  learning_objective: 'Contrast fixed bias sensitivity against voltage-divider emitter feedback.',
  explanation: 'Emitter feedback keeps collector current steady across beta variation.',
  estimated_duration_seconds: 95,
  source_refs: [
    {
      document_id: '6eb24171-230f-40de-ad1d-5e4c975a077e',
      page_number: 12,
      section_id: 'sec_3_2',
      quote_snippet: 'The voltage-divider bias network establishes a nearly beta-independent base voltage.',
    },
  ],
  narration: {
    spoken_text: 'Notice how emitter feedback counteracts transistor beta spread.',
    teacher_notes: 'Highlight beta tolerance.',
  },
  discussion_turns: [
    {
      turn_id: 'turn_1',
      role: 'classmate_curious',
      speaker_name: 'Maya',
      message: 'Why does adding RE resist beta shifts?',
    },
  ],
  interaction_controls: [
    {
      control_id: 'ctrl_1',
      control_type: 'interrupt_tutor',
      label: 'Pause & ask teacher',
    },
  ],
  content: {
    kind: 'lecture_slide',
    subtitle: 'Operating-point stability against beta spread',
    summary_bullets: [
      'Fixed bias leaves IC directly proportional to beta.',
      'Emitter degeneration creates stabilizing negative DC feedback.',
    ],
    callout_blocks: [
      {
        id: 'callout_rule',
        label: 'Design Rule',
        body: 'Ensure stiff divider loading.',
        tone: 'key_insight',
        equation_latex: '\\beta R_E \\ge 10 R_2',
      },
    ],
    key_equations: [
      {
        id: 'eq_vb',
        label: 'Base Voltage',
        latex: 'V_B \\approx V_{CC} \\frac{R_2}{R_1 + R_2}',
        meaning: 'Holds when base loading is negligible.',
      },
    ],
  },
}

const WHITEBOARD_SCENE: ClassroomScene = {
  scene_id: 'scene_bjt_wb_02',
  schema_version: '1.0',
  scene_type: 'whiteboard_explanation',
  order_index: 1,
  title: 'Exact Thevenin Base Loop Walkthrough',
  learning_objective: 'Derive exact base current IB.',
  explanation: 'Reduce R1 and R2 before writing base-emitter KVL.',
  estimated_duration_seconds: 110,
  source_refs: [
    {
      document_id: '6eb24171-230f-40de-ad1d-5e4c975a077e',
      page_number: 14,
      section_id: 'sec_3_3',
      quote_snippet: 'IB = (Vth - VBE) / (Rth + (beta + 1) RE)',
    },
  ],
  narration: { spoken_text: 'Step one computes Vth and Rth.' },
  content: {
    kind: 'whiteboard_explanation',
    board_summary: 'Two-step Thevenin board derivation.',
    focus_cues: [
      {
        id: 'cue_1',
        step_number: 2,
        target_object_id: 'wb_eq_ib',
        cue_kind: 'laser',
        caption: 'Denominator reflects emitter resistor by beta + 1',
      },
    ],
    whiteboard_scene: {
      id: 'wb_scene_01',
      document_id: '6eb24171-230f-40de-ad1d-5e4c975a077e',
      curriculum_id: null,
      lesson_id: null,
      topic_id: null,
      title: 'Thevenin Reduction',
      subject: 'Analog Electronics',
      source_pages: [14],
      evidence_ids: [],
      provider: 'deterministic-board',
      model: 'grounded-scene-v1',
      scene_version: '1.0',
      reused_cached: false,
      frames: [
        {
          id: 'frame_1',
          step_number: 1,
          title: 'Compute Vth and Rth',
          explanation: 'Open-circuit divider output yields Vth.',
          events: [
            {
              event_type: 'add_object',
              object: {
                id: 'wb_box',
                type: 'rect',
                x: 40,
                y: 40,
                width: 240,
                height: 80,
                label: 'Base Divider',
              },
            },
          ],
          equation_refs: [],
          evidence_refs: [],
          duration_ms: 4000,
          checkpoint: null,
        },
        {
          id: 'frame_2',
          step_number: 2,
          title: 'Base-Emitter KVL',
          explanation: 'Solve for exact IB.',
          events: [
            {
              event_type: 'reveal_equation',
              object: {
                id: 'wb_eq_ib',
                type: 'equation',
                x: 60,
                y: 160,
                label: 'Base Current',
                latex: 'I_B = \\frac{V_{th} - V_{BE}}{R_{th} + (\\beta + 1)R_E}',
              },
            },
          ],
          equation_refs: ['eq_ib'],
          evidence_refs: [],
          duration_ms: 4500,
          checkpoint: null,
        },
      ],
    },
  },
}

const SIMULATION_SCENE: ClassroomScene = {
  scene_id: 'scene_bjt_sim_03',
  schema_version: '1.0',
  scene_type: 'interactive_simulation',
  order_index: 2,
  title: 'Interactive DC Load-Line Lab',
  learning_objective: 'Observe how R2 shifts VB and ICQ.',
  explanation: 'Tune circuit parameters safely in real time.',
  estimated_duration_seconds: 150,
  source_refs: [
    {
      document_id: '6eb24171-230f-40de-ad1d-5e4c975a077e',
      page_number: 16,
      section_id: 'sec_3_4',
      quote_snippet: 'VCE = VCC - IC (RC + RE)',
    },
  ],
  narration: { spoken_text: 'Move R2 to inspect Q-point movement.' },
  content: {
    kind: 'interactive_simulation',
    simulation_kind: 'circuit_operating_point',
    prediction_prompt: 'Does raising R2 increase or decrease VCEQ?',
    parameters: [
      { id: 'VCC', label: 'Supply VCC', unit: 'V', min_value: 6, max_value: 24, step: 0.5, default_value: 12 },
      { id: 'R1', label: 'Upper R1', unit: 'kOhm', min_value: 10, max_value: 100, step: 1, default_value: 39 },
      { id: 'R2', label: 'Lower R2', unit: 'kOhm', min_value: 2, max_value: 30, step: 0.5, default_value: 8.2 },
      { id: 'RC', label: 'Collector RC', unit: 'kOhm', min_value: 0.5, max_value: 5, step: 0.1, default_value: 2.2 },
      { id: 'RE', label: 'Emitter RE', unit: 'kOhm', min_value: 0.2, max_value: 3, step: 0.1, default_value: 1.0 },
    ],
    presets: [
      { id: 'preset_sat', label: 'Near-Saturation', values: { R2: 22 } },
    ],
    x_axis_label: 'VCE',
    y_axis_label: 'IC',
    x_unit: 'V',
    y_unit: 'mA',
    x_range: [0, 24],
    y_range: [0, 8],
    curves: [
      { id: 'load_line', label: 'DC Load Line', expression: 'max(0, (VCC - x) / (RC + RE))', color: 'pine' },
    ],
    metrics: [
      { id: 'vb', label: 'Base Voltage VB', expression: 'VCC * R2 / (R1 + R2)', unit: 'V', format_precision: 2 },
    ],
    insight_rules: ['Higher R2 raises VB and slides the operating point upward along the load line.'],
  },
}

const QUIZ_SCENE: ClassroomScene = {
  scene_id: 'scene_bjt_quiz_04',
  schema_version: '1.0',
  scene_type: 'quiz',
  order_index: 3,
  title: 'Quick Check: Beta Stability',
  learning_objective: 'Diagnose stiff divider behavior when beta doubles.',
  explanation: 'Verify conceptual mastery before continuing.',
  estimated_duration_seconds: 75,
  source_refs: [],
  narration: { spoken_text: 'Select the best prediction.' },
  content: {
    kind: 'quiz',
    question_id: 'q_bjt_check',
    question_type: 'single_choice',
    prompt: 'When beta * RE >= 10 * R2 and beta doubles, what happens to ICQ?',
    options: [
      { id: 'opt_a', text: 'ICQ doubles' },
      { id: 'opt_b', text: 'ICQ stays nearly constant' },
    ],
    correct_option_id: 'opt_b',
    hint: 'Check emitter feedback.',
    explanation: 'Emitter degeneration reduces base current to hold emitter current steady.',
    common_misconception: 'Unlike fixed bias, stiff dividers regulate VB.',
    classmate_reaction: {
      turn_id: 'turn_arjun',
      role: 'classmate_pragmatic',
      speaker_name: 'Arjun',
      message: 'That matches negative feedback across RE!',
    },
  },
}

describe('ClassroomSceneRenderer (Day 1 Vertical Slice)', () => {
  it('renders a lecture_slide scene with KaTeX, classmate discussion, source inspection, and controls', () => {
    const onInspect = vi.fn()
    const onControl = vi.fn()

    render(
      <ClassroomSceneRenderer
        scene={SLIDE_SCENE}
        onInspectPage={onInspect}
        onTriggerControl={onControl}
      />,
    )

    expect(screen.getByText('Lecture Slide')).toBeInTheDocument()
    expect(screen.getByText('Why Voltage-Divider Bias Stabilizes the Q-Point')).toBeInTheDocument()
    expect(screen.getByText(/Why does adding RE resist beta shifts/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /p\. 12/i }))
    expect(onInspect).toHaveBeenCalledWith(12, expect.objectContaining({ pageNumber: 12 }))

    fireEvent.click(screen.getByRole('button', { name: 'Pause & ask teacher' }))
    expect(onControl).toHaveBeenCalledTimes(1)

    fireEvent.click(screen.getByRole('button', { name: /Teacher Script/i }))
    expect(screen.getByText(/Notice how emitter feedback counteracts transistor beta spread/i)).toBeInTheDocument()
  })

  it('steps through progressive whiteboard_explanation frames and displays laser focus cues', () => {
    render(<ClassroomSceneRenderer scene={WHITEBOARD_SCENE} />)

    expect(screen.getByText('Board Step 1 of 2')).toBeInTheDocument()
    expect(screen.getByText('Compute Vth and Rth')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Next Step/i }))
    expect(screen.getByText('Board Step 2 of 2')).toBeInTheDocument()
    expect(screen.getByText(/Denominator reflects emitter resistor/)).toBeInTheDocument()
  })

  it('updates live computed metrics and SVG curves safely when simulation sliders or presets change', () => {
    render(<ClassroomSceneRenderer scene={SIMULATION_SCENE} />)

    // Default VB = 12 * 8.2 / (39 + 8.2) = 2.08 V
    expect(screen.getByTestId('sim-metric-vb')).toHaveTextContent('2.08')

    // Move R2 slider or click preset (R2 = 22 -> 12 * 22 / (39 + 22) = 4.33 V)
    fireEvent.click(screen.getByRole('button', { name: 'Near-Saturation' }))
    expect(screen.getByTestId('sim-metric-vb')).toHaveTextContent('4.33')

    // Direct slider change (R2 = 11 -> 12 * 11 / 50 = 2.64 V)
    const r2Slider = screen.getByLabelText('Lower R2')
    fireEvent.change(r2Slider, { target: { value: '11' } })
    expect(screen.getByTestId('sim-metric-vb')).toHaveTextContent('2.64')
  })

  it('grades inline quiz scene answers and shows classmate feedback without crashing', () => {
    const onQuizAnswered = vi.fn()
    render(<ClassroomSceneRenderer scene={QUIZ_SCENE} onQuizAnswered={onQuizAnswered} />)

    fireEvent.click(screen.getByRole('button', { name: /ICQ stays nearly constant/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Check Answer' }))

    expect(onQuizAnswered).toHaveBeenCalledWith({ questionId: 'q_bjt_check', isCorrect: true })
    expect(screen.getByText('Correct reasoning!')).toBeInTheDocument()
    expect(screen.getByText(/That matches negative feedback across RE!/)).toBeInTheDocument()
  })

  it('safely degrades without executing markup if an unsafe curve expression is encountered', () => {
    const unsafeSim: ClassroomScene = {
      ...SIMULATION_SCENE,
      scene_id: 'scene_unsafe_test',
      content: {
        ...(SIMULATION_SCENE.content as Extract<ClassroomScene['content'], { kind: 'interactive_simulation' }>),
        curves: [{ id: 'bad', label: 'Bad', expression: "alert(1); window.location='x'", color: 'terracotta' }],
      },
    }
    render(<ClassroomSceneRenderer scene={unsafeSim} />)
    expect(screen.getByText(/Mathematical curve safely blocked/i)).toBeInTheDocument()
  })
})
