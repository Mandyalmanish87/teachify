import type { PrerequisiteEdge } from './knowledge'

export type CurriculumDifficulty = 'beginner' | 'intermediate' | 'advanced'
export type CurriculumStatus = 'draft' | 'ready' | 'partially_completed' | 'failed'
export type CurriculumDepth = 'beginner_friendly' | 'standard' | 'detailed_mastery'
export type CurriculumFocus = 'balanced' | 'concept_first' | 'exam_oriented'
export type CurriculumLength = 'short' | 'standard' | 'long'

export interface CurriculumPreferences {
  depth: CurriculumDepth
  focus: CurriculumFocus
  lesson_length: CurriculumLength
  study_time_minutes?: number | null
}

export interface LessonCheckpoint {
  id: string
  question: string
  expected_learning_outcome: string
  topic_ids: string[]
  difficulty: CurriculumDifficulty
}

export interface CurriculumTeachingStrategy {
  approach: string
  rationale: string
}

export interface CurriculumLesson {
  id: string
  curriculum_id: string
  title: string
  short_description: string
  detailed_description: string
  order_index: number
  difficulty: CurriculumDifficulty
  estimated_minutes: number
  chapter_ids: string[]
  topic_ids: string[]
  concept_ids: string[]
  equation_ids: string[]
  learning_objectives: string[]
  prerequisites: PrerequisiteEdge[]
  source_pages: number[]
  checkpoints: LessonCheckpoint[]
  teaching_strategy: CurriculumTeachingStrategy
}

export interface Curriculum {
  id: string
  document_id: string
  title: string
  description: string
  subject: string
  learning_level: string | null
  total_lessons: number
  estimated_total_minutes: number
  learning_objectives: string[]
  sequence_rationale: string
  status: CurriculumStatus
  preferences: CurriculumPreferences
  lessons: CurriculumLesson[]
  planner_version: string
  knowledge_version: string
  provider: string
  model: string
  created_at: string
  updated_at: string
  reused_cached: boolean
}

export interface CurriculumGenerationStatus {
  job_id: string
  document_id: string
  status: 'not_started' | 'processing' | 'ready' | 'partially_completed' | 'failed'
  stage: string
  message: string
  completed_steps: number
  total_steps: number
  curriculum_id: string | null
  planner_version: string
  provider: string
  active_model: string
  fallback_used: boolean
  resumed_from_partial: boolean
  error_code: string
  error_detail: string
  updated_at: string
}
