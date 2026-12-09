import type {
  Lecture,
  LectureGenerateRequest,
  LectureGenerationStatusResponse,
  LectureProgress,
  LectureProgressUpdateRequest,
  LectureSection,
  LectureSegment,
  LectureSummary,
} from '../types/lecture'
import { API_BASE, parseJsonOrThrow } from './client'

export async function generateLecture(
  payload: LectureGenerateRequest,
  signal?: AbortSignal,
): Promise<Lecture> {
  const response = await fetch(`${API_BASE}/api/lectures/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })
  return parseJsonOrThrow<Lecture>(response, 'Failed to generate structured lecture.')
}

export async function listDocumentLectures(
  documentId: string,
): Promise<LectureSummary[]> {
  try {
    const response = await fetch(
      `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/lectures`,
    )
    if (!response || response.status === 404) return []
    return await parseJsonOrThrow<LectureSummary[]>(
      response,
      'Failed to load saved lectures.',
    )
  } catch {
    return []
  }
}

export async function getLecture(lectureId: string): Promise<Lecture> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}`,
  )
  return parseJsonOrThrow<Lecture>(response, 'Failed to load lecture details.')
}

export async function getLectureStatus(
  lectureId: string,
): Promise<LectureGenerationStatusResponse | null> {
  try {
    const response = await fetch(
      `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/status`,
    )
    if (!response || response.status === 404) return null
    return await parseJsonOrThrow<LectureGenerationStatusResponse>(
      response,
      'Failed to check lecture status.',
    )
  } catch {
    return null
  }
}

export async function listLectureSections(
  lectureId: string,
): Promise<LectureSection[]> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/sections`,
  )
  return parseJsonOrThrow<LectureSection[]>(response, 'Failed to load lecture sections.')
}

export async function listLectureSegments(
  lectureId: string,
): Promise<LectureSegment[]> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/segments`,
  )
  return parseJsonOrThrow<LectureSegment[]>(response, 'Failed to load lecture segments.')
}

export async function updateLectureProgress(
  lectureId: string,
  payload: LectureProgressUpdateRequest,
): Promise<LectureProgress> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/progress`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<LectureProgress>(response, 'Failed to update lecture progress.')
}

export async function regenerateLecture(
  lectureId: string,
  options?: { focus_prompt?: string | null; replace_version?: boolean },
): Promise<Lecture> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/regenerate`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        focus_prompt: options?.focus_prompt ?? null,
        replace_version: options?.replace_version ?? false,
      }),
    },
  )
  return parseJsonOrThrow<Lecture>(response, 'Failed to regenerate lecture.')
}
