import type {
  ConversationDetail,
  ConversationSummary,
  ConversationTurnResponse,
} from '../types/conversation'
import type { LectureContextSnapshot } from '../types/lecture'
import type { TeachingMode } from '../types/qa'
import type { WhiteboardContextSnapshot } from '../types/whiteboard'
import { API_BASE, parseJsonOrThrow } from './client'

export async function listDocumentConversations(
  documentId: string,
): Promise<{ supported: boolean; conversations: ConversationSummary[] }> {
  try {
    const response = await fetch(
      `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/conversations`,
    )
    if (!response || response.status === 404) {
      return { supported: false, conversations: [] }
    }
    const list = await parseJsonOrThrow<ConversationSummary[]>(
      response,
      'Failed to load conversations.',
    )
    return { supported: true, conversations: list }
  } catch {
    return { supported: false, conversations: [] }
  }
}

export async function createConversation(payload: {
  document_id: string
  curriculum_id?: string | null
  lesson_id?: string | null
  topic_id?: string | null
  title?: string
  teaching_mode?: TeachingMode
}): Promise<ConversationDetail> {
  const response = await fetch(`${API_BASE}/api/conversations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return parseJsonOrThrow<ConversationDetail>(
    response,
    'Failed to create tutoring conversation.',
  )
}

export async function getConversation(
  conversationId: string,
): Promise<ConversationDetail> {
  const response = await fetch(
    `${API_BASE}/api/conversations/${encodeURIComponent(conversationId)}`,
  )
  return parseJsonOrThrow<ConversationDetail>(
    response,
    'Failed to load conversation history.',
  )
}

export async function sendConversationMessage(
  conversationId: string,
  payload: {
    content: string
    teaching_mode?: TeachingMode
    lesson_id?: string | null
    topic_id?: string | null
    client_request_id?: string
    whiteboard_context?: WhiteboardContextSnapshot | null
    lecture_context?: LectureContextSnapshot | null
  },
  signal?: AbortSignal,
): Promise<ConversationTurnResponse> {
  const response = await fetch(
    `${API_BASE}/api/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    },
  )
  return parseJsonOrThrow<ConversationTurnResponse>(
    response,
    'Failed to get AI tutor reply.',
  )
}

export async function updateConversation(
  conversationId: string,
  payload: {
    title?: string
    teaching_mode?: TeachingMode
    status?: 'active' | 'archived'
  },
): Promise<ConversationSummary> {
  const response = await fetch(
    `${API_BASE}/api/conversations/${encodeURIComponent(conversationId)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<ConversationSummary>(
    response,
    'Failed to update conversation.',
  )
}

export async function deleteConversation(conversationId: string): Promise<void> {
  const response = await fetch(
    `${API_BASE}/api/conversations/${encodeURIComponent(conversationId)}`,
    { method: 'DELETE' },
  )
  await parseJsonOrThrow<{ conversation_id: string; deleted: boolean }>(
    response,
    'Failed to delete conversation.',
  )
}

export async function regenerateConversationResponse(
  conversationId: string,
  teachingMode?: TeachingMode,
  signal?: AbortSignal,
): Promise<ConversationTurnResponse> {
  const response = await fetch(
    `${API_BASE}/api/conversations/${encodeURIComponent(conversationId)}/regenerate`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ teaching_mode: teachingMode ?? null }),
      signal,
    },
  )
  return parseJsonOrThrow<ConversationTurnResponse>(
    response,
    'Failed to regenerate AI tutor response.',
  )
}
