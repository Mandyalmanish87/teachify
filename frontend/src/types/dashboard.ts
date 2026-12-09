import type { DocumentSummary } from './document'
import type { LessonSummary } from './lesson'

export type NavSection = 'dashboard' | 'documents' | 'studio' | 'lessons' | 'settings'

export interface DocumentWithLessonCount extends DocumentSummary {
  lessons: LessonSummary[]
}

export interface ActivityEvent {
  id: string
  kind: 'document_added' | 'lesson_generated' | 'lesson_opened'
  title: string
  subtitle: string
  timestamp: string
  documentId: string
  lessonId?: string
}

export interface LearningOverviewStats {
  totalDocuments: number
  generatedLessons: number
  availableTopics: number
}
