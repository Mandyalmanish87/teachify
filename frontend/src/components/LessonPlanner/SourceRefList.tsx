import { FileText } from 'lucide-react'
import type { DocumentSection } from '../../types/document'
import type { SourceReference } from '../../types/lesson'
import type { CitationInspectionTarget } from '../../types/qa'

interface SourceRefListProps {
  refs: SourceReference[]
  sections?: DocumentSection[]
  onInspectPage: (pageNumber: number, target?: CitationInspectionTarget) => void
}

export function SourceRefList({ refs, sections = [], onInspectPage }: SourceRefListProps) {
  if (!refs || refs.length === 0) return null

  const sectionLookup = new Map(sections.map((sec) => [sec.id, sec.title]))

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {refs.map((ref, idx) => {
        const sectionTitle = ref.section_id ? sectionLookup.get(ref.section_id) : undefined
        const tooltip = [
          `Inspect page ${ref.page_number}`,
          ref.paragraph_index != null ? `Paragraph ${ref.paragraph_index + 1}` : null,
          sectionTitle ? `Section: ${sectionTitle}` : null,
          ref.quote_snippet ? `Excerpt: "${ref.quote_snippet}"` : null,
        ]
          .filter(Boolean)
          .join(' · ')

        return (
          <button
            key={`${ref.page_number}-${ref.evidence_id ?? ref.section_id ?? 'none'}-${idx}`}
            type="button"
            onClick={() =>
              onInspectPage(ref.page_number, {
                pageNumber: ref.page_number,
                evidenceId: ref.evidence_id ?? null,
                paragraphIndex: ref.paragraph_index ?? null,
                startOffset: ref.start_offset ?? null,
                endOffset: ref.end_offset ?? null,
                excerpt: ref.quote_snippet || null,
                sectionTitle: sectionTitle ?? null,
              })
            }
            title={tooltip}
            className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#d9d2c3] bg-[#f4efe4] px-2 py-0.5 font-mono text-[10px] text-[#5c5345] transition-colors hover:border-[#a45d40] hover:bg-[#efe3d6] hover:text-[#7c3d23]"
          >
            <FileText className="h-2.5 w-2.5 text-[#a45d40]" />
            <span>p. {ref.page_number}</span>
            {ref.paragraph_index != null && (
              <span className="text-[#8a5436]">¶{ref.paragraph_index + 1}</span>
            )}
            {sectionTitle && (
              <span className="max-w-[140px] truncate text-[#7b7466]">· {sectionTitle}</span>
            )}
          </button>
        )
      })}
    </div>
  )
}
