import type {
  LessonHistoryRecord,
  LessonNoteRecord,
  SavedLessonRecord,
  SavedLessonSort,
} from '../types/studyRecords'
import { API_BASE, parseJsonOrThrow } from './client'

export async function saveLessonBookmark(payload: {
  lesson_id: string
  document_id?: string | null
}): Promise<SavedLessonRecord> {
  const response = await fetch(`${API_BASE}/api/saved-lessons`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return parseJsonOrThrow<SavedLessonRecord>(
    response,
    'Failed to save lesson bookmark.',
  )
}

export async function listSavedLessons(params?: {
  search?: string
  sort?: SavedLessonSort
  document_id?: string
}): Promise<SavedLessonRecord[]> {
  const qs = new URLSearchParams()
  if (params?.search) qs.set('search', params.search)
  if (params?.sort) qs.set('sort', params.sort)
  if (params?.document_id) qs.set('document_id', params.document_id)
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  const response = await fetch(`${API_BASE}/api/saved-lessons${suffix}`)
  return parseJsonOrThrow<SavedLessonRecord[]>(
    response,
    'Failed to load saved lessons.',
  )
}

export async function removeSavedLesson(
  savedId: string,
): Promise<{ deleted: boolean; id: string }> {
  const response = await fetch(
    `${API_BASE}/api/saved-lessons/${encodeURIComponent(savedId)}`,
    { method: 'DELETE' },
  )
  return parseJsonOrThrow<{ deleted: boolean; id: string }>(
    response,
    'Failed to remove saved lesson.',
  )
}

export async function createLessonNote(
  lessonId: string,
  payload: { title: string; body: string; topic_id?: string | null },
): Promise<LessonNoteRecord> {
  const response = await fetch(
    `${API_BASE}/api/lessons/${encodeURIComponent(lessonId)}/notes`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<LessonNoteRecord>(
    response,
    'Failed to create lesson note.',
  )
}

export async function listLessonNotes(
  lessonId: string,
  search = '',
): Promise<LessonNoteRecord[]> {
  const qs = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : ''
  const response = await fetch(
    `${API_BASE}/api/lessons/${encodeURIComponent(lessonId)}/notes${qs}`,
  )
  return parseJsonOrThrow<LessonNoteRecord[]>(
    response,
    'Failed to load notes for this lesson.',
  )
}

export async function listAllNotes(params?: {
  search?: string
  lesson_id?: string
  document_id?: string
}): Promise<LessonNoteRecord[]> {
  const qs = new URLSearchParams()
  if (params?.search) qs.set('search', params.search)
  if (params?.lesson_id) qs.set('lesson_id', params.lesson_id)
  if (params?.document_id) qs.set('document_id', params.document_id)
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  const response = await fetch(`${API_BASE}/api/notes${suffix}`)
  return parseJsonOrThrow<LessonNoteRecord[]>(response, 'Failed to load study notes.')
}

export async function updateLessonNote(
  noteId: string,
  payload: { title?: string; body?: string; topic_id?: string | null },
): Promise<LessonNoteRecord> {
  const response = await fetch(
    `${API_BASE}/api/notes/${encodeURIComponent(noteId)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<LessonNoteRecord>(
    response,
    'Failed to save note changes.',
  )
}

export async function deleteLessonNote(
  noteId: string,
): Promise<{ deleted: boolean; id: string }> {
  const response = await fetch(
    `${API_BASE}/api/notes/${encodeURIComponent(noteId)}`,
    { method: 'DELETE' },
  )
  return parseJsonOrThrow<{ deleted: boolean; id: string }>(
    response,
    'Failed to delete lesson note.',
  )
}

export async function listLessonHistory(params?: {
  document_id?: string
  limit?: number
}): Promise<LessonHistoryRecord[]> {
  const qs = new URLSearchParams()
  if (params?.document_id) qs.set('document_id', params.document_id)
  if (params?.limit) qs.set('limit', String(params.limit))
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  const response = await fetch(`${API_BASE}/api/lesson-history${suffix}`)
  return parseJsonOrThrow<LessonHistoryRecord[]>(
    response,
    'Failed to load lesson history.',
  )
}

export async function recordLessonHistory(payload: {
  lesson_id: string
  document_id?: string | null
  topic_id?: string | null
  topic_title?: string
  sub_tab?: string
}): Promise<LessonHistoryRecord> {
  const response = await fetch(`${API_BASE}/api/lesson-history`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return parseJsonOrThrow<LessonHistoryRecord>(
    response,
    'Failed to update lesson history.',
  )
}

export async function clearLessonHistory(
  documentId?: string,
): Promise<{ cleared: boolean; deleted_count: number }> {
  const suffix = documentId
    ? `?document_id=${encodeURIComponent(documentId)}`
    : ''
  const response = await fetch(`${API_BASE}/api/lesson-history${suffix}`, {
    method: 'DELETE',
  })
  return parseJsonOrThrow<{ cleared: boolean; deleted_count: number }>(
    response,
    'Failed to clear lesson history.',
  )
}
