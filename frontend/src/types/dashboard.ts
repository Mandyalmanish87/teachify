import type { DocumentSummary } from './document'
import type { LessonSummary } from './lesson'

export type AppView = 'explore' | 'classroom' | 'library'

export type ComposerMode = 'topic' | 'document'

export type SubjectShortcut =
  | 'Mathematics'
  | 'Physics'
  | 'Chemistry'
  | 'Biology'
  | 'Computer Science'

export interface DocumentWithLessonCount extends DocumentSummary {
  lessons: LessonSummary[]
}

export interface WhiteboardStep {
  id: string
  kind: 'overview' | 'concept' | 'equation' | 'example' | 'visual' | 'checkpoint'
  label: string
  title: string
  topicId: string
  topicTitle: string
}
