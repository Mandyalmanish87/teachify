import { memo } from 'react'
import { BookOpenText } from 'lucide-react'
import type { VisualComponentSpec, VisualGroundingMode } from '../../types/visuals'
import { MathPlotRenderer } from './MathPlotRenderer'
import { CircuitDiagramRenderer } from './CircuitDiagramRenderer'
import { FlowchartRenderer } from './FlowchartRenderer'
import { ConceptMapRenderer } from './ConceptMapRenderer'
import { ComparisonDiagramRenderer, LabelledIllustrationRenderer } from './ComparisonIllustrationRenderer'

interface VisualComponentRendererProps {
  spec: VisualComponentSpec
  compact?: boolean
  selectedTopicId?: string | null
  highlightedIds?: string[]
  annotations?: string[]
  onInspectPage?: (pageNumber: number) => void
  onSelectTopic?: (topicId: string) => void
  onAskAboutConcept?: (conceptLabel: string) => void
}

function groundingBadge(mode: VisualGroundingMode | undefined): { label: string; cls: string } {
  if (mode === 'mathematical_derivation') {
    return {
      label: 'Mathematical Derivation',
      cls: 'bg-[#edf2f7] border-[#cfdbe6] text-[#2c465c]',
    }
  }
  if (mode === 'conceptual_model') {
    return {
      label: 'Conceptual / Illustrative Model',
      cls: 'bg-[#faf3e6] border-[#e7d6be] text-[#84531d]',
    }
  }
  return {
    label: 'Source-Derived PDF Evidence',
    cls: 'bg-[#eef5ed] border-[#cedcc9] text-[#2e5231]',
  }
}

function visualTypeLabel(t: string): string {
  return t.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

export const VisualComponentRenderer = memo(function VisualComponentRenderer({
  spec,
  compact = false,
  selectedTopicId = null,
  highlightedIds = [],
  annotations = [],
  onInspectPage,
  onSelectTopic,
  onAskAboutConcept,
}: VisualComponentRendererProps) {
  const badge = groundingBadge(spec.grounding_mode)
  const pages = Array.from(new Set((spec.source_refs ?? []).map((r) => r.page_number))).sort((a, b) => a - b)

  return (
    <section
      data-visual-component-id={spec.id}
      data-visual-type={spec.visual_type}
      aria-label={spec.accessible_description || spec.title}
      className="space-y-3 rounded-2xl border border-[#ded8ca] bg-[#fcfbf8] p-3.5 sm:p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#ece7dc] pb-2.5">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="rounded-full bg-[#2d3b31] px-2.5 py-0.5 font-mono text-[9.5px] font-medium text-[#fcfbf7]">
              {visualTypeLabel(spec.visual_type)}
            </span>
            <span className={`rounded-full border px-2 py-0.5 font-mono text-[9.5px] ${badge.cls}`}>
              {badge.label}
            </span>
          </div>
          <h4 className="m-0 font-serif text-base font-medium text-[#1f241d] sm:text-lg">
            {spec.title}
          </h4>
          {spec.description && (
            <p className="m-0 text-xs leading-relaxed text-[#55594f]">{spec.description}</p>
          )}
        </div>

        {pages.length > 0 && onInspectPage && (
          <div className="flex flex-wrap items-center gap-1">
            {pages.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => onInspectPage(p)}
                className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#ded8ca] bg-white px-2.5 py-0.5 font-mono text-[10px] text-[#6e3f23] hover:border-[#b85d38]"
              >
                <BookOpenText className="h-3 w-3" />
                <span>p. {p}</span>
              </button>
            ))}
          </div>
        )}
      </div>

      {annotations.length > 0 && (
        <div
          aria-live="polite"
          className="rounded-xl border border-[#e7d8c2] bg-[#faf3e6] px-3 py-2 text-xs text-[#6d4f2a]"
        >
          <span className="font-mono text-[9.5px] font-semibold tracking-[0.06em] text-[#b85d38] uppercase">
            Synchronized Board Cue:{' '}
          </span>
          <span>{annotations[annotations.length - 1]}</span>
        </div>
      )}

      {spec.payload.kind === 'math_plot' && (
        <MathPlotRenderer payload={spec.payload} compact={compact} highlightedIds={highlightedIds} />
      )}
      {spec.payload.kind === 'circuit_diagram' && (
        <CircuitDiagramRenderer payload={spec.payload} compact={compact} highlightedIds={highlightedIds} />
      )}
      {(spec.payload.kind === 'flowchart' || spec.payload.kind === 'process_diagram') && (
        <FlowchartRenderer payload={spec.payload} highlightedIds={highlightedIds} />
      )}
      {spec.payload.kind === 'concept_map' && (
        <ConceptMapRenderer
          payload={spec.payload}
          selectedTopicId={selectedTopicId}
          highlightedIds={highlightedIds}
          onSelectTopic={onSelectTopic}
          onInspectPage={onInspectPage}
          onAskAboutConcept={onAskAboutConcept}
        />
      )}
      {spec.payload.kind === 'comparison_diagram' && (
        <ComparisonDiagramRenderer payload={spec.payload} />
      )}
      {spec.payload.kind === 'labelled_illustration' && (
        <LabelledIllustrationRenderer payload={spec.payload} />
      )}
    </section>
  )
})
