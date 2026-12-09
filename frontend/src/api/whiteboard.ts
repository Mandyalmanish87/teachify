import { API_BASE, parseJsonOrThrow } from './client'
import type { VisualComponentType } from '../types/visuals'
import type { WhiteboardSceneSequence } from '../types/whiteboard'

export async function generateWhiteboardScene(
  payload: {
    document_id: string
    curriculum_id?: string | null
    lesson_id?: string | null
    topic_id?: string | null
    focus_prompt?: string
    visual_type?: VisualComponentType | 'auto' | null
    force_regenerate?: boolean
  },
  options?: { signal?: AbortSignal },
): Promise<WhiteboardSceneSequence> {
  const response = await fetch(`${API_BASE}/api/whiteboard/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal: options?.signal,
  })
  return parseJsonOrThrow<WhiteboardSceneSequence>(
    response,
    'Failed to generate whiteboard visual sequence.',
  )
}

export async function listDocumentWhiteboardScenes(
  documentId: string,
  params?: { lessonId?: string | null; topicId?: string | null },
): Promise<WhiteboardSceneSequence[]> {
  const qs = new URLSearchParams()
  if (params?.lessonId) qs.set('lesson_id', params.lessonId)
  if (params?.topicId) qs.set('topic_id', params.topicId)
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/whiteboard${suffix}`,
  )
  return parseJsonOrThrow<WhiteboardSceneSequence[]>(
    response,
    'Failed to load whiteboard visual sequences.',
  )
}
