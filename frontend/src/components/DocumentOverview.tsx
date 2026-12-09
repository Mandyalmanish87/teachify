import { AlertCircle, AlertTriangle, CheckCircle2, Loader2, RefreshCw } from 'lucide-react'
import type { DocumentDetail } from '../types/document'
import { formatBytes, formatShortDate } from '../utils/format'

interface DocumentOverviewProps {
  document: DocumentDetail
  extracting?: boolean
  extractError?: string
  onReextract?: (force: boolean) => void
}

function formatHeadingSource(source: DocumentDetail['heading_source']): string {
  if (source === 'toc') return 'Embedded TOC'
  if (source === 'typography') return 'Typography heuristics'
  return 'None detected'
}

export function DocumentOverview({
  document,
  extracting = false,
  extractError = '',
  onReextract,
}: DocumentOverviewProps) {
  const title = document.metadata.title || document.filename
  const status = extracting ? 'processing' : document.extraction_status ?? 'completed'
  const textPageCount =
    document.text_page_count ??
    document.pages.filter((p) => p.has_meaningful_text ?? p.char_count >= 4).length
  const emptyPageCount =
    document.empty_page_count ?? Math.max(0, document.page_count - textPageCount)
  const ocrPageCount =
    document.ocr_needed_page_count ??
    document.pages.filter((p) => p.needs_ocr).length

  return (
    <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-6 shadow-[0_14px_38px_rgba(45,42,33,0.05)]">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#ece7dc] pb-4">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {status === 'failed' ? (
              <AlertCircle className="h-4 w-4 shrink-0 text-[#9c3227]" />
            ) : status === 'processing' ? (
              <Loader2 className="h-4 w-4 shrink-0 animate-spin text-[#b85d38]" />
            ) : (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[#436b4f]" />
            )}
            <span
              className={`font-mono text-[10px] tracking-[0.14em] uppercase ${
                status === 'failed'
                  ? 'text-[#9c3227]'
                  : status === 'processing'
                    ? 'text-[#b85d38]'
                    : 'text-[#436b4f]'
              }`}
            >
              {status === 'failed'
                ? 'Extraction Failed'
                : status === 'processing'
                  ? 'Extracting PDF Content…'
                  : `Extracted & Persisted · v${document.extractor_version ?? '1.0'}`}
            </span>
          </div>

          <h2 className="mt-1.5 mb-1 break-words font-serif text-2xl font-medium text-[#1f241d]">
            {title}
          </h2>

          <p className="m-0 flex flex-wrap gap-x-3 gap-y-1 font-mono text-[11px] text-[#787c70]">
            <span>File: {document.filename}</span>
            <span>Size: {formatBytes(document.file_size_bytes)}</span>
            {document.metadata.author && <span>Author: {document.metadata.author}</span>}
            {document.metadata.subject && <span>Subject: {document.metadata.subject}</span>}
            {document.metadata.creator && <span>Creator: {document.metadata.creator}</span>}
            {document.metadata.producer && <span>Producer: {document.metadata.producer}</span>}
            {document.metadata.creation_date && (
              <span>PDF Date: {formatShortDate(document.metadata.creation_date)}</span>
            )}
          </p>
        </div>

        {onReextract && (
          <button
            type="button"
            disabled={extracting}
            onClick={() => onReextract(true)}
            className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-xl border border-[#ded8ca] bg-[#f6f3eb] px-3 py-1.5 text-xs font-medium text-[#2d3129] transition-colors hover:border-[#b85d38] hover:bg-[#efeae0] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${extracting ? 'animate-spin' : ''}`} />
            <span>{extracting ? 'Extracting…' : 'Re-extract PDF'}</span>
          </button>
        )}
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
          <span className="block font-mono text-[10px] text-[#787c70]">PAGES WITH TEXT</span>
          <strong className="mt-1 block text-xl font-semibold text-[#1f241d]">
            {textPageCount} / {document.page_count}
          </strong>
          {(emptyPageCount > 0 || ocrPageCount > 0) && (
            <span className="font-mono text-[10px] text-[#8a5d2e]">
              {ocrPageCount > 0
                ? `${ocrPageCount} image-only`
                : `${emptyPageCount} empty`}
            </span>
          )}
        </div>

        <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
          <span className="block font-mono text-[10px] text-[#787c70]">CHARACTERS</span>
          <strong className="mt-1 block text-xl font-semibold text-[#1f241d]">
            {document.extracted_characters.toLocaleString()}
          </strong>
        </div>

        <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
          <span className="block font-mono text-[10px] text-[#787c70]">SECTIONS</span>
          <strong className="mt-1 block text-xl font-semibold text-[#1f241d]">
            {document.section_count}
          </strong>
        </div>

        <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
          <span className="block font-mono text-[10px] text-[#787c70]">OUTLINE SOURCE</span>
          <strong className="mt-1 block text-sm font-semibold text-[#1f241d]">
            {formatHeadingSource(document.heading_source)}
          </strong>
        </div>
      </div>

      {(status === 'failed' || extractError) && (
        <div
          role="alert"
          className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e3c3be] bg-[#fbefed] px-4 py-3 text-xs text-[#8f2e24]"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              {extractError ||
                document.extraction_error ||
                'Extraction did not finish cleanly.'}
            </span>
          </div>
          {onReextract && (
            <button
              type="button"
              disabled={extracting}
              onClick={() => onReextract(true)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-white px-3 py-1 font-medium text-[#7c231a] hover:bg-[#f7dedb]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Retry Extraction</span>
            </button>
          )}
        </div>
      )}

      {status !== 'failed' && document.note && (
        <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-[#e9d2b5] bg-[#faf2e4] px-3.5 py-2.5 text-xs leading-relaxed text-[#7b4f27]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{document.note}</span>
        </div>
      )}
    </section>
  )
}
