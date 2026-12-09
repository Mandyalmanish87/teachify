export type StructuralSourceType = 'toc' | 'typography' | 'ai_inferred' | 'mixed'

export type UnderstandingStatusType =
  | 'not_started'
  | 'queued'
  | 'processing'
  | 'completed'
  | 'partially_completed'
  | 'failed'

export interface KnowledgeVariable {
  symbol: string
  name: string
  meaning: string
  unit: string | null
}

export interface KnowledgeEquation {
  id: string
  name: string
  latex: string
  description: string
  variables: KnowledgeVariable[]
  topic_id: string
  source_pages: number[]
}

export interface KnowledgeConcept {
  id: string
  name: string
  definition: string
  explanation: string
  topic_id: string
  source_pages: number[]
  importance: 'foundational' | 'core' | 'supporting'
}

export interface PrerequisiteEdge {
  source_topic_id: string
  prerequisite_topic_id: string
  relationship_reason: string
  confidence: number
}

export interface KnowledgeTopic {
  id: string
  title: string
  description: string
  chapter_id: string
  start_page: number
  end_page: number
  order_index: number
  source_type: StructuralSourceType
  source_pages: number[]
  learning_objectives: string[]
  worked_examples: string[]
  key_concepts: KnowledgeConcept[]
  equations: KnowledgeEquation[]
  prerequisites: PrerequisiteEdge[]
}

export interface KnowledgeChapter {
  id: string
  title: string
  description: string
  order_index: number
  start_page: number
  end_page: number
  source_type: StructuralSourceType
  source_section_id: string | null
  topics: KnowledgeTopic[]
}

export interface DocumentOverview {
  document_id: string
  title: string
  subject: string
  document_type: string
  short_description: string
  learning_level: string | null
  language: string | null
  total_pages: number
  chapter_count: number
  topic_count: number
  concept_count: number
  equation_count: number
  dependency_count: number
  structural_authority: StructuralSourceType
  understanding_status: UnderstandingStatusType
  understanding_version: string
  extractor_version: string
  generated_at: string
  provider: string
  model: string
}

export interface DocumentKnowledgeResponse {
  overview: DocumentOverview
  chapters: KnowledgeChapter[]
  prerequisites: PrerequisiteEdge[]
  reused_cached: boolean
}

export interface KnowledgeGraphNode {
  topic_id: string
  title: string
  chapter_id: string
  chapter_title: string
  order_index: number
  start_page: number
  end_page: number
  source_type: StructuralSourceType
  concept_count: number
  equation_count: number
}

export interface KnowledgeGraphResponse {
  document_id: string
  nodes: KnowledgeGraphNode[]
  edges: PrerequisiteEdge[]
  is_dag: boolean
  topological_order: string[]
}

export interface UnderstandingJobStatus {
  job_id: string
  document_id: string
  status: UnderstandingStatusType
  stage: string
  message: string
  completed_batches: number
  total_batches: number
  current_batch_label: string
  understanding_version: string
  provider: string
  active_model: string
  fallback_used: boolean
  resumed_from_partial: boolean
  needs_reprocessing: boolean
  error_code: string
  error_detail: string
  updated_at: string
}
