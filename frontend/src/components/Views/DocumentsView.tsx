import {
  AlertCircle,
  BookOpen,
  FileText,
  RefreshCw,
  Sparkles,
  Trash2,
} from 'lucide-react'
import type { DocumentWithLessonCount } from '../../types/dashboard'
import { formatBytes, formatShortDate } from '../../utils/format'
import { UploadPanel } from '../UploadPanel'

interface DocumentsViewProps {
  documents: DocumentWithLessonCount[]
  loading: boolean
  error: string
  searchQuery: string
  uploading: boolean
  uploadError: string
  deletingId: string | null
  onRetry: () => void
  onUpload: (file: File) => Promise<void>
  onOpenDocument: (documentId: string) => void
  onOpenDocumentLessons: (documentId: string) => void
  onDeleteDocument: (documentId: string) => void
}

export function DocumentsView({
  documents,
  loading,
  error,
  searchQuery,
  uploading,
  uploadError,
  deletingId,
  onRetry,
  onUpload,
  onOpenDocument,
  onOpenDocumentLessons,
  onDeleteDocument,
}: DocumentsViewProps) {
  const query = searchQuery.trim().toLowerCase()
  const filteredDocuments = query
    ? documents.filter((doc) =>
        `${doc.metadata.title} ${doc.filename} ${doc.metadata.subject} ${doc.metadata.author}`
          .toLowerCase()
          .includes(query),
      )
    : documents

  return (
    <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[360px_minmax(0,1fr)]">
      <div className="min-w-0">
        <UploadPanel
          busy={uploading}
          error={uploadError}
          variant="dark"
          onUpload={onUpload}
        />
      </div>

      <section className="min-w-0 rounded-xl border border-slate-800 bg-[#121a29] p-5 sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3.5">
          <div>
            <h2 className="m-0 text-base font-semibold text-slate-100">
              Document Library
            </h2>
            <p className="mt-0.5 mb-0 text-xs text-slate-400">
              Manage uploaded PDFs, inspect extracted pages, or launch lesson generation.
            </p>
          </div>
          <span className="rounded-md border border-slate-700 bg-[#162033] px-2.5 py-1 font-mono text-[11px] text-slate-300">
            {filteredDocuments.length}{' '}
            {filteredDocuments.length === 1 ? 'document' : 'documents'}
          </span>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {[0, 1, 2, 3].map((idx) => (
              <div
                key={idx}
                className="h-44 animate-pulse rounded-lg border border-slate-800 bg-[#162033]"
              />
            ))}
          </div>
        ) : error ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-500/30 bg-rose-950/30 p-4 text-xs text-rose-200"
          >
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
              <span>{error}</span>
            </div>
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-rose-400/40 bg-rose-900/40 px-3 py-1.5 font-medium text-rose-100 hover:bg-rose-900/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          </div>
        ) : filteredDocuments.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-700 bg-[#0f1623] p-8 text-center">
            <FileText className="mx-auto h-7 w-7 text-slate-500" />
            <p className="mt-2.5 mb-1 text-sm font-medium text-slate-200">
              {query
                ? `No documents match "${searchQuery.trim()}"`
                : 'Your document library is empty'}
            </p>
            <p className="m-0 text-xs text-slate-400">
              {query
                ? 'Try clearing or modifying the search bar above.'
                : 'Upload any educational PDF on the left to extract text, sections, and citations.'}
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {filteredDocuments.map((doc) => {
              const title = doc.metadata.title || doc.filename
              const lessonCount = doc.lessons.length
              const isDeleting = deletingId === doc.document_id

              return (
                <article
                  key={doc.document_id}
                  className="flex min-w-0 flex-col justify-between rounded-lg border border-slate-800 bg-[#162033] p-4 transition-colors hover:border-slate-700"
                >
                  <div className="min-w-0">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <FileText className="h-4 w-4 shrink-0 text-[#e07a5f]" />
                        <h3 className="m-0 truncate text-sm font-semibold text-slate-100">
                          {title}
                        </h3>
                      </div>
                      <div className="flex shrink-0 items-center gap-1.5">
                        <span className="rounded border border-slate-700 bg-[#101826] px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                          PDF
                        </span>
                        <button
                          type="button"
                          disabled={isDeleting}
                          aria-label={`Delete ${title}`}
                          onClick={() => onDeleteDocument(doc.document_id)}
                          className="inline-flex cursor-pointer items-center justify-center rounded border border-slate-700 bg-[#101826] p-1 text-slate-400 transition-colors hover:border-rose-500/40 hover:bg-rose-950/30 hover:text-rose-200 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
                        >
                          <Trash2 className="h-3 w-3" />
                          <span className="sr-only">
                            {isDeleting ? 'Deleting document' : `Delete ${title}`}
                          </span>
                        </button>
                      </div>
                    </div>

                    {doc.metadata.title && doc.metadata.title !== doc.filename && (
                      <p className="mt-1 mb-0 truncate font-mono text-[11px] text-slate-400">
                        {doc.filename}
                      </p>
                    )}

                    <div className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1 font-mono text-[11px] text-slate-400">
                      <span>{doc.page_count} pages</span>
                      <span>{doc.section_count} sections</span>
                      <span>{formatBytes(doc.file_size_bytes)}</span>
                      <span>Uploaded {formatShortDate(doc.created_at)}</span>
                    </div>

                    {(doc.metadata.subject || doc.metadata.author) && (
                      <p className="mt-1.5 mb-0 truncate text-xs text-slate-400">
                        {[doc.metadata.subject, doc.metadata.author]
                          .filter(Boolean)
                          .join(' · ')}
                      </p>
                    )}

                    <p className="mt-2 mb-0 font-mono text-[11px] text-slate-300">
                      {lessonCount}{' '}
                      {lessonCount === 1 ? 'lesson available' : 'lessons available'}
                    </p>
                  </div>

                  <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-800 pt-3">
                    <button
                      type="button"
                      onClick={() => onOpenDocument(doc.document_id)}
                      className="inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-md border border-slate-700 bg-[#111927] px-2.5 py-1.5 text-[11px] font-medium text-slate-200 transition-colors hover:border-slate-600 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
                    >
                      <BookOpen className="h-3.5 w-3.5 shrink-0 text-sky-400" />
                      <span>Open document</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => onOpenDocumentLessons(doc.document_id)}
                      className="inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-md bg-[#233148] px-2.5 py-1.5 text-[11px] font-medium text-slate-100 transition-colors hover:bg-[#2d3e5b] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
                    >
                      <Sparkles className="h-3.5 w-3.5 shrink-0 text-[#e07a5f]" />
                      <span>
                        {lessonCount > 0 ? `Open lessons (${lessonCount})` : 'Generate lesson'}
                      </span>
                    </button>
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </section>
    </div>
  )
}
