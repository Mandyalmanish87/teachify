import { AlertCircle, BookOpen, FileText, RefreshCw, Sparkles, Upload } from 'lucide-react'
import type { DocumentWithLessonCount } from '../../types/dashboard'
import { formatBytes, formatShortDate } from '../../utils/format'

interface MyDocumentsSectionProps {
  documents: DocumentWithLessonCount[]
  totalCount: number
  loading: boolean
  error: string
  searchQuery: string
  onRetry: () => void
  onUploadPdf: () => void
  onViewAll: () => void
  onOpenDocument: (documentId: string) => void
  onOpenDocumentLessons: (documentId: string) => void
}

export function MyDocumentsSection({
  documents,
  totalCount,
  loading,
  error,
  searchQuery,
  onRetry,
  onUploadPdf,
  onViewAll,
  onOpenDocument,
  onOpenDocumentLessons,
}: MyDocumentsSectionProps) {
  return (
    <section className="rounded-xl border border-slate-800 bg-[#121a29] p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3.5">
        <div>
          <h3 className="m-0 text-base font-semibold text-slate-100">My Documents</h3>
          <p className="mt-0.5 mb-0 text-xs text-slate-400">
            Uploaded PDFs indexed with page numbers, sections, and learning paths.
          </p>
        </div>

        {totalCount > 0 && (
          <button
            type="button"
            onClick={onViewAll}
            className="cursor-pointer rounded-md border border-slate-700 bg-[#162033] px-3 py-1.5 font-mono text-[11px] text-slate-300 transition-colors hover:border-slate-600 hover:text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
          >
            View all ({totalCount})
          </button>
        )}
      </div>

      {loading ? (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {[0, 1].map((idx) => (
            <div
              key={idx}
              className="h-36 animate-pulse rounded-lg border border-slate-800 bg-[#162033]"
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
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-rose-400/40 bg-rose-900/40 px-3 py-1.5 font-medium text-rose-100 hover:bg-rose-900/70"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      ) : documents.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-700 bg-[#0f1623] p-6 text-center">
          <FileText className="mx-auto h-6 w-6 text-slate-500" />
          <p className="mt-2 mb-1 text-sm font-medium text-slate-200">
            {searchQuery.trim()
              ? `No documents match "${searchQuery.trim()}"`
              : 'No documents uploaded yet'}
          </p>
          <p className="m-0 text-xs text-slate-400">
            {searchQuery.trim()
              ? 'Try clearing or adjusting your search query.'
              : 'Upload a PDF to extract its pages, headings, and study material.'}
          </p>
          {!searchQuery.trim() && (
            <button
              type="button"
              onClick={onUploadPdf}
              className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#e07a5f] px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-[#ea8c73]"
            >
              <Upload className="h-3.5 w-3.5" />
              Upload a PDF
            </button>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {documents.slice(0, 4).map((doc) => {
            const title = doc.metadata.title || doc.filename
            const lessonCount = doc.lessons.length
            return (
              <article
                key={doc.document_id}
                className="flex min-w-0 flex-col justify-between rounded-lg border border-slate-800 bg-[#162033] p-4 transition-colors hover:border-slate-700"
              >
                <div className="min-w-0">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex min-w-0 items-center gap-2">
                      <FileText className="h-4 w-4 shrink-0 text-[#e07a5f]" />
                      <h4 className="m-0 truncate text-sm font-semibold text-slate-100">
                        {title}
                      </h4>
                    </div>
                    <span className="shrink-0 rounded border border-slate-700 bg-[#101826] px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                      PDF
                    </span>
                  </div>

                  <div className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1 font-mono text-[11px] text-slate-400">
                    <span>{doc.page_count} pages</span>
                    <span>{formatBytes(doc.file_size_bytes)}</span>
                    <span>Uploaded {formatShortDate(doc.created_at)}</span>
                  </div>
                  <p className="mt-1.5 mb-0 font-mono text-[11px] text-slate-300">
                    {lessonCount} {lessonCount === 1 ? 'lesson available' : 'lessons available'}
                  </p>
                </div>

                <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-800 pt-3">
                  <button
                    type="button"
                    onClick={() => onOpenDocument(doc.document_id)}
                    className="inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-md border border-slate-700 bg-[#111927] px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-slate-600 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
                  >
                    <BookOpen className="h-3.5 w-3.5 text-sky-400" />
                    <span>Open document</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onOpenDocumentLessons(doc.document_id)}
                    className="inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-md bg-[#233148] px-3 py-1.5 text-xs font-medium text-slate-100 transition-colors hover:bg-[#2d3e5b] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
                  >
                    <Sparkles className="h-3.5 w-3.5 text-[#e07a5f]" />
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
  )
}
