import type {
  Curriculum,
  CurriculumGenerationStatus,
  CurriculumPreferences,
} from '../types/curriculum'
import { API_BASE, parseJsonOrThrow } from './client'

export async function getDocumentCurriculumStatus(
  documentId: string,
): Promise<CurriculumGenerationStatus | null> {
  try {
    const response = await fetch(
      `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/curriculum-status`,
    )
    if (!response || response.status === 404) return null
    return await parseJsonOrThrow<CurriculumGenerationStatus>(
      response,
      'Failed to load curriculum status.',
    )
  } catch {
    return null
  }
}

export async function getDocumentCurriculum(
  documentId: string,
): Promise<Curriculum | null> {
  try {
    const response = await fetch(
      `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/curriculum`,
    )
    if (!response || response.status === 404) return null
    return await parseJsonOrThrow<Curriculum>(
      response,
      'Failed to load curriculum.',
    )
  } catch (err) {
    if (err instanceof Error && err.message.includes('not found')) {
      return null
    }
    throw err
  }
}

export async function generateDocumentCurriculum(
  documentId: string,
  options?: {
    preferences?: Partial<CurriculumPreferences>
    force?: boolean
    resume?: boolean
  },
): Promise<Curriculum> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/curriculum`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        preferences: options?.preferences
          ? {
              depth: options.preferences.depth ?? 'standard',
              focus: options.preferences.focus ?? 'balanced',
              lesson_length: options.preferences.lesson_length ?? 'standard',
              study_time_minutes: options.preferences.study_time_minutes ?? null,
            }
          : null,
        force: options?.force ?? false,
        resume: options?.resume ?? true,
      }),
    },
  )
  return parseJsonOrThrow<Curriculum>(
    response,
    'Curriculum generation failed.',
  )
}

export async function regenerateCurriculum(
  curriculumId: string,
  preferences?: CurriculumPreferences,
): Promise<Curriculum> {
  const response = await fetch(
    `${API_BASE}/api/curricula/${encodeURIComponent(curriculumId)}/regenerate`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(preferences ?? null),
    },
  )
  return parseJsonOrThrow<Curriculum>(
    response,
    'Failed to regenerate curriculum.',
  )
}
