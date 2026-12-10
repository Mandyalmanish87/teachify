import {
  AlertCircle,
  ArrowRight,
  Bookmark,
  BookOpen,
  Clock,
  FileText,
  History,
  Presentation,
  RefreshCw,
} from 'lucide-react'
import type { ComposerMode, DocumentWithLessonCount } from '../../types/dashboard'
import type { DocumentDetail } from '../../types/document'
import type { LessonSummary } from '../../types/lesson'
import type { LessonHistoryRecord, SavedLessonRecord } from '../../types/studyRecords'
import { formatBytes, formatShortDate } from '../../utils/format'
import { QuestionComposer } from './QuestionComposer'

interface HomeViewProps {
  documents: DocumentWithLessonCount[]
  allLessons: LessonSummary[]
  savedLessons?: SavedLessonRecord[]
  lessonHistory?: LessonHistoryRecord[]
  selectedDocId: string
  loading: boolean
  error: string
  uploading: boolean
  uploadProgress?: number | null
  maxUploadMb?: number
  uploadError: string
  lastUploaded?: DocumentDetail | null
  onRetry: () => void
  onSelectDocId: (documentId: string) => void
  onStartLearning: (params: {
    question: string
    mode: ComposerMode
    documentId: string | null
  }) => void
  onUploadPdf: (file: File) => Promise<DocumentDetail | null>
  onDismissUploadSuccess: () => void
  onOpenLessonInClassroom: (documentId: string, lessonId: string, subTab?: string) => void
  onOpenDocumentInClassroom: (documentId: string) => void
  onOpenLibrary: (tab?: 'documents' | 'saved' | 'notes' | 'history') => void
}

export function HomeView({
  documents,
  allLessons,
  savedLessons = [],
  lessonHistory = [],
  selectedDocId,
  loading,
  error,
  uploading,
  uploadProgress = null,
  maxUploadMb = 30,
  uploadError,
  lastUploaded = null,
  onRetry,
  onSelectDocId,
  onStartLearning,
  onUploadPdf,
  onDismissUploadSuccess,
  onOpenLessonInClassroom,
  onOpenDocumentInClassroom,
  onOpenLibrary,
}: HomeViewProps) {
  return (
    <div className="space-y-14 pb-8">
      <section className="pt-8 text-center sm:pt-12">
        <p className="m-0 font-mono text-[11px] tracking-[0.16em] text-[#b85d38] uppercase">
          Any PDF · Any subject · Your personal AI classroom
        </p>

        <h1 className="mx-auto mt-3.5 mb-4 max-w-3xl font-serif text-4xl leading-[1.08] font-medium tracking-[-0.03em] text-[#1f241d] sm:text-5xl md:text-[54px]">
          Turn any PDF or question{' '}
          <em className="font-serif font-medium text-[#b85d38]">
            into an interactive lesson.
          </em>
        </h1>

        <p className="mx-auto mt-0 mb-8 max-w-2xl text-sm leading-relaxed text-[#5c6155] sm:text-base">
          Ask what you want to grasp or bring your textbook, lecture slides, or notes. Your
          AI teacher breaks down concepts step by step on a structured whiteboard grounded in
          source page references.
        </p>

        <QuestionComposer
          documents={documents}
          selectedDocId={selectedDocId}
          uploading={uploading}
          uploadProgress={uploadProgress}
          maxUploadMb={maxUploadMb}
          uploadError={uploadError}
          lastUploaded={lastUploaded}
          onSelectDocId={onSelectDocId}
          onStartLearning={onStartLearning}
          onUploadPdf={onUploadPdf}
          onOpenUploadedDocument={onOpenDocumentInClassroom}
          onDismissUploadSuccess={onDismissUploadSuccess}
        />
      </section>

      {error && (
        <div
          role="alert"
          className="mx-auto flex max-w-[960px] flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e3c3be] bg-[#fbefed] px-4 py-3 text-xs text-[#8f2e24]"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-white px-3 py-1.5 font-medium text-[#7c231a] hover:bg-[#f7dedb]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      )}

      <section className="mx-auto max-w-[1120px] space-y-10 border-t border-[#e5dfd2] pt-10">
        {(lessonHistory.length > 0 || savedLessons.length > 0) && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-end justify-between gap-2">
              <div>
                <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#7a7e72] uppercase">
                  RECENT ACTIVITY & BOOKMARKS
                </p>
                <h2 className="mt-1 mb-0 font-serif text-2xl font-medium text-[#1f241d]">
                  Recently viewed
                </h2>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {savedLessons.length > 0 && (
                  <button
                    type="button"
                    onClick={() => onOpenLibrary('saved')}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#dfd9cc] bg-[#fcfbf7] px-3.5 py-1.5 font-mono text-[11px] text-[#4d5247] hover:border-[#2d3b31]/40 hover:text-[#1f241d]"
                  >
                    <Bookmark className="h-3 w-3 text-[#b85d38]" />
                    <span>Saved Lessons ({savedLessons.length})</span>
                  </button>
                )}
                {lessonHistory.length > 0 && (
                  <button
                    type="button"
                    onClick={() => onOpenLibrary('history')}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#dfd9cc] bg-[#fcfbf7] px-3.5 py-1.5 font-mono text-[11px] text-[#4d5247] hover:border-[#2d3b31]/40 hover:text-[#1f241d]"
                  >
                    <History className="h-3 w-3 text-[#355c37]" />
                    <span>View History ({lessonHistory.length})</span>
                  </button>
                )}
              </div>
            </div>

            {lessonHistory.length > 0 && (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
                {lessonHistory.slice(0, 3).map((item) => (
                  <article
                    key={item.id}
                    className="flex items-center justify-between gap-3 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] px-4 py-3.5 transition-colors hover:border-[#c8bfad]"
                  >
                    <div className="min-w-0">
                      <span className="inline-flex items-center gap-1 font-mono text-[10px] text-[#787c70]">
                        <Clock className="h-3 w-3" />
                        {formatShortDate(item.last_accessed_at)} · {item.open_count}{' '}
                        {item.open_count === 1 ? 'visit' : 'visits'}
                      </span>
                      <h3 className="mt-0.5 truncate font-serif text-base font-medium text-[#1f241d]">
                        {item.lesson_title}
                      </h3>
                      <p className="m-0 truncate text-[11px] text-[#5c6155]">
                        {item.document_title}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        onOpenLessonInClassroom(item.document_id, item.lesson_id, item.sub_tab)
                      }
                      className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-xl bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
                    >
                      <span>Resume</span>
                      <ArrowRight className="h-3 w-3" />
                    </button>
                  </article>
                ))}
              </div>
            )}
          </div>
        )}

        <div>
          <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
            <div>
              <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#7a7e72] uppercase">
                SAVED CLASSROOMS
              </p>
              <h2 className="mt-1 mb-0 font-serif text-2xl font-medium text-[#1f241d]">
                Continue learning
              </h2>
            </div>
            {allLessons.length > 0 && (
              <button
                type="button"
                onClick={() => onOpenLibrary('documents')}
                className="cursor-pointer rounded-full border border-[#dfd9cc] bg-[#fcfbf7] px-3.5 py-1.5 font-mono text-[11px] text-[#4d5247] hover:border-[#2d3b31]/40 hover:text-[#1f241d]"
              >
                All study materials ({documents.length})
              </button>
            )}
          </div>

          {loading ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {[0, 1, 2].map((idx) => (
                <div
                  key={idx}
                  className="h-40 animate-pulse rounded-2xl border border-[#e5dfd2] bg-[#fcfbf7]"
                />
              ))}
            </div>
          ) : allLessons.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7]/80 p-8 text-center">
              <Presentation className="mx-auto h-6 w-6 text-[#9c998d]" />
              <p className="mt-2.5 mb-1 text-sm font-medium text-[#2d3129]">
                No whiteboard lessons saved yet
              </p>
              <p className="m-0 text-xs text-[#696d61]">
                Ask a question above or choose an uploaded PDF to generate your first structured
                teaching path.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {allLessons.slice(0, 6).map((lesson) => (
                <article
                  key={lesson.lesson_id}
                  className="flex flex-col justify-between rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 transition-colors hover:border-[#c8bfad]"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] text-[#787c70]">
                      <span className="rounded bg-[#f1ece0] px-2 py-0.5 text-[#8a4d2c] uppercase">
                        {lesson.document_type.replace(/_/g, ' ')}
                      </span>
                      <span>
                        {lesson.topic_count} {lesson.topic_count === 1 ? 'topic' : 'topics'}
                      </span>
                      <span>·</span>
                      <span>{formatShortDate(lesson.created_at)}</span>
                    </div>

                    <h3 className="mt-2.5 mb-1.5 line-clamp-2 font-serif text-lg font-medium text-[#1f241d]">
                      {lesson.subject}
                    </h3>

                    <p className="m-0 line-clamp-2 text-xs leading-relaxed text-[#5c6155]">
                      {lesson.overview}
                    </p>
                  </div>

                  <div className="mt-4 flex items-center justify-between gap-3 border-t border-[#ede8dc] pt-3.5">
                    <span className="truncate font-mono text-[11px] text-[#787c70]">
                      {lesson.document_title}
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        onOpenLessonInClassroom(lesson.document_id, lesson.lesson_id)
                      }
                      className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] transition-colors hover:bg-[#212b24]"
                    >
                      <span>Enter board</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>

        <div>
          <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
            <div>
              <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#7a7e72] uppercase">
                SOURCE DOCUMENTS
              </p>
              <h2 className="mt-1 mb-0 font-serif text-2xl font-medium text-[#1f241d]">
                Recently uploaded PDFs
              </h2>
            </div>
            {documents.length > 0 && (
              <button
                type="button"
                onClick={() => onOpenLibrary('documents')}
                className="cursor-pointer rounded-full border border-[#dfd9cc] bg-[#fcfbf7] px-3.5 py-1.5 font-mono text-[11px] text-[#4d5247] hover:border-[#2d3b31]/40 hover:text-[#1f241d]"
              >
                Manage library
              </button>
            )}
          </div>

          {loading ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {[0, 1].map((idx) => (
                <div
                  key={idx}
                  className="h-32 animate-pulse rounded-2xl border border-[#e5dfd2] bg-[#fcfbf7]"
                />
              ))}
            </div>
          ) : documents.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7]/80 p-8 text-center">
              <FileText className="mx-auto h-6 w-6 text-[#9c998d]" />
              <p className="mt-2.5 mb-1 text-sm font-medium text-[#2d3129]">
                No PDFs uploaded yet
              </p>
              <p className="m-0 text-xs text-[#696d61]">
                Use &ldquo;Upload PDF / Notes&rdquo; above to add lecture notes, chapters, or
                textbooks.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {documents.slice(0, 4).map((doc) => {
                const title = doc.metadata.title || doc.filename
                const lessonCount = doc.lessons.length

                return (
                  <article
                    key={doc.document_id}
                    className="flex flex-col justify-between rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 transition-colors hover:border-[#c8bfad]"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <BookOpen className="h-4 w-4 shrink-0 text-[#b85d38]" />
                          <h3 className="m-0 truncate text-base font-semibold text-[#1f241d]">
                            {title}
                          </h3>
                        </div>
                        <p className="mt-1.5 mb-0 flex flex-wrap gap-x-3 gap-y-1 font-mono text-[11px] text-[#787c70]">
                          <span>{doc.page_count} pages</span>
                          <span>{doc.section_count} sections</span>
                          <span>{formatBytes(doc.file_size_bytes)}</span>
                          <span>{formatShortDate(doc.created_at)}</span>
                        </p>
                      </div>
                      <span className="shrink-0 rounded-full border border-[#e3ddd0] bg-[#f4f1e8] px-2.5 py-0.5 font-mono text-[10px] text-[#5e6257]">
                        {lessonCount} {lessonCount === 1 ? 'lesson' : 'lessons'}
                      </span>
                    </div>

                    <div className="mt-4 flex flex-wrap gap-2 border-t border-[#ede8dc] pt-3.5">
                      <button
                        type="button"
                        onClick={() => onOpenDocumentInClassroom(doc.document_id)}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#ded8ca] bg-[#f6f3eb] px-3 py-1.5 text-xs font-medium text-[#2d3129] hover:border-[#b85d38]/60 hover:bg-[#efeae0]"
                      >
                        <BookOpen className="h-3.5 w-3.5 text-[#436b4f]" />
                        <span>
                          {lessonCount > 0 ? 'Open in Classroom' : 'Prepare Whiteboard Lesson'}
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={() => onOpenLibrary('documents')}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-[#5c6155] hover:bg-[#efece3] hover:text-[#1f241d]"
                      >
                        <span>Inspect pages & chapters</span>
                      </button>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </div>
      </section>
    </div>
  )
}
