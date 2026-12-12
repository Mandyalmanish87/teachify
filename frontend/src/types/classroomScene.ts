import type { SourceReference } from './lesson'
import type { QuizOption } from './quiz'
import type { VisualComponentSpec } from './visuals'
import type { WhiteboardSceneSequence } from './whiteboard'

export const CLASSROOM_SCENE_SCHEMA_VERSION = '1.0' as const

export type ClassroomSceneType =
  | 'lecture_slide'
  | 'whiteboard_explanation'
  | 'derivation'
  | 'diagram'
  | 'interactive_simulation'
  | 'worked_example'
  | 'discussion'
  | 'quiz'
  | 'project_activity'

export type ClassroomParticipantRole =
  | 'teacher'
  | 'classmate_curious'
  | 'classmate_pragmatic'
  | 'classmate_skeptic'

export type InteractionControlType =
  | 'interrupt_tutor'
  | 'ask_question'
  | 're_explain_simpler'
  | 'step_whiteboard'
  | 'run_simulation'
  | 'submit_quiz'
  | 'inspect_source'

export interface NarrationBeat {
  beat_id: string
  order_index: number
  spoken_text: string
  focus_target_id?: string | null
  estimated_duration_ms: number
}

export interface NarrationScriptSpec {
  spoken_text: string
  teacher_notes?: string
  misconception_watch?: string[]
  beats?: NarrationBeat[]
  audio_asset_id?: string | null
}

export interface ClassroomParticipant {
  id: string
  role: ClassroomParticipantRole
  display_name: string
  voice_hint?: string
}

export interface DiscussionTurn {
  turn_id: string
  role: ClassroomParticipantRole
  speaker_name: string
  message: string
  target_element_id?: string | null
}

export interface InteractionControl {
  control_id: string
  control_type: InteractionControlType
  label: string
  enabled?: boolean
}

export interface SlideCalloutBlock {
  id: string
  label: string
  body: string
  tone?: 'note' | 'definition' | 'pitfall' | 'key_insight'
  equation_latex?: string | null
}

export interface SceneEquationBlock {
  id: string
  label: string
  latex: string
  meaning?: string
}

export interface SlideSceneContent {
  kind: 'lecture_slide'
  subtitle?: string
  summary_bullets: string[]
  callout_blocks?: SlideCalloutBlock[]
  key_equations?: SceneEquationBlock[]
  visual_component?: VisualComponentSpec | null
}

export interface SpotlightFocusCue {
  id: string
  step_number: number
  target_object_id: string
  cue_kind?: 'spotlight' | 'laser' | 'highlight'
  caption?: string
}

export interface WhiteboardExplanationContent {
  kind: 'whiteboard_explanation'
  board_summary?: string
  whiteboard_scene: WhiteboardSceneSequence
  focus_cues?: SpotlightFocusCue[]
}

export interface DerivationStepBlock {
  step_number: number
  id: string
  title: string
  latex: string
  justification: string
  source_refs?: SourceReference[]
}

export interface DerivationSceneContent {
  kind: 'derivation'
  goal_statement: string
  steps: DerivationStepBlock[]
}

export interface DiagramSceneContent {
  kind: 'diagram'
  visual_component: VisualComponentSpec
  inspection_callouts?: string[]
}

export interface SimulationParameter {
  id: string
  label: string
  unit?: string
  min_value: number
  max_value: number
  step: number
  default_value: number
}

export interface SimulationPreset {
  id: string
  label: string
  description?: string
  values: Record<string, number>
}

export interface SimulationCurveSpec {
  id: string
  label: string
  expression: string
  color?: 'pine' | 'terracotta' | 'amber' | 'slate' | 'ink'
  dashed?: boolean
}

export interface SimulationMetricSpec {
  id: string
  label: string
  expression: string
  unit?: string
  format_precision?: number
}

export interface InteractiveSimulationContent {
  kind: 'interactive_simulation'
  simulation_kind:
    | 'parametric_curve'
    | 'circuit_operating_point'
    | 'step_response'
    | 'harmonic_wave'
  prediction_prompt: string
  parameters: SimulationParameter[]
  presets?: SimulationPreset[]
  x_axis_label: string
  y_axis_label: string
  x_unit?: string
  y_unit?: string
  x_range: [number, number]
  y_range: [number, number]
  curves: SimulationCurveSpec[]
  metrics?: SimulationMetricSpec[]
  insight_rules?: string[]
  model_assumptions?: string[]
  operating_point_expr?: [string, string] | null
  diagram_visual?: VisualComponentSpec | null
}

export interface WorkedExampleStep {
  step_number: number
  title: string
  explanation: string
  equation_latex?: string | null
}

export interface WorkedExampleSceneContent {
  kind: 'worked_example'
  problem_statement: string
  approach?: string
  given_values?: string[]
  solution_steps: WorkedExampleStep[]
  final_answer: string
  common_mistakes?: string[]
}

export interface DiscussionSceneContent {
  kind: 'discussion'
  prompt_question: string
  participant_roles: ClassroomParticipant[]
  turns: DiscussionTurn[]
  student_prompt_hint?: string
  hint_before_reveal?: string
  resolution_summary?: string
}

export interface QuizSceneContent {
  kind: 'quiz'
  question_id: string
  question_type: 'single_choice' | 'multiple_choice' | 'true_false' | 'numerical' | 'short_answer'
  prompt: string
  prompt_latex?: string | null
  options: QuizOption[]
  correct_option_id?: string | null
  correct_option_ids?: string[]
  expected_value?: number | null
  tolerance?: number | null
  hint?: string
  explanation: string
  common_misconception?: string
  classmate_reaction?: DiscussionTurn | null
}

export interface ProjectMilestoneItem {
  id: string
  title: string
  deliverable: string
  guidance?: string
}

export interface ProjectActivitySceneContent {
  kind: 'project_activity'
  scenario_title: string
  brief: string
  objectives?: string[]
  constraints?: string[]
  expected_output?: string
  milestones: ProjectMilestoneItem[]
  evaluation_rubric?: string[]
}

export interface SceneGroundingClaim {
  claim: string
  basis: 'source_explicit' | 'domain_background' | 'illustrative_assumption'
  source_pages: number[]
  evidence_id?: string | null
}

export type ClassroomSceneContent =
  | SlideSceneContent
  | WhiteboardExplanationContent
  | DerivationSceneContent
  | DiagramSceneContent
  | InteractiveSimulationContent
  | WorkedExampleSceneContent
  | DiscussionSceneContent
  | QuizSceneContent
  | ProjectActivitySceneContent

export interface ClassroomScene {
  scene_id: string
  schema_version: '1.0'
  scene_type: ClassroomSceneType
  order_index: number
  title: string
  learning_objective: string
  explanation: string
  estimated_duration_seconds: number
  prerequisite_concepts?: string[]
  taught_concepts?: string[]
  grounding_note?: string
  grounding_claims?: SceneGroundingClaim[]
  source_refs: SourceReference[]
  related_topic_ids?: string[]
  related_concept_ids?: string[]
  related_equation_ids?: string[]
  narration: NarrationScriptSpec
  discussion_turns?: DiscussionTurn[]
  interaction_controls?: InteractionControl[]
  content: ClassroomSceneContent
}

export interface ClassroomDeck {
  deck_id: string
  schema_version: '1.0'
  document_id: string
  curriculum_id?: string | null
  lesson_id?: string | null
  title: string
  subject?: string
  target_depth?: 'intuitive' | 'balanced' | 'rigorous' | 'exam_prep'
  participants?: ClassroomParticipant[]
  scenes: ClassroomScene[]
  generation_status?: 'draft' | 'outlined' | 'ready'
  created_at?: string
  updated_at?: string
}
