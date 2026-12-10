import type { SourceReference } from './lesson'
import type { VisualComponentSpec } from './visuals'

export type QuizQuestionType =
  | 'single_choice'
  | 'multiple_choice'
  | 'true_false'
  | 'short_answer'
  | 'numerical'
  | 'fill_blank'
  | 'conceptual_reasoning'
  | 'equation_interpretation'
  | 'sequence_ordering'

export type QuizPreset =
  | 'quick_5'
  | 'topic_10'
  | 'lesson_15'
  | 'comprehensive_20'
  | 'custom'

export type QuizScope = 'document' | 'curriculum' | 'lesson' | 'topic' | 'lecture'
export type QuizDifficulty = 'easy' | 'medium' | 'hard' | 'mixed'
export type QuestionDifficulty = 'easy' | 'medium' | 'hard'
export type QuizMode = 'practice' | 'assessment'
export type QuizStatus = 'generating' | 'ready' | 'partial' | 'failed'
export type AttemptStatus = 'in_progress' | 'submitted' | 'expired'
export type RetryFilter = 'all' | 'wrong_only' | 'flagged_only'
export type GradingMethod =
  | 'deterministic'
  | 'numerical_tolerance'
  | 'keyword_rubric'
  | 'ordering_exact'
  | 'ai_evaluated'
  | 'unanswered'
  | 'pending'

export interface QuizOption {
  id: string
  text: string
  latex?: string | null
}

export interface FillBlankSlot {
  blank_id: string
  label: string
  unit?: string | null
  placeholder?: string
}

export interface QuestionExplanation {
  summary: string
  reasoning_steps: string[]
  common_misconception: string
  key_takeaway: string
}

export interface QuizAnswerKey {
  correct_option_id?: string | null
  correct_option_ids: string[]
  correct_bool?: boolean | null
  expected_answer: string
  accepted_keywords: string[]
  min_keyword_matches: number
  expected_value?: number | null
  tolerance: number
  tolerance_type: 'absolute' | 'percent'
  expected_unit: string
  accepted_units: string[]
  blank_answers: Record<string, string[]>
  rubric_points: string[]
  correct_order_ids: string[]
}

export interface PublicQuizQuestionView {
  id: string
  quiz_id: string
  order_index: number
  question_type: QuizQuestionType
  difficulty: QuestionDifficulty
  points: number
  negative_points: number
  prompt: string
  prompt_latex?: string | null
  visual_component?: VisualComponentSpec | null
  topic_id?: string | null
  topic_title: string
  concept_ids: string[]
  equation_ids: string[]
  options: QuizOption[]
  blanks: FillBlankSlot[]
  hint: string
  source_refs: SourceReference[]
  lecture_id?: string | null
  lecture_segment_id?: string | null
}

export interface QuizGenerateRequest {
  document_id: string
  curriculum_id?: string | null
  lesson_id?: string | null
  lecture_id?: string | null
  topic_ids?: string[]
  scope?: QuizScope
  preset?: QuizPreset
  question_count?: number | null
  difficulty?: QuizDifficulty
  question_types?: QuizQuestionType[]
  mode?: QuizMode
  time_limit_seconds?: number | null
  negative_marking_enabled?: boolean
  negative_marking_fraction?: number
  randomize_question_order?: boolean
  randomize_option_order?: boolean
  focus_prompt?: string
  title?: string
  force_regenerate?: boolean
}

export interface StudentAnswerResponse {
  selected_option_id?: string | null
  selected_option_ids?: string[]
  selected_bool?: boolean | null
  text_answer?: string
  numeric_value?: number | null
  numeric_unit?: string
  blank_values?: Record<string, string>
  ordered_ids?: string[]
}

export interface SavedAnswerState {
  question_id: string
  response: StudentAnswerResponse
  flagged_for_review: boolean
  checked_in_practice: boolean
  has_answer: boolean
  time_spent_seconds: number
  answered_at?: string | null
  updated_at: string
  is_correct?: boolean | null
  is_partial: boolean
  earned_points?: number | null
  grading_method?: GradingMethod | null
  grading_feedback?: string | null
  answer_key?: QuizAnswerKey | null
  explanation?: QuestionExplanation | null
}

export interface QuizAttemptSummary {
  id: string
  quiz_id: string
  document_id: string
  mode: QuizMode
  status: AttemptStatus
  parent_attempt_id?: string | null
  retry_filter: RetryFilter
  question_ids: string[]
  time_limit_seconds?: number | null
  started_at: string
  expires_at?: string | null
  remaining_seconds?: number | null
  submitted_at?: string | null
  elapsed_seconds: number
  score?: number | null
  max_score: number
  accuracy_percent?: number | null
  correct_count: number
  partial_count: number
  wrong_count: number
  unanswered_count: number
  negative_deductions: number
  auto_submitted: boolean
  answered_count: number
  flagged_count: number
}

export interface QuizSummary {
  id: string
  document_id: string
  curriculum_id?: string | null
  lesson_id?: string | null
  lecture_id?: string | null
  topic_ids: string[]
  title: string
  description: string
  preset: QuizPreset
  scope: QuizScope
  difficulty: QuizDifficulty
  default_mode: QuizMode
  question_count: number
  total_points: number
  time_limit_seconds?: number | null
  negative_marking_enabled: boolean
  negative_marking_fraction: number
  randomize_question_order: boolean
  randomize_option_order: boolean
  question_types: QuizQuestionType[]
  focus_prompt: string
  status: QuizStatus
  provider: string
  model: string
  generation_note: string
  attempt_count: number
  latest_attempt?: QuizAttemptSummary | null
  best_accuracy_percent?: number | null
  created_at: string
  updated_at: string
}

export interface QuizDetailResponse {
  quiz: QuizSummary
  questions: PublicQuizQuestionView[]
  attempts: QuizAttemptSummary[]
}

export interface QuizAttemptDetailResponse {
  quiz: QuizSummary
  attempt: QuizAttemptSummary
  questions: PublicQuizQuestionView[]
  answers: SavedAnswerState[]
}

export interface TopicBreakdownItem {
  topic_id?: string | null
  topic_title: string
  question_count: number
  correct_count: number
  partial_count: number
  wrong_count: number
  unanswered_count: number
  earned_points: number
  max_points: number
  accuracy_percent: number
}

export interface DifficultyBreakdownItem {
  difficulty: QuestionDifficulty
  question_count: number
  correct_count: number
  earned_points: number
  max_points: number
  accuracy_percent: number
}

export interface QuizQuestionReviewItem {
  question: PublicQuizQuestionView
  student_answer: SavedAnswerState
  answer_key: QuizAnswerKey
  explanation: QuestionExplanation
}

export interface QuizResultSummary {
  quiz: QuizSummary
  attempt: QuizAttemptSummary
  topic_breakdown: TopicBreakdownItem[]
  difficulty_breakdown: DifficultyBreakdownItem[]
  weak_topics: string[]
  review_items: QuizQuestionReviewItem[]
}

export interface DocumentQuizAnalyticsResponse {
  document_id: string
  total_quizzes: number
  total_completed_attempts: number
  average_accuracy_percent?: number | null
  best_accuracy_percent?: number | null
  total_questions_answered: number
  recent_attempts: QuizAttemptSummary[]
  topic_mastery: TopicBreakdownItem[]
  difficulty_mastery: DifficultyBreakdownItem[]
  weak_topics: string[]
}
