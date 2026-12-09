import type { KnowledgeVariable } from './knowledge'
import type { SourceReference } from './lesson'
import type { EvidenceCitation } from './qa'
import type { VisualComponentSpec } from './visuals'

export type LectureStatus =
  | 'pending'
  | 'generating'
  | 'partially_completed'
  | 'completed'
  | 'failed'

export type LectureSegmentType =
  | 'introduction'
  | 'explanation'
  | 'definition'
  | 'equation'
  | 'derivation'
  | 'worked_example'
  | 'visual_demonstration'
  | 'comparison'
  | 'checkpoint'
  | 'summary'
  | 'transition'

export type LectureGroundingStatus =
  | 'directly_supported'
  | 'derived'
  | 'supplementary'
  | 'insufficient_source'

export type LectureCheckpointPromptType =
  | 'recall'
  | 'conceptual'
  | 'reasoning'
  | 'predict_result'
  | 'equation_interpretation'

export interface LectureDerivationStep {
  step_number: number
  title: string
  latex: string | null
  explanation: string
  transformation_or_assumption: string
  source_refs: SourceReference[]
}

export interface LectureEquationBlock {
  equation_id: string | null
  number: string
  label: string
  latex: string
  assumptions: string[]
  variables: KnowledgeVariable[]
  interpretation: string
  source_refs: SourceReference[]
}

export interface LectureWorkedExample {
  title: string
  problem_statement: string
  is_illustrative: boolean
  solution_steps: string[]
  final_result: string
  takeaway: string
  source_refs: SourceReference[]
}

export interface LectureVisualDemonstration {
  visual_id: string
  visual_type: string
  title: string
  what_to_observe: string
  key_points: string[]
  whiteboard_scene_id: string | null
  visual_spec: VisualComponentSpec | null
  source_refs: SourceReference[]
}

export interface LectureCheckpointData {
  checkpoint_id: string
  prompt_type: LectureCheckpointPromptType
  question: string
  choices: string[]
  expected_answer: string
  explanation: string
  hint: string
  source_refs: SourceReference[]
}

export interface LectureSegment {
  id: string
  section_id: string
  lecture_id: string
  order_index: number
  segment_type: LectureSegmentType
  heading: string
  body: string
  key_points: string[]
  common_misunderstandings: string[]
  derivation_steps: LectureDerivationStep[]
  equations: LectureEquationBlock[]
  worked_example: LectureWorkedExample | null
  visual_demonstration: LectureVisualDemonstration | null
  checkpoint: LectureCheckpointData | null
  grounding_status: LectureGroundingStatus
  grounding_note: string
  estimated_duration_seconds: number
  source_refs: SourceReference[]
  evidence_excerpts: EvidenceCitation[]
  related_concept_ids: string[]
  related_equation_ids: string[]
  visual_id: string | null
}

export interface LectureSection {
  id: string
  lecture_id: string
  order_index: number
  title: string
  description: string
  learning_objective_refs: string[]
  estimated_duration_seconds: number
  source_refs: SourceReference[]
  segments: LectureSegment[]
}

export interface LectureProgress {
  lecture_id: string
  current_section_id: string | null
  current_segment_id: string | null
  completed_segment_ids: string[]
  is_completed: boolean
  started_at: string
  last_accessed_at: string
}

export interface LectureGenerationMetadata {
  provider: string
  model: string
  planner_version: string
  completed_sections: number
  total_sections: number
  fallback_used: boolean
  resumed_from_partial: boolean
  reused_cached: boolean
  error_code: string
  error_detail: string
  latency_ms: number
}

export interface LectureSummary {
  id: string
  document_id: string
  curriculum_id: string | null
  lesson_id: string | null
  topic_id: string | null
  topic_title: string
  title: string
  description: string
  subject: string
  version_number: number
  is_active: boolean
  estimated_duration_minutes: number
  estimated_duration_seconds: number
  status: LectureStatus
  section_count: number
  segment_count: number
  completed_sections: number
  total_sections: number
  completed_segment_count: number
  is_progress_completed: boolean
  current_segment_id: string | null
  error_code: string
  error_detail: string
  created_at: string
  updated_at: string
}

export interface Lecture {
  id: string
  document_id: string
  document_title: string
  curriculum_id: string | null
  lesson_id: string | null
  topic_id: string | null
  topic_title: string
  title: string
  description: string
  subject: string
  version_number: number
  is_active: boolean
  learning_objectives: string[]
  prerequisites: string[]
  estimated_duration_minutes: number
  estimated_duration_seconds: number
  status: LectureStatus
  generation_metadata: LectureGenerationMetadata
  key_takeaways: string[]
  suggested_follow_ups: string[]
  sections: LectureSection[]
  progress: LectureProgress | null
  created_at: string
  updated_at: string
}

export interface LectureGenerateRequest {
  document_id: string
  curriculum_id?: string | null
  lesson_id?: string | null
  topic_id?: string | null
  topic_title?: string
  focus_prompt?: string
  resume?: boolean
  force_regenerate?: boolean
}

export interface LectureProgressUpdateRequest {
  current_section_id?: string | null
  current_segment_id?: string | null
  completed_segment_id?: string | null
  completed_segment_ids?: string[] | null
  mark_segment_complete?: boolean | null
  is_completed?: boolean | null
}

export interface LectureGenerationStatusResponse {
  lecture_id: string
  document_id: string
  status: LectureStatus
  completed_sections: number
  total_sections: number
  error_code: string
  error_detail: string
  provider: string
  model: string
  updated_at: string
}

export interface LectureContextSnapshot {
  lecture_id: string
  lecture_title: string
  topic_title: string
  section_id: string
  section_title: string
  segment_id: string
  segment_heading: string
  segment_type: string
  segment_excerpt: string
  previous_section_title: string
  previous_segment_heading: string
  equations: string[]
  visual_id: string | null
  visual_title: string
  source_pages: number[]
}
