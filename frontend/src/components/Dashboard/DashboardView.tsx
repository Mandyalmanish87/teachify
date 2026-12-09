import { useMemo } from 'react'
import type {
  ActivityEvent,
  DocumentWithLessonCount,
  LearningOverviewStats,
} from '../../types/dashboard'
import type { LessonSummary } from '../../types/lesson'
import { ContinueLearningSection } from './ContinueLearningSection'
import { LearningOverview } from './LearningOverview'
import { MyDocumentsSection } from './MyDocumentsSection'
import { QuickActions } from './QuickActions'
import { RecentActivitySection } from './RecentActivitySection'
import { WelcomeHero } from './WelcomeHero'

interface DashboardViewProps {
  documents: DocumentWithLessonCount[]
  allLessons: LessonSummary[]
  activityEvents: ActivityEvent[]
  loading: boolean
  error: string
  searchQuery: string
  onRetry: () => void
  onStartLearning: () => void
  onUploadPdf: () => void
  onExploreDocuments: () => void
  onViewAllLessons: () => void
  onOpenDocument: (documentId: string) => void
  onOpenDocumentLessons: (documentId: string) => void
  onContinueLesson: (documentId: string, lessonId: string) => void
  onOpenActivity: (event: ActivityEvent) => void
}

export function DashboardView({
  documents,
  allLessons,
  activityEvents,
  loading,
  error,
  searchQuery,
  onRetry,
  onStartLearning,
  onUploadPdf,
  onExploreDocuments,
  onViewAllLessons,
  onOpenDocument,
  onOpenDocumentLessons,
  onContinueLesson,
  onOpenActivity,
}: DashboardViewProps) {
  const stats: LearningOverviewStats = useMemo(
    () => ({
      totalDocuments: documents.length,
      generatedLessons: allLessons.length,
      availableTopics: allLessons.reduce((sum, item) => sum + item.topic_count, 0),
    }),
    [documents.length, allLessons],
  )

  const filteredDocuments = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    if (!q) return documents
    return documents.filter((doc) =>
      `${doc.metadata.title} ${doc.filename} ${doc.metadata.subject} ${doc.metadata.author}`
        .toLowerCase()
        .includes(q),
    )
  }, [documents, searchQuery])

  const filteredLessons = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    if (!q) return allLessons
    return allLessons.filter((lesson) =>
      `${lesson.subject} ${lesson.document_title} ${lesson.overview} ${lesson.document_type}`
        .toLowerCase()
        .includes(q),
    )
  }, [allLessons, searchQuery])

  return (
    <div className="space-y-6">
      <WelcomeHero
        hasDocuments={documents.length > 0}
        hasLessons={allLessons.length > 0}
        latestLessonTitle={allLessons[0]?.subject}
        latestDocumentTitle={documents[0]?.metadata.title || documents[0]?.filename}
        onStartLearning={onStartLearning}
      />

      <LearningOverview stats={stats} loading={loading} />

      <QuickActions
        hasDocuments={documents.length > 0}
        hasLessons={allLessons.length > 0}
        onUploadPdf={onUploadPdf}
        onExploreDocuments={onExploreDocuments}
        onContinueLearning={onStartLearning}
      />

      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
        <div className="min-w-0 space-y-6">
          <MyDocumentsSection
            documents={filteredDocuments}
            totalCount={documents.length}
            loading={loading}
            error={error}
            searchQuery={searchQuery}
            onRetry={onRetry}
            onUploadPdf={onUploadPdf}
            onViewAll={onExploreDocuments}
            onOpenDocument={onOpenDocument}
            onOpenDocumentLessons={onOpenDocumentLessons}
          />

          <ContinueLearningSection
            lessons={filteredLessons}
            totalCount={allLessons.length}
            loading={loading}
            error={error}
            searchQuery={searchQuery}
            onRetry={onRetry}
            onViewAll={onViewAllLessons}
            onContinueLesson={onContinueLesson}
          />
        </div>

        <div className="min-w-0">
          <RecentActivitySection
            events={activityEvents}
            loading={loading}
            onOpenEvent={onOpenActivity}
          />
        </div>
      </div>
    </div>
  )
}
