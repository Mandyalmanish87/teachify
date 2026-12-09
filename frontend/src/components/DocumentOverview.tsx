import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import type { DocumentDetail } from '../types/document'

interface DocumentOverviewProps {
  document: DocumentDetail
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

function formatHeadingSource(source: DocumentDetail['heading_source']): string {
  if (source === 'toc') return 'Embedded TOC'
  if (source === 'typography') return 'Typography'
  return 'None detected'
}

export function DocumentOverview({ document }: DocumentOverviewProps) {
  const title = document.metadata.title || document.filename

  return (
    <section className="rounded-[13px] border border-[#e4e0d6] bg-[#fbfaf6] p-6 shadow-[0_12px_35px_rgba(80,69,42,0.04)]">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#e8e4da] pb-4">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#477447]" />
            <span className="font-mono text-[10px] tracking-[0.14em] text-[#477447]">
              DOCUMENT EXTRACTED & PERSISTED
            </span>
          </div>
          <h2 className="mt-1.5 mb-1 break-words font-serif text-2xl font-medium text-[#262923]">
            {title}
          </h2>
          <p className="m-0 flex flex-wrap gap-x-3 gap-y-1 font-mono text-[11px] text-[#77786e]">
            <span>File: {document.filename}</span>
            <span>Size: {formatBytes(document.file_size_bytes)}</span>
            {document.metadata.author && <span>Author: {document.metadata.author}</span>}
            {document.metadata.subject && <span>Subject: {document.metadata.subject}</span>}
          </p>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-[8px] border border-[#eae6dc] bg-[#f7f5ef] p-3">
          <span className="block font-mono text-[10px] text-[#77786e]">PAGES</span>
          <strong className="mt-1 block text-xl font-semibold text-[#262923]">
            {document.page_count}
          </strong>
        </div>
        <div className="rounded-[8px] border border-[#eae6dc] bg-[#f7f5ef] p-3">
          <span className="block font-mono text-[10px] text-[#77786e]">CHARACTERS</span>
          <strong className="mt-1 block text-xl font-semibold text-[#262923]">
            {document.extracted_characters.toLocaleString()}
          </strong>
        </div>
        <div className="rounded-[8px] border border-[#eae6dc] bg-[#f7f5ef] p-3">
          <span className="block font-mono text-[10px] text-[#77786e]">SECTIONS</span>
          <strong className="mt-1 block text-xl font-semibold text-[#262923]">
            {document.section_count}
          </strong>
        </div>
        <div className="rounded-[8px] border border-[#eae6dc] bg-[#f7f5ef] p-3">
          <span className="block font-mono text-[10px] text-[#77786e]">HEADING SOURCE</span>
          <strong className="mt-1 block text-sm font-semibold text-[#262923]">
            {formatHeadingSource(document.heading_source)}
          </strong>
        </div>
      </div>

      {document.note && (
        <div className="mt-4 flex items-start gap-2.5 rounded-[8px] border border-[#e9d2b5] bg-[#f7ecdd] px-3.5 py-2.5 text-xs leading-relaxed text-[#7b4f27]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{document.note}</span>
        </div>
      )}
    </section>
  )
}
