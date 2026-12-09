import { listDocuments } from './documents'
import { listDocumentLessons } from './lessons'
import type { DocumentWithLessonCount } from '../types/dashboard'
import type { LessonSummary } from '../types/lesson'

export interface WorkspaceSnapshot {
  documents: DocumentWithLessonCount[]
  allLessons: LessonSummary[]
}

/**
 * Load all persisted documents and their associated lessons using existing endpoints.
 */
export async function fetchWorkspaceSnapshot(): Promise<WorkspaceSnapshot> {
  const docs = await listDocuments()
  const lessonLists = await Promise.all(
    docs.map((doc) => listDocumentLessons(doc.document_id).catch(() => [] as LessonSummary[])),
  )

  const documentsWithLessons: DocumentWithLessonCount[] = docs.map((doc, idx) => ({
    ...doc,
    lessons: lessonLists[idx] ?? [],
  }))

  const allLessons = lessonLists
    .flat()
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))

  return {
    documents: documentsWithLessons,
    allLessons,
  }
}
