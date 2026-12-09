import { useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import type { DocumentPage } from '../types/document'

interface PageTextExplorerProps {
  pages: DocumentPage[]
  currentPage: number
  onSelectPage: (pageNumber: number) => void
}

export function PageTextExplorer({
  pages,
  currentPage,
  onSelectPage,
}: PageTextExplorerProps) {
  const [query, setQuery] = useState('')

  const activePage = useMemo(
    () => pages.find((page) => page.page_number === currentPage) ?? pages[0] ?? null,
    [pages, currentPage],
  )

  const matchingPages = useMemo(() => {
    const trimmed = query.trim().toLowerCase()
    if (!trimmed) return []
    return pages.filter((page) => page.text.toLowerCase().includes(trimmed))
  }, [pages, query])

  if (!activePage) {
    return null
  }

  return (
    <section className="flex flex-col rounded-[13px] border border-[#e4e0d6] bg-[#fbfaf6] p-5 shadow-[0_12px_35px_rgba(80,69,42,0.04)]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ece8de] pb-3">
        <div>
          <span className="font-mono text-[10px] tracking-[0.14em] text-[#a35e40]">
            PAGE {activePage.page_number} OF {pages.length}
          </span>
          <p className="mt-0.5 mb-0 font-mono text-[11px] text-[#77786e]">
            {activePage.word_count.toLocaleString()} words ·{' '}
            {activePage.char_count.toLocaleString()} characters
          </p>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={activePage.page_number <= 1}
            onClick={() => onSelectPage(activePage.page_number - 1)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-[6px] border border-[#dedbd1] bg-[#f7f5ef] px-2.5 py-1.5 text-xs text-[#262923] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Prev
          </button>

          <select
            aria-label="Jump to page"
            value={activePage.page_number}
            onChange={(e) => onSelectPage(Number(e.target.value))}
            className="rounded-[6px] border border-[#dedbd1] bg-[#fbfaf6] px-2 py-1.5 font-mono text-xs text-[#262923]"
          >
            {pages.map((page) => (
              <option key={page.page_number} value={page.page_number}>
                Page {page.page_number}
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={activePage.page_number >= pages.length}
            onClick={() => onSelectPage(activePage.page_number + 1)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-[6px] border border-[#dedbd1] bg-[#f7f5ef] px-2.5 py-1.5 text-xs text-[#262923] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[#99978d]" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search extracted text across pages…"
            className="w-full rounded-[7px] border border-[#dedbd1] bg-[#f7f5ef] py-1.5 pr-3 pl-8 text-xs text-[#262923] placeholder:text-[#99978d] focus:border-[#a45d40] focus:outline-none"
          />
        </div>
        {query.trim() && (
          <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-[#5e5f55]">
            <span>{matchingPages.length} page match(es):</span>
            {matchingPages.slice(0, 8).map((page) => (
              <button
                key={page.page_number}
                type="button"
                onClick={() => onSelectPage(page.page_number)}
                className={`cursor-pointer rounded px-1.5 py-0.5 ${
                  page.page_number === activePage.page_number
                    ? 'bg-[#303c32] text-[#fffdf6]'
                    : 'bg-[#eae6dc] text-[#262923] hover:bg-[#dcd6c8]'
                }`}
              >
                p.{page.page_number}
              </button>
            ))}
          </div>
        )}
      </div>

      <article className="mt-3 max-h-[430px] overflow-y-auto rounded-[8px] border border-[#eae6dc] bg-[#fdfcf9] p-4">
        {activePage.text ? (
          <pre className="m-0 whitespace-pre-wrap break-words font-sans text-[13px] leading-relaxed text-[#393c34]">
            {activePage.text}
          </pre>
        ) : (
          <p className="m-0 text-xs italic text-[#8a897f]">
            No selectable text extracted on page {activePage.page_number}.
          </p>
        )}
      </article>
    </section>
  )
}
