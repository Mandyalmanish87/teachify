import { BookOpen, FileText, Trash2 } from 'lucide-react'
import type { DocumentSummary } from '../types/document'

interface DocumentLibraryProps {
  documents: DocumentSummary[]
  selectedId: string | null
  loadingList: boolean
  deletingId: string | null
  onSelect: (documentId: string) => void
  onDelete: (documentId: string) => void
}

export function DocumentLibrary({
  documents,
  selectedId,
  loadingList,
  deletingId,
  onSelect,
  onDelete,
}: DocumentLibraryProps) {
  return (
    <section className="rounded-[13px] border border-[#e4e0d6] bg-[#fbfaf6] p-6 shadow-[0_12px_35px_rgba(80,69,42,0.04)]">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <p className="m-0 font-mono text-[10px] tracking-[0.15em] text-[#a35e40]">
            SQLITE LIBRARY
          </p>
          <h3 className="mt-1 mb-0 text-base font-semibold tracking-[-0.02em] text-[#262923]">
            Uploaded documents
          </h3>
        </div>
        <span className="rounded-full border border-[#dedbd1] px-2.5 py-0.5 font-mono text-[10px] text-[#77786e]">
          {documents.length}
        </span>
      </div>

      {loadingList ? (
        <p className="py-4 text-xs text-[#77786e]">Loading saved documents…</p>
      ) : documents.length === 0 ? (
        <div className="rounded-[8px] border border-dashed border-[#dedbd1] bg-[#f7f5ef] p-4 text-xs leading-relaxed text-[#77786e]">
          No documents stored yet. Upload a PDF above to extract its pages and structure into SQLite.
        </div>
      ) : (
        <ul className="m-0 flex max-h-[320px] list-none flex-col gap-2 overflow-y-auto p-0">
          {documents.map((doc) => {
            const isActive = doc.document_id === selectedId
            const displayTitle = doc.metadata.title || doc.filename
            return (
              <li key={doc.document_id}>
                <div
                  className={`group flex items-start justify-between gap-2 rounded-[8px] border p-3 transition-colors ${
                    isActive
                      ? 'border-[#303c32] bg-[#f1efe6]'
                      : 'border-[#e6e2d8] bg-[#fdfcf9] hover:border-[#c9c2b3]'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => onSelect(doc.document_id)}
                    className="flex min-w-0 flex-1 cursor-pointer items-start gap-2.5 border-0 bg-transparent p-0 text-left"
                  >
                    {isActive ? (
                      <BookOpen className="mt-0.5 h-4 w-4 shrink-0 text-[#a45d40]" />
                    ) : (
                      <FileText className="mt-0.5 h-4 w-4 shrink-0 text-[#77786e]" />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="m-0 truncate text-[13px] font-semibold text-[#262923]">
                        {displayTitle}
                      </p>
                      <p className="mt-0.5 mb-0 truncate font-mono text-[10px] text-[#77786e]">
                        {doc.page_count} {doc.page_count === 1 ? 'page' : 'pages'} ·{' '}
                        {doc.section_count} {doc.section_count === 1 ? 'section' : 'sections'}
                      </p>
                    </div>
                  </button>

                  <button
                    type="button"
                    aria-label={`Delete ${displayTitle}`}
                    disabled={deletingId === doc.document_id}
                    onClick={() => onDelete(doc.document_id)}
                    className="shrink-0 cursor-pointer rounded p-1 text-[#99978d] transition-colors hover:bg-[#f6e6e4] hover:text-[#9c3227] disabled:cursor-not-allowed disabled:opacity-40"
                    title="Delete document"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
