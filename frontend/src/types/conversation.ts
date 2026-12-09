import type { SourceReference } from './lesson'
import type {
  EvidenceStatus,
  GroundedClaim,
  GroundedConcept,
  GroundedEquation,
  GroundedExample,
  GroundingStatus,
  RetrievalDiagnostics,
  TeachingMode,
} from './qa'

export type ConversationStatus = 'active' | 'archived'

export interface TutorStructuredMessage {
  grounding_status: GroundingStatus
  evidence_status?: EvidenceStatus
  evidence_status_explanation?: string
  teaching_mode: TeachingMode
  main_explanation: string
  claims?: GroundedClaim[]
  steps: string[]
  supplementary_explanation: string
  document_evidence_summary: string
  key_concepts: GroundedConcept[]
  equations: GroundedEquation[]
  examples: GroundedExample[]
  key_takeaways: string[]
  check_question: string
  follow_up_resolution: string
  follow_up_suggestions: string[]
  retrieval: RetrievalDiagnostics | null
  provider: string
  model: string
  latency_ms: number
  fallback_used: boolean
}

export interface ConversationMessage {
  id: string
  conversation_id: string
  role: 'user' | 'assistant'
  content: string
  teaching_mode: TeachingMode
  structured_response: TutorStructuredMessage | null
  citations: SourceReference[]
  sequence_number: number
  created_at: string
}

export interface ConversationSummary {
  id: string
  document_id: string
  curriculum_id: string | null
  lesson_id: string | null
  topic_id: string | null
  title: string
  teaching_mode: TeachingMode
  status: ConversationStatus
  message_count: number
  last_message_preview: string
  created_at: string
  updated_at: string
}

export interface ConversationDetail extends ConversationSummary {
  messages: ConversationMessage[]
}

export interface ConversationTurnResponse {
  conversation: ConversationSummary
  user_message: ConversationMessage
  assistant_message: ConversationMessage
  reused_duplicate: boolean
}
