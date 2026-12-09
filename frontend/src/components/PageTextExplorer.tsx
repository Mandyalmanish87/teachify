import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { ChevronLeft, ChevronRight, FileWarning, Highlighter, Search } from 'lucide-react'
import type { DocumentPage } from '../types/document'
import type { CitationInspectionTarget } from '../types/qa'

interface PageTextExplorerProps {
  pages: DocumentPage[]
  currentPage: number
  highlightTarget?: CitationInspectionTarget | null
  onSelectPage: (pageNumber: number) => void
}

function resolveHighlightSpan(
  pageText: string,
  target: CitationInspectionTarget | null | undefined,
  pageNumber: number,
): { start: number; end: number } | null {
  if (!target || target.pageNumber !== pageNumber || !pageText) return null

  const { startOffset, endOffset, excerpt } = target
  if (
    startOffset != null &&
    endOffset != null &&
    startOffset >= 0 &&
    endOffset > startOffset &&
    endOffset <= pageText.length
  ) {
    return { start: startOffset, end: endOffset }
  }

  // Fallback substring resolution when offsets are absent or shifted
  if (excerpt && excerpt.trim().length >= 8) {
    const cleanNeedle = excerpt.replace(/\.{3}$|…$/, '').trim()
    if (cleanNeedle.length >= 8) {
      const lowerText = pageText.toLowerCase()
      const idx = lowerText.indexOf(cleanNeedle.toLowerCase())
      if (idx !== -1) {
        return { start: idx, end: idx + cleanNeedle.length }
      }
      // Try shorter leading anchor (first ~48 chars)
      const shortAnchor = cleanNeedle.slice(0, 48).trim()
      if (shortAnchor.length >= 8) {
        const idxShort = lowerText.indexOf(shortAnchor.toLowerCase())
        if (idxShort !== -1) {
          const lineEnd = pageText.indexOf('\n\n', idxShort)
          const endPos =
            lineEnd !== -1
              ? Math.min(pageText.length, lineEnd)
              : Math.min(pageText.length, idxShort + Math.max(shortAnchor.length, cleanNeedle.length))
          return { start: idxShort, end: endPos }
        }
      }
    }
  }

  return null
}

export function PageTextExplorer({
  pages,
  currentPage,
  highlightTarget = null,
  onSelectPage,
}: PageTextExplorerProps) {
  const [query, setQuery] = useState('')
  const [jumpInput, setJumpInput] = useState('')
  const markRef = useRef<HTMLElement | null>(null)

  const activePage = useMemo(
    () => pages.find((page) => page.page_number === currentPage) ?? pages[0] ?? null,
    [pages, currentPage],
  )

  const matchingPages = useMemo(() => {
    const trimmed = query.trim().toLowerCase()
    if (!trimmed) return []
    return pages.filter((page) => page.text.toLowerCase().includes(trimmed))
  }, [pages, query])

  const highlightSpan = useMemo(
    () =>
      activePage
        ? resolveHighlightSpan(activePage.text, highlightTarget, activePage.page_number)
        : null,
    [activePage, highlightTarget],
  )

  const highlightFallbackExcerpt = useMemo(() => {
    if (!activePage || !highlightTarget || highlightTarget.pageNumber !== activePage.page_number) {
      return ''
    }
    if (highlightSpan !== null) return ''
    return highlightTarget.excerpt?.trim() ?? ''
  }, [activePage, highlightTarget, highlightSpan])

  useEffect(() => {
    if (highlightSpan && markRef.current && typeof markRef.current.scrollIntoView === 'function') {
      markRef.current.scrollIntoView({ block: 'center', behavior: 'smooth' })
    }
  }, [highlightSpan])

  if (!activePage) {
    return (
      <section className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7] p-8 text-center text-xs text-[#696d61]">
        No extracted pages are stored for this document yet. Try re-extracting the PDF above.
      </section>
    )
  }

  const hasText = activePage.has_meaningful_text ?? activePage.char_count >= 4
  const needsOcr = Boolean(activePage.needs_ocr)

  function handleJumpSubmit(event: FormEvent) {
    event.preventDefault()
    const parsed = Number.parseInt(jumpInput, 10)
    if (!Number.isFinite(parsed)) return
    const clamped = Math.max(1, Math.min(pages.length, parsed))
    onSelectPage(clamped)
    setJumpInput('')
  }

  return (
    <section
      aria-label="Extracted Page Reader"
      className="flex min-w-0 flex-col rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_14px_38px_rgba(45,42,33,0.05)]"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ece7dc] pb-3.5">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] tracking-[0.14em] text-[#b85d38]">
              PAGE {activePage.page_number} OF {pages.length}
            </span>
            <span
              className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
                needsOcr
                  ? 'bg-[#faf0df] text-[#84531d]'
                  : hasText
                    ? 'bg-[#e8f1e7] text-[#355c37]'
                    : 'bg-[#efece3] text-[#6d7064]'
              }`}
            >
              {needsOcr
                ? 'Image-only · Needs OCR'
                : hasText
                  ? 'Text extracted'
                  : 'Blank / Empty page'}
            </span>
            {highlightSpan && (
              <span className="inline-flex items-center gap-1 rounded-full bg-[#f7dfab] px-2 py-0.5 font-mono text-[10px] text-[#6e4613]">
                <Highlighter className="h-3 w-3" />
                Evidence highlighted
              </span>
            )}
          </div>
          <p className="mt-1 mb-0 font-mono text-[11px] text-[#787c70]">
            {activePage.word_count.toLocaleString()} words ·{' '}
            {activePage.char_count.toLocaleString()} characters
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={activePage.page_number <= 1}
            onClick={() => onSelectPage(activePage.page_number - 1)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-[#f6f3eb] px-2.5 py-1.5 text-xs font-medium text-[#1f241d] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Prev
          </button>

          <select
            aria-label="Jump to page"
            value={activePage.page_number}
            onChange={(e) => onSelectPage(Number(e.target.value))}
            className="rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1.5 font-mono text-xs text-[#1f241d]"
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
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-[#f6f3eb] px-2.5 py-1.5 text-xs font-medium text-[#1f241d] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" />
          </button>

          {pages.length > 5 && (
            <form onSubmit={handleJumpSubmit} className="inline-flex items-center gap-1">
              <input
                type="number"
                min={1}
                max={pages.length}
                aria-label="Go to page number"
                value={jumpInput}
                onChange={(e) => setJumpInput(e.target.value)}
                placeholder="#"
                className="w-14 rounded-lg border border-[#ded8ca] bg-white px-2 py-1.5 font-mono text-xs text-[#1f241d] placeholder:text-[#9c998d]"
              />
            </form>
          )}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[#8d9084]" />
          <input
            type="search"
            aria-label="Search extracted text across pages"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search extracted text across all pages…"
            className="w-full rounded-xl border border-[#ded8ca] bg-[#f8f6f0] py-1.5 pr-3 pl-8 text-xs text-[#1f241d] placeholder:text-[#8d9084] focus:border-[#b85d38] focus:bg-white focus:outline-none"
          />
        </div>
        {query.trim() && (
          <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-[#5e6257]">
            <span>{matchingPages.length} page match(es):</span>
            {matchingPages.slice(0, 8).map((page) => (
              <button
                key={page.page_number}
                type="button"
                onClick={() => onSelectPage(page.page_number)}
                className={`cursor-pointer rounded-md px-2 py-0.5 ${
                  page.page_number === activePage.page_number
                    ? 'bg-[#2d3b31] text-[#fcfbf7]'
                    : 'bg-[#eae5d8] text-[#1f241d] hover:bg-[#dcd6c8]'
                }`}
              >
                p.{page.page_number}
              </button>
            ))}
          </div>
        )}
      </div>

      {highlightFallbackExcerpt && (
        <div className="mt-3 rounded-xl border border-[#e7d8c2] bg-[#faf3e6] px-3.5 py-2.5 text-xs text-[#5a4229]">
          <span className="block font-mono text-[10px] text-[#9b5b2a] uppercase">
            Verified Excerpt (exact offset unavailable after formatting)
          </span>
          <p className="mt-1 mb-0 break-words leading-relaxed">{highlightFallbackExcerpt}</p>
        </div>
      )}

      <article className="whiteboard-surface mt-3 min-h-[260px] max-h-[480px] overflow-y-auto rounded-xl border border-[#e7e2d5] p-5">
        {needsOcr && !hasText ? (
          <div className="flex flex-col items-center justify-center py-10 text-center">
            <FileWarning className="h-6 w-6 text-[#b85d38]" />
            <p className="mt-2.5 mb-1 text-sm font-medium text-[#2d3129]">
              Page {activePage.page_number} contains scanned imagery without selectable text
            </p>
            <p className="m-0 max-w-md text-xs leading-relaxed text-[#696d61]">
              The extractor detected graphics or scanned content on this page. OCR processing is
              planned for an upcoming milestone rather than fabricating unavailable text.
            </p>
          </div>
        ) : activePage.text ? (
          <pre className="m-0 whitespace-pre-wrap break-words font-sans text-[13px] leading-relaxed text-[#2d3129]">
            {highlightSpan ? (
              <>
                {activePage.text.slice(0, highlightSpan.start)}
                <mark
                  ref={markRef}
                  data-testid="evidence-highlight"
                  className="rounded bg-[#f7dfab] px-0.5 text-[#1f241d] ring-1 ring-[#d9a648]"
                >
                  {activePage.text.slice(highlightSpan.start, highlightSpan.end)}
                </mark>
                {activePage.text.slice(highlightSpan.end)}
              </>
            ) : (
              activePage.text
            )}
          </pre>
        ) : (
          <div className="flex flex-col items-center justify-center py-10 text-center">
            <p className="m-0 text-xs italic text-[#787c70]">
              Page {activePage.page_number} appears blank (no selectable text extracted).
            </p>
          </div>
        )}
      </article>
    </section>
  )
}
