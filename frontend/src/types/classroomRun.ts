import type { ClassroomScene, ClassroomSceneType } from './classroomScene'

export type ClassroomRunStatus =
  | 'queued'
  | 'analyzing'
  | 'outlining'
  | 'awaiting_outline_confirmation'
  | 'generating'
  | 'paused'
  | 'completed'
  | 'failed'
  | 'cancelled'

export type ClassroomDeckStatus =
  | 'draft'
  | 'outlining'
  | 'awaiting_outline_confirmation'
  | 'generating'
  | 'paused'
  | 'completed'
  | 'partial'
  | 'failed'
  | 'cancelled'

export type ClassroomTargetDepth = 'intuitive' | 'balanced' | 'rigorous' | 'exam_prep'

export interface ClassroomOutlineItem {
  outline_id: string
  position: number
  title: string
  scene_type: ClassroomSceneType
  learning_objective: string
  key_concepts: string[]
  source_pages: number[]
  estimated_duration_seconds: number
  teacher_guidance: string
}

export interface TeacherPreparationPlan {
  subject: string
  learning_objectives: string[]
  prerequisites: string[]
  concept_dependencies: string[]
  teaching_order: string[]
  difficult_concepts: string[]
  likely_misconceptions: string[]
  worked_examples_plan: string[]
  required_diagrams: string[]
  interactive_opportunities: string[]
  assessment_objectives: string[]
  source_limitations: string[]
}

export interface ClassroomRunPreferences {
  learning_goal: string
  target_depth: ClassroomTargetDepth
  include_simulations: boolean
  include_discussions: boolean
  max_scenes: number
  teacher_plan?: TeacherPreparationPlan | null
}

export interface ClassroomRunCreateRequest {
  document_id: string
  title?: string
  learning_goal?: string
  target_depth?: ClassroomTargetDepth
  include_simulations?: boolean
  include_discussions?: boolean
  max_scenes?: number
  idempotency_key?: string | null
}

export interface OutlineConfirmRequest {
  title?: string | null
  description?: string | null
  outline: ClassroomOutlineItem[]
}

export interface ClassroomRunResponse {
  id: string
  deck_id: string
  document_id: string
  document_title: string
  deck_title: string
  status: ClassroomRunStatus
  current_stage: string
  resume_stage: string
  progress: number
  total_scenes: number
  completed_scenes: number
  failed_scenes: number
  outline: ClassroomOutlineItem[]
  preferences: ClassroomRunPreferences
  teacher_plan?: TeacherPreparationPlan | null
  error_code: string
  error_message: string
  retry_count: number
  resumable: boolean
  deduplicated: boolean
  created_at: string
  updated_at: string
  completed_at: string | null
}

export interface ClassroomRunEvent {
  id: string
  run_id: string
  sequence_number: number
  event_type: string
  payload: Record<string, unknown>
  created_at: string
}

export interface ClassroomRunEventsResponse {
  run_id: string
  status: ClassroomRunStatus
  last_sequence_number: number
  events: ClassroomRunEvent[]
}

export interface ClassroomSceneRecordMeta {
  id: string
  deck_id: string
  position: number
  scene_type: ClassroomSceneType
  generation_status: 'pending' | 'completed' | 'failed'
  error_message: string
  created_at: string
  updated_at: string
}

export interface ClassroomDeckDetailResponse {
  id: string
  document_id: string
  document_title: string
  title: string
  description: string
  subject: string
  target_depth: ClassroomTargetDepth
  status: ClassroomDeckStatus
  schema_version: string
  outline: ClassroomOutlineItem[]
  teacher_plan?: TeacherPreparationPlan | null
  total_scenes: number
  completed_scenes: number
  failed_scenes: number
  latest_run_id: string | null
  created_at: string
  updated_at: string
}

export interface ClassroomDeckScenesResponse {
  deck_id: string
  document_id: string
  status: ClassroomDeckStatus
  schema_version: string
  total_scenes: number
  completed_scenes: number
  failed_scenes: number
  scenes: ClassroomScene[]
  scene_records: ClassroomSceneRecordMeta[]
}
