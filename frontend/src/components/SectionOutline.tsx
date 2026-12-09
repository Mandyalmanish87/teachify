import { ListTree } from 'lucide-react'
import type { DocumentSection } from '../types/document'

interface SectionOutlineProps {
  sections: DocumentSection[]
  currentPage: number
  onJumpToPage: (pageNumber: number) => void
}

function formatPageRange(start: number, end: number): string {
  return start === end ? `p. ${start}` : `p. ${start}–${end}`
}

export function SectionOutline({
  sections,
  currentPage,
  onJumpToPage,
}: SectionOutlineProps) {
  return (
    <section className="flex flex-col rounded-[13px] border border-[#e4e0d6] bg-[#fbfaf6] p-5 shadow-[0_12px_35px_rgba(80,69,42,0.04)]">
      <div className="mb-3 flex items-center justify-between border-b border-[#ece8de] pb-3">
        <div className="flex items-center gap-2">
          <ListTree className="h-4 w-4 text-[#a45d40]" />
          <h3 className="m-0 text-sm font-semibold text-[#262923]">Headings & Sections</h3>
        </div>
        <span className="font-mono text-[10px] text-[#77786e]">{sections.length} items</span>
      </div>

      {sections.length === 0 ? (
        <p className="m-0 rounded-[8px] bg-[#f7f5ef] p-3.5 text-xs leading-relaxed text-[#77786e]">
          No embedded outline or distinct typographic headings were detected in this PDF. Use the
          page viewer to inspect extracted text page by page.
        </p>
      ) : (
        <ul className="m-0 flex max-h-[460px] list-none flex-col gap-1.5 overflow-y-auto p-0 pr-1">
          {sections.map((section) => {
            const coversCurrentPage =
              currentPage >= section.page_start && currentPage <= section.page_end
            const indentPx = Math.min(section.level - 1, 3) * 14

            return (
              <li key={section.id} style={{ paddingLeft: `${indentPx}px` }}>
                <button
                  type="button"
                  onClick={() => onJumpToPage(section.page_start)}
                  className={`w-full cursor-pointer rounded-[7px] border px-3 py-2 text-left transition-colors ${
                    coversCurrentPage
                      ? 'border-[#a45d40]/50 bg-[#f6ece4]'
                      : 'border-transparent bg-transparent hover:border-[#e2ddd1] hover:bg-[#f7f5ef]'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span
                      className={`text-xs leading-snug ${
                        section.level === 1
                          ? 'font-semibold text-[#262923]'
                          : 'font-medium text-[#464940]'
                      }`}
                    >
                      {section.title}
                    </span>
                    <span className="shrink-0 rounded bg-[#eae6dc] px-1.5 py-0.5 font-mono text-[10px] text-[#5e5f55]">
                      {formatPageRange(section.page_start, section.page_end)}
                    </span>
                  </div>
                  {coversCurrentPage && section.excerpt && (
                    <p className="mt-1 mb-0 line-clamp-2 text-[11px] leading-relaxed text-[#77786e]">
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
