import type { LectureContextSnapshot } from './lecture'
import type { SourceReference } from './lesson'
import type { WhiteboardContextSnapshot } from './whiteboard'

export interface ConversationTurn {
  role: 'user' | 'assistant'
  content: string
}

export interface GroundedConcept {
  term: string
  definition_from_pdf: string
  explanation: string
  source_refs: SourceReference[]
}

export interface GroundedEquation {
  label: string
  latex: string
  meaning: string
  source_refs: SourceReference[]
}

export interface GroundedExample {
  title: string
  summary: string
  is_from_pdf: boolean
  source_refs: SourceReference[]
}

export interface RetrievalDiagnostics {
  total_pages: number
  text_pages_searched: number
  ocr_needed_pages_skipped: number[]
  empty_pages_skipped: number[]
  pages_retrieved: number[]
  matched_keywords: string[]
  context_chars: number
  truncated: boolean
  has_relevant_matches: boolean
  retrieved_evidence?: RetrievedEvidenceSummary[]
  knowledge_matches?: string[]
  retrieval_strategy?: string
}

export type GroundingStatus = 'grounded' | 'partially_grounded' | 'insufficient_source'
export type EvidenceStatus =
  | 'strong_support'
  | 'partial_support'
  | 'supplementary'
  | 'insufficient_source'
export type ClaimSupportType =
  | 'direct_pdf'
  | 'inferred_from_pdf'
  | 'supplementary'
  | 'insufficient_source'
export type TeachingMode = 'explain_simply' | 'step_by_step' | 'deep_dive' | 'exam_prep'

export interface EvidenceCitation {
  evidence_id: string
  document_id: string
  page_number: number
  paragraph_index: number
  section_id: string | null
  start_offset: number
  end_offset: number
  excerpt: string
}

export interface GroundedClaim {
  claim_id: string
  claim_text: string
  support_type: ClaimSupportType
  evidence_status: EvidenceStatus
  evidence_ids: string[]
  citations: EvidenceCitation[]
  supplementary_note: string
  warning: string
}

export interface RetrievedEvidenceSummary {
  evidence_id: string
  page_number: number
  paragraph_index: number
  section_id: string | null
  start_offset: number
  end_offset: number
  excerpt: string
  score: number
  score_reasons: string[]
}

export interface CitationInspectionTarget {
  pageNumber: number
  evidenceId?: string | null
  paragraphIndex?: number | null
  startOffset?: number | null
  endOffset?: number | null
  excerpt?: string | null
  claimText?: string | null
  sectionTitle?: string | null
  supportType?: ClaimSupportType | null
  citations?: EvidenceCitation[]
}

export interface GroundedAnswerRequest {
  document_id: string
  question: string
  lesson_id?: string | null
  topic_id?: string | null
  teaching_mode?: TeachingMode
  page_constraints?: number[] | null
  conversation_history?: ConversationTurn[]
  whiteboard_context?: WhiteboardContextSnapshot | null
  lecture_context?: LectureContextSnapshot | null
}

export interface GroundedAnswerResponse {
  document_id: string
  document_title: string
  question: string
  grounding_status: GroundingStatus
  evidence_status?: EvidenceStatus
  evidence_status_explanation?: string
  teaching_mode?: TeachingMode
  main_explanation: string
  claims?: GroundedClaim[]
  steps?: string[]
  supplementary_explanation: string
  document_evidence_summary: string
  key_concepts: GroundedConcept[]
  equations: GroundedEquation[]
  examples: GroundedExample[]
  key_takeaways?: string[]
  check_question?: string
  follow_up_resolution?: string
  source_refs: SourceReference[]
  follow_up_suggestions: string[]
  retrieval: RetrievalDiagnostics
  provider: string
  model: string
  latency_ms: number
  fallback_used: boolean
  input_tokens: number | null
  output_tokens: number | null
}

export interface AIProviderStatus {
  provider: string
  primary_model: string
  fallback_models: string[]
  configured: boolean
  available: boolean
  status_message: string
  timeout_seconds: number
  cooling_down_models: string[]
}
