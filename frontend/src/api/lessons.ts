import type {
  LessonGenerateRequest,
  LessonGenerationStatus,
  LessonPlan,
  LessonSummary,
} from '../types/lesson'
import { API_BASE, parseJsonOrThrow } from './client'

export async function generateLesson(payload: LessonGenerateRequest): Promise<LessonPlan> {
  const response = await fetch(`${API_BASE}/api/lessons/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return parseJsonOrThrow<LessonPlan>(response, 'Failed to generate learning path.')
}

export async function getLesson(lessonId: string): Promise<LessonPlan> {
  const response = await fetch(`${API_BASE}/api/lessons/${encodeURIComponent(lessonId)}`)
  return parseJsonOrThrow<LessonPlan>(response, 'Failed to load lesson plan.')
}

export async function listDocumentLessons(documentId: string): Promise<LessonSummary[]> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/lessons`,
  )
  return parseJsonOrThrow<LessonSummary[]>(response, 'Failed to load saved learning paths.')
}

export async function getLessonGenerationStatus(
  documentId: string,
): Promise<LessonGenerationStatus> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/lesson-status`,
  )
  return parseJsonOrThrow<LessonGenerationStatus>(
    response,
    'Failed to check lesson generation status.',
  )
}
