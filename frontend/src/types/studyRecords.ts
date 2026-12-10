export type LessonSourceType = 'lesson_plan' | 'curriculum_lesson'
export type SavedLessonSort = 'newest' | 'oldest' | 'title'
export type LibraryTab = 'documents' | 'saved' | 'notes' | 'history'

export interface SavedLessonRecord {
  id: string
  document_id: string
  lesson_id: string
  lesson_source: LessonSourceType
  curriculum_id?: string | null
  lesson_title: string
  document_title: string
  subject: string
  topic_count: number
  saved_at: string
  already_saved?: boolean
}

export interface LessonNoteRecord {
  id: string
  document_id: string
  lesson_id: string
  lesson_source: LessonSourceType
  lesson_title: string
  document_title: string
  topic_id?: string | null
  title: string
  body: string
  created_at: string
  updated_at: string
}

export interface LessonHistoryRecord {
  id: string
  document_id: string
  lesson_id: string
  lesson_source: LessonSourceType
  curriculum_id?: string | null
  lesson_title: string
  document_title: string
  subject: string
  topic_id?: string | null
  topic_title: string
  sub_tab: string
  open_count: number
  first_accessed_at: string
  last_accessed_at: string
}
