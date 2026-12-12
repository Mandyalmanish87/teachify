import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ClassroomDeckStage } from './components/Scenes/ClassroomDeckStage'
import { ClassroomSceneRenderer } from './components/Scenes/ClassroomSceneRenderer'
import type {
  ClassroomDeckDetailResponse,
  ClassroomDeckScenesResponse,
} from './types/classroomRun'
import type { ClassroomScene } from './types/classroomScene'

const BJT_SIM_SCENE: ClassroomScene = {
  scene_id: 'scene_bjt_sim_day3',
  schema_version: '1.0',
  scene_type: 'interactive_simulation',
  order_index: 0,
  title: 'BJT Voltage-Divider Q-Point Explorer',
  learning_objective: 'Explore how R2 and beta move (VCEQ, ICQ) along the DC load line.',
  explanation: 'Adjust R2 and transistor beta using exact Thevenin equations.',
  estimated_duration_seconds: 120,
  prerequisite_concepts: ['Thevenin Equivalent', 'Base-Emitter KVL'],
  taught_concepts: ['Q-Point', 'DC Load Line'],
  grounding_note: 'Circuit topology & V1 parameters from PDF p. 17; VBE = 0.7 V assumption.',
  grounding_claims: [
    {
      claim: 'Problem V1 uses VCC = 18 V, R1 = 39 kOhm, R2 = 8.2 kOhm, RC = 3.3 kOhm, RE = 1 kOhm.',
      basis: 'source_explicit',
      source_pages: [17],
    },
    {
      claim: 'Silicon active forward-bias drop VBE = 0.7 V assumed constant across sweep.',
      basis: 'illustrative_assumption',
      source_pages: [1],
    },
  ],
  source_refs: [
    {
      document_id: 'doc_bjt',
      page_number: 17,
      section_id: null,
      quote_snippet: 'Problem V1: VCC = 18 V, R1 = 39 kOhm, R2 = 8.2 kOhm',
    },
  ],
  narration: { spoken_text: 'Watch the operating point marker track along the DC load line.' },
  content: {
    kind: 'interactive_simulation',
    simulation_kind: 'circuit_operating_point',
    prediction_prompt: 'Predict how doubling R2 moves Q along the load line.',
    parameters: [
      { id: 'VCC', label: 'Supply VCC', unit: 'V', min_value: 6, max_value: 24, step: 0.5, default_value: 18 },
      { id: 'R1', label: 'Upper Divider R1', unit: 'kOhm', min_value: 10, max_value: 82, step: 1, default_value: 39 },
      { id: 'R2', label: 'Lower Divider R2', unit: 'kOhm', min_value: 2, max_value: 33, step: 0.2, default_value: 8.2 },
      { id: 'RC', label: 'Collector RC', unit: 'kOhm', min_value: 0.5, max_value: 6.8, step: 0.1, default_value: 3.3 },
      { id: 'RE', label: 'Emitter RE', unit: 'kOhm', min_value: 0.2, max_value: 3.3, step: 0.1, default_value: 1 },
      { id: 'beta', label: 'Current Gain beta', unit: '', min_value: 40, max_value: 250, step: 10, default_value: 120 },
    ],
    presets: [
      {
        id: 'p_v1',
        label: 'Problem V1 (beta=120)',
        values: { VCC: 18, R1: 39, R2: 8.2, RC: 3.3, RE: 1, beta: 120 },
      },
      {
        id: 'p_sat',
        label: 'Near Saturation',
        values: { VCC: 18, R1: 39, R2: 22, RC: 3.3, RE: 1, beta: 120 },
      },
    ],
    x_axis_label: 'VCE',
    y_axis_label: 'IC',
    x_unit: 'V',
    y_unit: 'mA',
    x_range: [0, 24],
    y_range: [0, 8],
    curves: [
      {
        id: 'dc_load',
        label: 'DC Load Line',
        expression: 'max(0,(VCC-x)/(RC+RE))',
        color: 'pine',
      },
    ],
    metrics: [
      { id: 'm_vth', label: 'VTH', expression: 'VCC*R2/(R1+R2)', unit: 'V', format_precision: 2 },
      {
        id: 'm_icq',
        label: 'ICQ',
        expression: 'min(max(0,VCC-0.2)/(RC+RE),beta*max(0,(VCC*R2/(R1+R2)-0.7)/(R1*R2/(R1+R2)+(beta+1)*RE)))',
        unit: 'mA',
        format_precision: 2,
      },
      {
        id: 'm_vceq',
        label: 'VCEQ',
        expression: 'max(0.2,VCC-beta*max(0,(VCC*R2/(R1+R2)-0.7)/(R1*R2/(R1+R2)+(beta+1)*RE))*(RC+RE))',
        unit: 'V',
        format_precision: 2,
      },
    ],
    operating_point_expr: [
      'max(0.2,VCC-beta*max(0,(VCC*R2/(R1+R2)-0.7)/(R1*R2/(R1+R2)+(beta+1)*RE))*(RC+RE))',
      'min(max(0,VCC-0.2)/(RC+RE),beta*max(0,(VCC*R2/(R1+R2)-0.7)/(R1*R2/(R1+R2)+(beta+1)*RE)))',
    ],
    model_assumptions: [
      'Silicon active VBE = 0.7 V and VCE(sat) = 0.2 V.',
      'Capacitors act as DC open circuits.',
    ],
    insight_rules: ['Raising R2 pushes ICQ up and reduces VCEQ along the load line.'],
  },
}

const DISCUSSION_SCENE: ClassroomScene = {
  scene_id: 'scene_disc_day3',
  schema_version: '1.0',
  scene_type: 'discussion',
  order_index: 1,
  title: 'Approximate vs Exact Bias Check',
  learning_objective: 'Determine when base loading cannot be ignored.',
  explanation: 'Debate the stiffness rule.',
  estimated_duration_seconds: 90,
  source_refs: [
    {
      document_id: 'doc_bjt',
      page_number: 17,
      section_id: null,
      quote_snippet: 'Voltage divider base loading stiffness criterion',
    },
  ],
  narration: { spoken_text: 'Think before revealing.' },
  content: {
    kind: 'discussion',
    prompt_question: 'When can we safely skip calculating Rth?',
    participant_roles: [
      { id: 'p_teacher', role: 'teacher', display_name: 'Prof. Lin' },
      { id: 'p_aria', role: 'classmate_curious', display_name: 'Aria' },
    ],
    turns: [
      {
        turn_id: 't1',
        role: 'classmate_curious',
        speaker_name: 'Aria',
        message: 'Is VB = VCC*R2/(R1+R2) always close enough?',
      },
    ],
    hint_before_reveal: 'Compare R1 || R2 against (beta + 1) * RE.',
    resolution_summary: 'Require beta * RE >= 10 * R2 before using the unloaded approximation.',
  },
}

const PROJECT_SCENE: ClassroomScene = {
  scene_id: 'scene_proj_day3',
  schema_version: '1.0',
  scene_type: 'project_activity',
  order_index: 2,
  title: 'Amplifier Bias Design Challenge',
  learning_objective: 'Select stiff divider resistors.',
  explanation: 'Design a thermally stable bias stage.',
  estimated_duration_seconds: 150,
  source_refs: [
    {
      document_id: 'doc_bjt',
      page_number: 18,
      section_id: null,
      quote_snippet: 'Design a thermally stable BJT voltage-divider bias stage',
    },
  ],
  narration: { spoken_text: 'Follow each design milestone.' },
  content: {
    kind: 'project_activity',
    scenario_title: '2.2 mA Center-Biased Stage',
    brief: 'Design a voltage-divider bias network on an 18 V supply.',
    objectives: ['Maintain VCEQ within 7 V to 10 V'],
    constraints: ['Use standard E12 resistor values'],
    expected_output: 'Verified resistor table with Q-point check',
    milestones: [
      { id: 'm1', title: 'Select RC and RE', deliverable: 'Pick RC=3.3k and RE=1k' },
      { id: 'm2', title: 'Size Divider', deliverable: 'Compute R1 and R2' },
    ],
    evaluation_rubric: ['Active region safety margin verified'],
  },
}

describe('Day 3 Classroom UI Quality & Interactive BJT Simulation', () => {
  it('renders BJT simulation operating point, assumptions, grounding claims, and updates dynamically on R2 change', () => {
    const inspectMock = vi.fn()
    render(<ClassroomSceneRenderer scene={BJT_SIM_SCENE} onInspectPage={inspectMock} />)

    expect(screen.getByTestId('sim-operating-point')).toBeInTheDocument()
    expect(screen.getByTestId('sim-model-assumptions')).toHaveTextContent('VCE(sat) = 0.2 V')
    expect(screen.getByTestId('sim-metric-m_vth')).toHaveTextContent('3.13')
    expect(screen.getByTestId('sim-metric-m_icq')).toHaveTextContent('2.28')
    expect(screen.getByTestId('sim-metric-m_vceq')).toHaveTextContent('8.20')

    // Grounding panel shows both explicit and illustrative tags with clickable page ref
    const groundingPanel = screen.getByTestId('scene-grounding-panel')
    expect(groundingPanel).toHaveTextContent('Source-explicit')
    expect(groundingPanel).toHaveTextContent('Illustrative assumption')
    fireEvent.click(within(groundingPanel).getByRole('button', { name: 'p. 17' }))
    expect(inspectMock).toHaveBeenCalledWith(17, expect.objectContaining({ pageNumber: 17 }))

    // Change R2 slider to 22 kOhm -> pushes transistor into saturation clamp VCEQ = 0.20 V
    const r2Slider = screen.getByLabelText('Lower Divider R2')
    fireEvent.change(r2Slider, { target: { value: '22' } })
    expect(screen.getByTestId('sim-metric-m_vceq')).toHaveTextContent('0.20')
  })

  it('toggles hint/resolution in discussions and renders structured project objectives/rubric', () => {
    render(<ClassroomSceneRenderer scene={DISCUSSION_SCENE} />)
    expect(screen.queryByText(/Compare R1 \|\| R2/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Reveal Guided Hint/i }))
    expect(screen.getByText(/Compare R1 \|\| R2/)).toBeInTheDocument()

    expect(screen.queryByText(/beta \* RE >= 10 \* R2/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Reveal Resolution/i }))
    expect(screen.getByText(/beta \* RE >= 10 \* R2/)).toBeInTheDocument()

    render(<ClassroomSceneRenderer scene={PROJECT_SCENE} />)
    expect(screen.getByText('Objectives')).toBeInTheDocument()
    expect(screen.getByText('Design Constraints')).toBeInTheDocument()
    expect(screen.getByText('Evaluation Rubric')).toBeInTheDocument()
  })

  it('surfaces partial deck failed scenes banner and collapsible teacher preparation plan', () => {
    const deck: ClassroomDeckDetailResponse = {
      id: 'deck_1',
      document_id: 'doc_bjt',
      document_title: 'BJT_Biasing_Problems.pdf',
      title: 'BJT Class',
      description: 'Partial deck',
      subject: 'Analog Electronics',
      target_depth: 'balanced',
      status: 'partial',
      schema_version: '1.0',
      outline: [],
      teacher_plan: {
        subject: 'Analog Electronics',
        learning_objectives: ['Stabilize transistor Q-point'],
        prerequisites: ['KVL'],
        concept_dependencies: [],
        teaching_order: [],
        difficult_concepts: ['Emitter feedback'],
        likely_misconceptions: ['Assuming fixed IC regardless of saturation'],
        worked_examples_plan: [],
        required_diagrams: [],
        interactive_opportunities: [],
        assessment_objectives: [],
        source_limitations: ['Pages cover DC bias only.'],
      },
      total_scenes: 2,
      completed_scenes: 1,
      failed_scenes: 1,
      latest_run_id: 'run_1',
      created_at: '2026-01-01',
      updated_at: '2026-01-01',
    }
    const scenesPayload: ClassroomDeckScenesResponse = {
      deck_id: 'deck_1',
      document_id: 'doc_bjt',
      status: 'partial',
      schema_version: '1.0',
      total_scenes: 2,
      completed_scenes: 1,
      failed_scenes: 1,
      scenes: [BJT_SIM_SCENE],
      scene_records: [
        {
          id: 'r1',
          deck_id: 'deck_1',
          position: 0,
          scene_type: 'interactive_simulation',
          generation_status: 'completed',
          error_message: '',
          created_at: '2026-01-01',
          updated_at: '2026-01-01',
        },
        {
          id: 'r2',
          deck_id: 'deck_1',
          position: 1,
          scene_type: 'derivation',
          generation_status: 'failed',
          error_message: 'Model timeout after 1 retry',
          created_at: '2026-01-01',
          updated_at: '2026-01-01',
        },
      ],
    }

    render(<ClassroomDeckStage deck={deck} scenesPayload={scenesPayload} />)
    expect(screen.getByTestId('partial-deck-banner')).toHaveTextContent('Model timeout after 1 retry')

    expect(screen.queryByTestId('deck-teacher-plan')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Teacher Plan/i }))
    expect(screen.getByTestId('deck-teacher-plan')).toHaveTextContent('Stabilize transistor Q-point')
    expect(screen.getByTestId('deck-teacher-plan')).toHaveTextContent('Pages cover DC bias only.')
  })
})
