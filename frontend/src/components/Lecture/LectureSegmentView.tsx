import { useState } from 'react'
import {
  AlertTriangle,
  BookOpenText,
  Calculator,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  FileSearch,
  Maximize2,
  MessageSquarePlus,
  Sigma,
  Sparkles,
  Volume2,
} from 'lucide-react'
import type { AudioSegmentPart } from '../../types/audio'
import type { DocumentSection } from '../../types/document'
import type { SyncBoardProjection } from './timelineSyncReducer'
import type {
  LectureGroundingStatus,
  LectureSegment,
  LectureSegmentType,
} from '../../types/lecture'
import type { CitationInspectionTarget } from '../../types/qa'
import { MathRenderer } from '../Math/MathRenderer'
import { RichMathText } from '../Math/RichMathText'
import { VisualComponentRenderer } from '../Visuals/VisualComponentRenderer'
import { LectureCheckpointCard } from './LectureCheckpointCard'

interface LectureSegmentViewProps {
  segment: LectureSegment
  sectionTitle: string
  sections: DocumentSection[]
  isCompleted: boolean
  onToggleComplete: () => void
  onInspectPage: (pageNumber: number, target?: CitationInspectionTarget) => void
  onOpenVisualInWhiteboard?: (visualId: string) => void
  onAskTutorAboutSegment: (prompt: string) => void
  hasAudioReady?: boolean
  audioAvailable?: boolean
  playingAudioPart?: AudioSegmentPart | null
  generatingAudio?: boolean
  syncProjection?: SyncBoardProjection | null
  onContinueCheckpointPause?: () => void
  onSwitchToManualMode?: () => void
  onPlayCheckpointQuestion?: () => void
  onPlayCheckpointExplanation?: () => void
}

function segmentTypeLabel(t: LectureSegmentType): string {
  return t.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

function groundingBadge(status: LectureGroundingStatus): { label: string; cls: string } {
  switch (status) {
    case 'directly_supported':
      return {
        label: 'Directly Supported by PDF',
        cls: 'bg-[#eef5ed] border-[#cedcc9] text-[#2e5231]',
      }
    case 'derived':
      return {
        label: 'Derived from PDF Equations',
        cls: 'bg-[#edf2f7] border-[#cfdbe6] text-[#2c465c]',
      }
    case 'supplementary':
      return {
        label: 'Supplementary Teaching Note',
        cls: 'bg-[#faf3e6] border-[#e7d6be] text-[#84531d]',
      }
    default:
      return {
        label: 'Insufficient PDF Evidence',
        cls: 'bg-[#fbefed] border-[#e6c4be] text-[#8f2e24]',
      }
  }
}

export function LectureSegmentView({
  segment,
  sectionTitle,
  sections,
  isCompleted,
  onToggleComplete,
  onInspectPage,
  onOpenVisualInWhiteboard,
  onAskTutorAboutSegment,
  hasAudioReady = false,
  audioAvailable = true,
  playingAudioPart = null,
  generatingAudio = false,
  syncProjection = null,
  onContinueCheckpointPause,
  onSwitchToManualMode,
  onPlayCheckpointQuestion,
  onPlayCheckpointExplanation,
}: LectureSegmentViewProps) {
  const [showEvidencePassages, setShowEvidencePassages] = useState(false)
  const gBadge = groundingBadge(segment.grounding_status)
  const sectionLookup = new Map(sections.map((s) => [s.id, s.title]))
  const durationLabel =
    segment.estimated_duration_seconds >= 60
      ? `~${Math.max(1, Math.round(segment.estimated_duration_seconds / 60))} min`
      : `~${segment.estimated_duration_seconds}s`

  return (
    <article
      aria-label={segment.heading}
      className="space-y-5 rounded-2xl border border-[#dcd6c7] bg-[#fcfbf8] p-5 shadow-[0_18px_42px_rgba(45,42,33,0.06)] sm:p-7"
    >
      {/* Top Meta Strip */}
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#ece7dc] pb-4">
        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="rounded-full bg-[#2d3b31] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[#fcfbf7]">
              {segmentTypeLabel(segment.segment_type)}
            </span>
            <span className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] ${gBadge.cls}`}>
              {gBadge.label}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-[#f4f1e8] px-2 py-0.5 font-mono text-[10px] text-[#5c6155]">
              <Clock className="h-3 w-3" />
              {durationLabel}
            </span>
            {hasAudioReady && (
              <span className="inline-flex items-center gap-1 rounded-full border border-[#cedcc9] bg-[#eef5ed] px-2 py-0.5 font-mono text-[10px] text-[#2e5231]">
                <Volume2 className="h-3 w-3" />
                Audio Ready
              </span>
            )}
          </div>

          <p className="m-0 font-mono text-[10px] tracking-[0.08em] text-[#7a7e72] uppercase">
            {sectionTitle}
          </p>
          <h3 className="m-0 font-serif text-xl leading-snug font-medium text-[#1f241d] sm:text-2xl">
            {segment.heading}
          </h3>
        </div>

        <button
          type="button"
          onClick={onToggleComplete}
          aria-pressed={isCompleted}
          className={`inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
            isCompleted
              ? 'border-[#355c37] bg-[#eef5ed] text-[#2e5231]'
              : 'border-[#ded8ca] bg-white text-[#4d5247] hover:border-[#2d3b31]'
          }`}
        >
          <Check className="h-3.5 w-3.5" />
          <span>{isCompleted ? 'Completed' : 'Mark Complete'}</span>
        </button>
      </div>

      {segment.grounding_note && (
        <div className="rounded-xl border border-[#e7d8c2] bg-[#faf3e6] px-3.5 py-2 text-xs text-[#6d4f2a]">
          {segment.grounding_note}
        </div>
      )}

      {/* Editorial Teaching Narrative */}
      <div className="max-w-[74ch] space-y-3 text-[15px] leading-[1.72] text-[#262a23]">
        {segment.body
          .split(/\n{2,}/)
          .filter((para) => para.trim())
          .map((para, idx) => {
            const visible = !syncProjection?.isSynchronized || syncProjection.revealedParagraphIndices.has(idx)
            if (!visible) return null
            const isActivePara =
              syncProjection?.isSynchronized &&
              syncProjection.activePrimaryCue?.content_ref.target_kind === 'paragraph' &&
              syncProjection.activePrimaryCue.content_ref.target_index === idx
            return (
              <p
                key={idx}
                className={`m-0 rounded-lg transition-colors ${
                  isActivePara ? 'bg-[#f8f3eb] px-2.5 py-1.5' : ''
                }`}
              >
                <RichMathText text={para.trim()} />
              </p>
            )
          })}
      </div>

      {/* Key Teaching Points */}
      {segment.key_points.length > 0 &&
        (!syncProjection?.isSynchronized ||
          syncProjection.revealedKeyPointIndices.size > 0) && (
        <div className="rounded-xl border border-[#e3ddd0] bg-[#f8f6f0] p-4">
          <span className="mb-2 block font-mono text-[10px] font-semibold tracking-[0.08em] text-[#355c37] uppercase">
            Key Takeaways in This Step
          </span>
          <ul className="m-0 space-y-1.5 pl-4 text-sm leading-relaxed text-[#2d3129]">
            {segment.key_points.map((pt, idx) => {
              if (syncProjection?.isSynchronized && !syncProjection.revealedKeyPointIndices.has(idx)) {
                return null
              }
              return (
                <li key={idx}>
                  <RichMathText text={pt} />
                </li>
              )
            })}
          </ul>
        </div>
      )}

      {/* Formal Equations & Variable Glossary */}
      {segment.equations.length > 0 &&
        (!syncProjection?.isSynchronized ||
          syncProjection.revealedEquationIndices.size > 0 ||
          syncProjection.highlightedEquationIndices.size > 0) && (
        <div className="space-y-3">
          <div className="flex items-center gap-1.5 font-mono text-[10px] tracking-[0.08em] text-[#6d7064] uppercase">
            <Sigma className="h-3.5 w-3.5 text-[#355c37]" />
            <span>Mathematical Relationships ({segment.equations.length})</span>
          </div>

          {segment.equations.map((eq, idx) => {
            if (
              syncProjection?.isSynchronized &&
              !syncProjection.revealedEquationIndices.has(idx) &&
              !syncProjection.highlightedEquationIndices.has(idx)
            ) {
              return null
            }
            const isEqHighlighted =
              Boolean(syncProjection?.highlightedEquationIndices.has(idx)) ||
              (syncProjection?.activePrimaryCue?.content_ref.target_kind === 'equation' &&
                syncProjection.activePrimaryCue.content_ref.target_index === idx)
            return (
            <div
              key={`${eq.equation_id ?? eq.label}-${idx}`}
              data-equation-highlighted={isEqHighlighted ? 'true' : 'false'}
              className={`space-y-2.5 rounded-2xl border p-4 transition-all ${
                isEqHighlighted
                  ? 'border-[#b85d38] bg-[#fdf7f2] shadow-[0_0_0_2px_rgba(184,93,56,0.12)]'
                  : 'border-[#ded8ca] bg-white'
              }`}
            >
              {isEqHighlighted && (
                <span className="inline-block rounded-full bg-[#b85d38] px-2 py-0.5 font-mono text-[9.5px] font-medium text-white uppercase">
                  Highlighted in Audio Narration
                </span>
              )}
              <MathRenderer
                latex={eq.latex}
                displayMode
                label={eq.label}
                number={eq.number || `${idx + 1}`}
              />

              {eq.interpretation && (
                <p className="m-0 text-xs leading-relaxed text-[#3c4037]">
                  <RichMathText text={eq.interpretation} />
                </p>
              )}

              {eq.assumptions.length > 0 && (
                <p className="m-0 text-[11px] text-[#6d4f2a]">
                  <strong>Assumptions:</strong>{' '}
                  {eq.assumptions.map((a, aIdx) => (
                    <span key={aIdx}>
                      {aIdx > 0 ? ' · ' : ''}
                      <RichMathText text={a} inlineOnly />
                    </span>
                  ))}
                </p>
              )}

              {eq.variables.length > 0 && (
                <div className="overflow-x-auto rounded-lg border border-[#ebe6da] bg-[#fcfbf7]">
                  <table className="w-full border-collapse text-left text-[11px]">
                    <thead>
                      <tr className="border-b border-[#ebe6da] font-mono text-[9px] text-[#787c70] uppercase">
                        <th className="px-2.5 py-1.5">Symbol</th>
                        <th className="px-2.5 py-1.5">Quantity</th>
                        <th className="px-2.5 py-1.5">Meaning</th>
                        <th className="px-2.5 py-1.5">Unit</th>
                      </tr>
                    </thead>
                    <tbody>
                      {eq.variables.map((v, vIdx) => (
                        <tr key={vIdx} className="border-b border-[#f1ede3] last:border-b-0">
                          <td className="px-2.5 py-1.5 font-medium text-[#1f241d]">
                            <MathRenderer latex={v.symbol} displayMode={false} />
                          </td>
                          <td className="px-2.5 py-1.5 font-medium text-[#2d3129]">{v.name}</td>
                          <td className="px-2.5 py-1.5 text-[#4d5247]">
                            <RichMathText text={v.meaning} inlineOnly />
                          </td>
                          <td className="px-2.5 py-1.5 font-mono text-[10px] text-[#6d7064]">
                            {v.unit || '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {eq.source_refs.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {eq.source_refs.map((ref, rIdx) => (
                    <button
                      key={rIdx}
                      type="button"
                      onClick={() =>
                        onInspectPage(ref.page_number, {
                          pageNumber: ref.page_number,
                          evidenceId: ref.evidence_id ?? null,
                          paragraphIndex: ref.paragraph_index ?? null,
                          startOffset: ref.start_offset ?? null,
                          endOffset: ref.end_offset ?? null,
                          excerpt: ref.quote_snippet || null,
                          sectionTitle: ref.section_id ? sectionLookup.get(ref.section_id) ?? null : null,
                        })
                      }
                      className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#ded8ca] bg-[#f8f6f0] px-2 py-0.5 font-mono text-[10px] text-[#5c5345] hover:border-[#b85d38]"
                    >
                      <BookOpenText className="h-3 w-3 text-[#b85d38]" />
                      <span>p. {ref.page_number}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
            )
          })}
        </div>
      )}

      {/* Ordered Mathematical Derivation Steps */}
      {segment.derivation_steps.length > 0 &&
        (!syncProjection?.isSynchronized || syncProjection.revealedDerivationIndices.size > 0) && (
        <div className="space-y-3">
          <div className="flex items-center gap-1.5 font-mono text-[10px] tracking-[0.08em] text-[#6d7064] uppercase">
            <Calculator className="h-3.5 w-3.5 text-[#b85d38]" />
            <span>Step-by-Step Derivation ({segment.derivation_steps.length} steps)</span>
          </div>

          <ol className="m-0 space-y-2.5 pl-0 list-none">
            {segment.derivation_steps.map((step, dIdx) => {
              if (syncProjection?.isSynchronized && !syncProjection.revealedDerivationIndices.has(dIdx)) {
                return null
              }
              const activeStep =
                syncProjection?.activePrimaryCue?.content_ref.target_kind === 'derivation_step' &&
                syncProjection.activePrimaryCue.content_ref.target_index === dIdx
              return (
              <li
                key={step.step_number}
                className={`space-y-2 rounded-xl border p-4 transition-all ${
                  activeStep
                    ? 'border-[#b85d38] bg-[#fdf7f2] shadow-[0_0_0_2px_rgba(184,93,56,0.12)]'
                    : 'border-[#ded8ca] bg-white'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#2d3b31] font-mono text-[11px] font-semibold text-[#fcfbf7]">
                      {step.step_number}
                    </span>
                    <span className="text-sm font-medium text-[#1f241d]">{step.title}</span>
                  </div>
                  {step.transformation_or_assumption && (
                    <span className="rounded-full border border-[#d9d2c3] bg-[#f8f6f0] px-2.5 py-0.5 font-mono text-[10px] text-[#5c5345]">
                      {step.transformation_or_assumption}
                    </span>
                  )}
                </div>

                {step.latex && <MathRenderer latex={step.latex} displayMode compact />}

                <p className="m-0 text-xs leading-relaxed text-[#3c4037]">
                  <RichMathText text={step.explanation} />
                </p>
              </li>
              )
            })}
          </ol>
        </div>
      )}

      {/* Worked Example Card */}
      {segment.worked_example && (
        <section
          aria-label={segment.worked_example.title}
          className="space-y-3 rounded-2xl border border-[#d7d0be] bg-white p-4 sm:p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ece7dc] pb-2.5">
            <h4 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
              {segment.worked_example.title}
            </h4>
            <span
              className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] ${
                segment.worked_example.is_illustrative
                  ? 'border-[#e7d6be] bg-[#faf3e6] text-[#84531d]'
                  : 'border-[#cedcc9] bg-[#eef5ed] text-[#2e5231]'
              }`}
            >
              {segment.worked_example.is_illustrative
                ? 'Illustrative Example (Practice Values)'
                : 'Worked Example Grounded in PDF'}
            </span>
          </div>

          <div className="rounded-xl border border-[#ebe6da] bg-[#f8f6f0] p-3 text-xs leading-relaxed text-[#262a23]">
            <RichMathText text={segment.worked_example.problem_statement} />
          </div>

          <ol className="m-0 space-y-2 pl-5 text-xs leading-relaxed text-[#2d3129]">
            {segment.worked_example.solution_steps.map((solStep, idx) => {
              if (syncProjection?.isSynchronized && !syncProjection.revealedExampleStepIndices.has(idx)) {
                return null
              }
              return (
                <li key={idx}>
                  <RichMathText text={solStep} />
                </li>
              )
            })}
          </ol>

          {segment.worked_example.final_result && (
            <div className="rounded-xl border border-[#c9dac7] bg-[#eef5ed] px-3.5 py-2.5 text-xs font-medium text-[#213a23]">
              <strong>Result:</strong> <RichMathText text={segment.worked_example.final_result} />
            </div>
          )}

          {segment.worked_example.takeaway && (
            <p className="m-0 text-xs text-[#55594f]">
              <Sparkles className="mr-1 inline h-3.5 w-3.5 text-[#b85d38]" />
              <RichMathText text={segment.worked_example.takeaway} />
            </p>
          )}
        </section>
      )}

      {/* Embedded Day 12 Visual Demonstration */}
      {segment.visual_demonstration &&
        (!syncProjection?.isSynchronized || syncProjection.visualRevealed) && (
        <section
          aria-label={`Visual demonstration: ${segment.visual_demonstration.title}`}
          className="space-y-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#dce4dc] bg-[#f1f6f1] px-4 py-3 text-xs text-[#263827]">
            <div className="min-w-0 flex-1 space-y-1">
              <span className="block font-mono text-[10px] font-semibold tracking-[0.06em] text-[#355c37] uppercase">
                Visual Demonstration · What to Observe
              </span>
              <p className="m-0 leading-relaxed">
                <RichMathText text={segment.visual_demonstration.what_to_observe} />
              </p>
            </div>

            {onOpenVisualInWhiteboard && (
              <button
                type="button"
                onClick={() =>
                  onOpenVisualInWhiteboard(segment.visual_demonstration!.visual_id)
                }
                className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
              >
                <Maximize2 className="h-3.5 w-3.5 text-[#f2a679]" />
                <span>Open in Full Whiteboard</span>
              </button>
            )}
          </div>

          {segment.visual_demonstration.visual_spec ? (
            <VisualComponentRenderer
              spec={segment.visual_demonstration.visual_spec}
              highlightedIds={syncProjection?.highlightedComponentIds}
              annotations={syncProjection?.boardAnnotations}
              onInspectPage={(pg) => onInspectPage(pg)}
              onAskAboutConcept={(lbl) =>
                onAskTutorAboutSegment(`Explain how "${lbl}" behaves in this visual.`)
              }
            />
          ) : (
            <div className="rounded-xl border border-dashed border-[#dcd6c7] bg-[#f8f6f0] p-4 text-xs text-[#5c6155]">
              Visual <strong>{segment.visual_demonstration.title}</strong> is linked (`
              {segment.visual_demonstration.visual_id}`). Open in Full Whiteboard to inspect interactively.
            </div>
          )}

          {segment.visual_demonstration.key_points.length > 0 && (
            <ul className="m-0 flex flex-wrap gap-2 pl-0 list-none">
              {segment.visual_demonstration.key_points.map((kp, idx) => (
                <li
                  key={idx}
                  className="rounded-lg border border-[#e3ddd0] bg-white px-2.5 py-1 text-[11px] text-[#3c4037]"
                >
                  <RichMathText text={kp} inlineOnly />
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {/* Synchronized Checkpoint Pause Prompt */}
      {syncProjection?.checkpointPauseCue && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#b85d38]/50 bg-[#fdf5ef] px-4 py-3 text-xs text-[#6e331b]"
        >
          <span>
            <strong>Paused at Checkpoint:</strong> Review the prompt below before continuing. Answers remain hidden until you reveal them.
          </span>
          {onContinueCheckpointPause && (
            <button
              type="button"
              onClick={onContinueCheckpointPause}
              className="cursor-pointer rounded-xl bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
            >
              Continue Lecture
            </button>
          )}
        </div>
      )}

      {/* Teaching Checkpoint */}
      {segment.checkpoint && (
        <LectureCheckpointCard
          checkpoint={segment.checkpoint}
          sections={sections}
          onInspectPage={onInspectPage}
          audioAvailable={audioAvailable}
          playingAudioPart={playingAudioPart}
          generatingAudio={generatingAudio}
          onPlayQuestionAudio={onPlayCheckpointQuestion}
          onPlayExplanationAudio={onPlayCheckpointExplanation}
        />
      )}

      {/* Hint to view all staged items in Manual Classroom anytime */}
      {syncProjection?.isSynchronized &&
        (segment.equations.length > syncProjection.revealedEquationIndices.size ||
          segment.derivation_steps.length > syncProjection.revealedDerivationIndices.size ||
          (segment.visual_demonstration && !syncProjection.visualRevealed)) &&
        onSwitchToManualMode && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed border-[#ded8ca] bg-[#f8f6f0] px-4 py-2.5 text-xs text-[#5c6155]">
            <span>
              Synchronized classroom reveals equations, steps, and visuals as narration reaches them.
            </span>
            <button
              type="button"
              onClick={onSwitchToManualMode}
              className="cursor-pointer font-mono text-[10px] font-medium text-[#2d3b31] underline"
            >
              Show all now (Manual Mode)
            </button>
          </div>
        )}

      {/* Common Misunderstandings */}
      {segment.common_misunderstandings.length > 0 && (
        <div className="rounded-xl border border-[#ebd7b8] bg-[#faf3e6] p-4 text-xs text-[#6e4720]">
          <div className="mb-1.5 flex items-center gap-1.5 font-mono text-[10px] font-semibold tracking-[0.06em] uppercase">
            <AlertTriangle className="h-3.5 w-3.5 text-[#b06d27]" />
            <span>Common Pitfalls to Watch For</span>
          </div>
          <ul className="m-0 space-y-1 pl-4 leading-relaxed">
            {segment.common_misunderstandings.map((item, idx) => (
              <li key={idx}>
                <RichMathText text={item} />
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Bottom Grounding & Tutor Action Footer */}
      <div className="flex flex-col gap-3 border-t border-[#ece7dc] pt-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            {segment.source_refs.map((ref, idx) => {
              const secTitle = ref.section_id ? sectionLookup.get(ref.section_id) : undefined
              return (
                <button
                  key={`${ref.page_number}-${ref.evidence_id ?? idx}`}
                  type="button"
                  onClick={() =>
                    onInspectPage(ref.page_number, {
                      pageNumber: ref.page_number,
                      evidenceId: ref.evidence_id ?? null,
                      paragraphIndex: ref.paragraph_index ?? null,
                      startOffset: ref.start_offset ?? null,
                      endOffset: ref.end_offset ?? null,
                      excerpt: ref.quote_snippet || null,
                      sectionTitle: secTitle ?? null,
                    })
                  }
                  className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#d9d2c3] bg-[#f4efe4] px-2.5 py-0.5 font-mono text-[10px] text-[#5c5345] hover:border-[#b85d38] hover:text-[#7c3d23]"
                >
                  <BookOpenText className="h-3 w-3 text-[#b85d38]" />
                  <span>
                    Page {ref.page_number}
                    {ref.paragraph_index != null ? ` · ¶${ref.paragraph_index + 1}` : ''}
                  </span>
                </button>
              )
            })}

            {segment.evidence_excerpts.length > 0 && (
              <button
                type="button"
                onClick={() => setShowEvidencePassages((prev) => !prev)}
                className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#ded8ca] bg-white px-2.5 py-0.5 font-mono text-[10px] text-[#4d5247] hover:border-[#2d3b31]"
              >
                <FileSearch className="h-3 w-3 text-[#355c37]" />
                <span>
                  {showEvidencePassages
                    ? 'Hide PDF Excerpts'
                    : `Evidence Passages (${segment.evidence_excerpts.length})`}
                </span>
                {showEvidencePassages ? (
                  <ChevronUp className="h-3 w-3" />
                ) : (
                  <ChevronDown className="h-3 w-3" />
                )}
              </button>
            )}
          </div>

          <button
            type="button"
            onClick={() =>
              onAskTutorAboutSegment(
                `Explain "${segment.heading}" in detail and clarify its key equations or derivation.`,
              )
            }
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#cfd9cf] bg-[#eef5ed] px-3 py-1.5 text-xs font-medium text-[#2d3b31] hover:border-[#2d3b31]"
          >
            <MessageSquarePlus className="h-3.5 w-3.5 text-[#355c37]" />
            <span>Ask Tutor About This Step</span>
          </button>
        </div>

        {showEvidencePassages && segment.evidence_excerpts.length > 0 && (
          <div className="space-y-1.5 rounded-xl border border-[#e3ddd0] bg-[#f8f6f0] p-3">
            {segment.evidence_excerpts.map((ev) => (
              <div
                key={ev.evidence_id}
                className="rounded-lg border border-[#e9e4d7] bg-white px-3 py-2 text-[11px] text-[#3c4037]"
              >
                <div className="flex items-center justify-between gap-2 font-mono text-[10px] text-[#787c70]">
                  <span>
                    Page {ev.page_number} · Paragraph {ev.paragraph_index + 1} · {ev.evidence_id}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      onInspectPage(ev.page_number, {
                        pageNumber: ev.page_number,
                        evidenceId: ev.evidence_id,
                        paragraphIndex: ev.paragraph_index,
                        startOffset: ev.start_offset,
                        endOffset: ev.end_offset,
                        excerpt: ev.excerpt,
                      })
                    }
                    className="cursor-pointer font-medium text-[#b85d38] underline"
                  >
                    Open Passage
                  </button>
                </div>
                <p className="mt-1 mb-0 leading-relaxed">{ev.excerpt}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </article>
  )
}
