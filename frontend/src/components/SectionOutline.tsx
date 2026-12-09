import { ListTree } from 'lucide-react'
import type { DocumentSection } from '../types/document'

interface SectionOutlineProps {
  sections: DocumentSection[]
  headingSource?: 'toc' | 'typography' | 'none'
  currentPage: number
  onJumpToPage: (pageNumber: number) => void
}

function formatPageRange(start: number, end: number): string {
  return start === end ? `p. ${start}` : `p. ${start}–${end}`
}

export function SectionOutline({
  sections,
  headingSource,
  currentPage,
  onJumpToPage,
}: SectionOutlineProps) {
  const effectiveSource =
    headingSource ?? (sections.some((s) => s.source === 'toc') ? 'toc' : sections.length ? 'typography' : 'none')

  return (
    <section
      aria-label="Document Outline"
      className="flex flex-col rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_14px_38px_rgba(45,42,33,0.05)]"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[#ece7dc] pb-3">
        <div>
          <div className="flex items-center gap-2">
            <ListTree className="h-4 w-4 text-[#b85d38]" />
            <h3 className="m-0 font-serif text-base font-medium text-[#1f241d]">
              Headings & Sections
            </h3>
          </div>
          <span className="mt-1 inline-block font-mono text-[10px] text-[#6d7064]">
            {effectiveSource === 'toc'
              ? 'Verified PDF Outline (TOC)'
              : effectiveSource === 'typography'
                ? 'Heuristically Detected Headings'
                : 'No Headings Detected'}
          </span>
        </div>
        <span className="rounded-full border border-[#e3ddd0] bg-[#f4f1e8] px-2.5 py-0.5 font-mono text-[10px] text-[#5e6257]">
          {sections.length} {sections.length === 1 ? 'item' : 'items'}
        </span>
      </div>

      {sections.length === 0 ? (
        <p className="m-0 rounded-xl bg-[#f8f6f0] p-3.5 text-xs leading-relaxed text-[#696d61]">
          No embedded outline or distinct typographic headings were detected in this PDF. Use the
          page navigator to read extracted pages directly.
        </p>
      ) : (
        <ul className="m-0 flex max-h-[500px] list-none flex-col gap-1.5 overflow-y-auto p-0 pr-1">
          {sections.map((section) => {
            const coversCurrentPage =
              currentPage >= section.page_start && currentPage <= section.page_end
            const indentPx = Math.min(section.level - 1, 3) * 14

            return (
              <li key={section.id} style={{ paddingLeft: `${indentPx}px` }}>
                <button
                  type="button"
                  onClick={() => onJumpToPage(section.page_start)}
                  className={`w-full cursor-pointer rounded-xl border px-3 py-2 text-left transition-colors ${
                    coversCurrentPage
                      ? 'border-[#b85d38]/60 bg-[#f6ece3]'
                      : 'border-transparent bg-transparent hover:border-[#e2ddd1] hover:bg-[#f6f3eb]'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span
                      className={`text-xs leading-snug ${
                        section.level === 1
                          ? 'font-semibold text-[#1f241d]'
                          : 'font-medium text-[#464940]'
                      }`}
                    >
                      {section.title}
                    </span>
                    <span className="shrink-0 rounded-md bg-[#eae5d8] px-1.5 py-0.5 font-mono text-[10px] text-[#5e5f55]">
                      {formatPageRange(section.page_start, section.page_end)}
                    </span>
                  </div>
                  {coversCurrentPage && section.excerpt && (
                    <p className="mt-1 mb-0 line-clamp-2 text-[11px] leading-relaxed text-[#696d61]">
                      {section.excerpt}
                    </p>
                  )}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
