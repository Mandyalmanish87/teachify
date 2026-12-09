export interface SourceReference {
  document_id: string
  page_number: number
  section_id: string | null
  quote_snippet: string
  evidence_id?: string | null
  paragraph_index?: number | null
  start_offset?: number | null
  end_offset?: number | null
}

export interface LearningObjective {
  id: string
  description: string
  bloom_level: 'remember' | 'understand' | 'apply' | 'analyze' | 'evaluate' | 'create'
  source_refs: SourceReference[]
}

export interface TeachingStrategy {
  approach: string
  rationale: string
  pacing_minutes: number
  adaptation_notes: string
}

export interface KeyConcept {
  term: string
  source_definition: string
  teacher_explanation: string
  source_refs: SourceReference[]
}

export interface Equation {
  label: string
  latex: string
  meaning: string
  source_refs: SourceReference[]
}

export interface VisualSuggestion {
  visual_type:
    | 'diagram'
    | 'graph'
    | 'equation_derivation'
    | 'timeline'
    | 'comparison_table'
    | 'code_trace'
  title: string
  description: string
  key_elements: string[]
  source_refs: SourceReference[]
}

export interface Example {
  title: string
  walkthrough: string
  is_supplementary_ai_example: boolean
  source_refs: SourceReference[]
}

export interface QuizQuestion {
  id: string
  question_type: 'conceptual' | 'multiple_choice' | 'short_answer'
  prompt: string
  options: string[]
  expected_answer: string
  hint: string
  explanation: string
  source_refs: SourceReference[]
}

export interface LessonTopic {
  id: string
  order_index: number
  title: string
  summary: string
  supplementary_guidance: string
  subtopics: string[]
  prerequisites: string[]
  estimated_minutes: number
  teaching_strategy: TeachingStrategy
  learning_objectives: LearningObjective[]
  key_concepts: KeyConcept[]
  equations: Equation[]
  visual_suggestions: VisualSuggestion[]
  examples: Example[]
  quiz_questions: QuizQuestion[]
  source_refs: SourceReference[]
}

export interface LessonPreferences {
  learning_goal: string
  target_level: 'beginner' | 'intermediate' | 'advanced' | 'auto'
  pacing: 'concise' | 'balanced' | 'deep_dive'
  focus_notes: string
}

export interface LessonGenerateRequest {
  document_id: string
  learning_preferences?: Partial<LessonPreferences>
  selected_section_id?: string | null
  force_regenerate?: boolean
}

export interface GenerationMetadata {
  provider: string
  model: string
  latency_ms: number
  context_strategy: 'full_document' | 'section_focused' | 'keyword_and_outline_sampled'
  pages_used: number[]
  context_truncated: boolean
  selected_section_id: string | null
  input_tokens: number | null
  output_tokens: number | null
  reused_cached: boolean
  fallback_used?: boolean
  staged_generation?: boolean
}

export type LessonDocumentType =
  | 'textbook'
  | 'research_paper'
  | 'programming_guide'
  | 'presentation'
  | 'manual'
  | 'lecture_notes'
  | 'other'

export interface LessonSummary {
  lesson_id: string
  document_id: string
  document_title: string
  document_type: LessonDocumentType
  subject: string
  overview: string
  topic_count: number
  selected_section_id: string | null
  provider: string
  model: string
  created_at: string
}

export interface LessonPlan {
  lesson_id: string
  document_id: string
  document_title: string
  document_type: LessonDocumentType
  subject: string
  overview: string
  teaching_sequence_rationale: string
  topics: LessonTopic[]
  source_refs: SourceReference[]
  generation_metadata: GenerationMetadata
  created_at: string
}

export interface LessonGenerationStatus {
  job_id: string | null
  document_id: string
  status: 'idle' | 'running' | 'partial_failed' | 'completed' | 'failed'
  stage:
    | 'idle'
    | 'building_context'
    | 'generating_outline'
    | 'generating_topics'
    | 'validating_citations'
    | 'saving'
    | 'completed'
    | 'failed'
  message: string
  total_topics: number
  completed_topics: number
  current_topic_title: string
  active_model: string
  resumed_from_partial: boolean
  error_code: string
  error_detail: string
  lesson_id: string | null
  updated_at: string
}

export interface LessonErrorInfo {
  code: string
  title: string
  message: string
  guidance: string
}
