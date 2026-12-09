import { useEffect, useState } from 'react'
import {
  BookOpenText,
  CheckCircle2,
  HelpCircle,
  Lightbulb,
  Loader2,
  Pause,
  Volume2,
} from 'lucide-react'
import type { AudioSegmentPart } from '../../types/audio'
import type { DocumentSection } from '../../types/document'
import type { LectureCheckpointData } from '../../types/lecture'
import type { CitationInspectionTarget } from '../../types/qa'
import { RichMathText } from '../Math/RichMathText'

interface LectureCheckpointCardProps {
  checkpoint: LectureCheckpointData
  sections: DocumentSection[]
  onInspectPage: (pageNumber: number, target?: CitationInspectionTarget) => void
  audioAvailable?: boolean
  playingAudioPart?: AudioSegmentPart | null
  generatingAudio?: boolean
  onPlayQuestionAudio?: () => void
  onPlayExplanationAudio?: () => void
}

function promptTypeLabel(t: LectureCheckpointData['prompt_type']): string {
  switch (t) {
    case 'recall':
      return 'Quick Recall Check'
    case 'predict_result':
      return 'Predict the Result'
    case 'equation_interpretation':
      return 'Equation Interpretation'
    case 'reasoning':
      return 'Guided Reasoning'
    default:
      return 'Conceptual Checkpoint'
  }
}

export function LectureCheckpointCard({
  checkpoint,
  sections,
  onInspectPage,
  audioAvailable = true,
  playingAudioPart = null,
  generatingAudio = false,
  onPlayQuestionAudio,
  onPlayExplanationAudio,
}: LectureCheckpointCardProps) {
  const [selectedChoice, setSelectedChoice] = useState<string | null>(null)
  const [studentDraft, setStudentDraft] = useState('')
  const [showHint, setShowHint] = useState(false)
  const [revealed, setRevealed] = useState(false)

  useEffect(() => {
    setSelectedChoice(null)
    setStudentDraft('')
    setShowHint(false)
    setRevealed(false)
  }, [checkpoint.checkpoint_id])

  const sectionLookup = new Map(sections.map((s) => [s.id, s.title]))

  return (
    <section
      aria-label="Teaching checkpoint"
      className="space-y-3 rounded-2xl border border-[#d7d0be] bg-[#f8f5ec] p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-[#2d3b31] px-2.5 py-0.5 font-mono text-[10px] tracking-[0.08em] text-[#fcfbf7] uppercase">
          <HelpCircle className="h-3 w-3 text-[#f2a679]" />
          {promptTypeLabel(checkpoint.prompt_type)}
        </span>
        <div className="flex flex-wrap items-center gap-2">
          {onPlayQuestionAudio && audioAvailable && (
            <button
              type="button"
              disabled={generatingAudio}
              onClick={onPlayQuestionAudio}
              className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#d6cfc0] bg-white px-2.5 py-0.5 font-mono text-[10px] text-[#2d3b31] hover:border-[#b85d38] disabled:opacity-55"
            >
              {generatingAudio ? (
                <Loader2 className="h-3 w-3 animate-spin text-[#b85d38]" />
              ) : playingAudioPart === 'main' ? (
                <Pause className="h-3 w-3 text-[#b85d38]" />
              ) : (
                <Volume2 className="h-3 w-3 text-[#b85d38]" />
              )}
              <span>
                {playingAudioPart === 'main' ? 'Pause Question' : 'Listen to Question'}
              </span>
            </button>
          )}
          {revealed && (
            <span className="inline-flex items-center gap-1 font-mono text-[10px] text-[#355c37]">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Reasoning Revealed
            </span>
          )}
        </div>
      </div>

      <div className="text-sm leading-relaxed font-medium text-[#1f241d]">
        <RichMathText text={checkpoint.question} />
      </div>

      {checkpoint.choices.length > 0 ? (
        <div role="radiogroup" aria-label="Checkpoint options" className="space-y-2">
          {checkpoint.choices.map((choice, idx) => {
            const active = selectedChoice === choice
            return (
              <button
                key={`${checkpoint.checkpoint_id}-choice-${idx}`}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => setSelectedChoice(choice)}
                className={`flex w-full cursor-pointer items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-left text-xs transition-colors ${
                  active
                    ? 'border-[#2d3b31] bg-[#eef2ee] text-[#1f241d]'
                    : 'border-[#ded8ca] bg-white text-[#3c4036] hover:border-[#b85d38]'
                }`}
              >
                <span className="mt-0.5 shrink-0 font-mono text-[10px] font-semibold text-[#b85d38]">
                  {String.fromCharCode(65 + idx)}.
                </span>
                <span className="min-w-0 flex-1 leading-relaxed">
                  <RichMathText text={choice} inlineOnly />
                </span>
              </button>
            )
          })}
        </div>
      ) : (
        <div>
          <textarea
            rows={2}
            aria-label="Jot down your reasoning before revealing"
            value={studentDraft}
            onChange={(e) => setStudentDraft(e.target.value)}
            placeholder="Think through your answer or equation intuition before checking…"
            className="w-full resize-y rounded-xl border border-[#ded8ca] bg-white px-3 py-2 text-xs text-[#1f241d] placeholder:text-[#8d9084] focus:border-[#b85d38] focus:outline-none"
          />
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 pt-0.5">
        <button
          type="button"
          onClick={() => setRevealed((prev) => !prev)}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#b85d38] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#9c4c2b]"
        >
          <span>{revealed ? 'Hide Explanation' : 'Reveal Explanation'}</span>
        </button>

        {checkpoint.hint && (
          <button
            type="button"
            onClick={() => setShowHint((prev) => !prev)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#4d5247] hover:border-[#b85d38]"
          >
            <Lightbulb className="h-3.5 w-3.5 text-[#a45d40]" />
            <span>{showHint ? 'Hide Hint' : 'Hint'}</span>
          </button>
        )}
      </div>

      {showHint && checkpoint.hint && (
        <div className="rounded-xl border border-[#e7d8c2] bg-[#faf3e6] px-3.5 py-2.5 text-xs leading-relaxed text-[#5a4229]">
          <strong className="font-medium">Hint:</strong> <RichMathText text={checkpoint.hint} />
        </div>
      )}

      {revealed && (
        <div className="space-y-2 rounded-xl border border-[#c9dac7] bg-[#eef5ed] p-3.5 text-xs text-[#1f241d]">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0 flex-1">
              <span className="font-mono text-[10px] font-semibold tracking-[0.06em] text-[#2e5231] uppercase">
                Expected Answer & Key Reasoning
              </span>
              <p className="mt-1 mb-0 leading-relaxed font-medium">
                <RichMathText text={checkpoint.expected_answer} />
              </p>
            </div>
            {onPlayExplanationAudio && audioAvailable && (
              <button
                type="button"
                disabled={generatingAudio}
                onClick={onPlayExplanationAudio}
                className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-full border border-[#b9ceb6] bg-white px-2.5 py-1 font-mono text-[10px] text-[#2e5231] hover:border-[#2d3b31] disabled:opacity-55"
              >
                {generatingAudio ? (
                  <Loader2 className="h-3 w-3 animate-spin text-[#355c37]" />
                ) : playingAudioPart === 'explanation' ? (
                  <Pause className="h-3 w-3 text-[#b85d38]" />
                ) : (
                  <Volume2 className="h-3 w-3 text-[#355c37]" />
                )}
                <span>
                  {playingAudioPart === 'explanation'
                    ? 'Pause Explanation'
                    : 'Listen to Explanation'}
                </span>
              </button>
            )}
          </div>
          <div className="border-t border-[#d8e5d6] pt-2 leading-relaxed text-[#354434]">
            <RichMathText text={checkpoint.explanation} />
          </div>

          {checkpoint.source_refs.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 pt-1">
              {checkpoint.source_refs.map((ref, idx) => {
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
                    className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#c3d5c0] bg-white px-2.5 py-0.5 font-mono text-[10px] text-[#2e5231] hover:border-[#2d3b31]"
                  >
                    <BookOpenText className="h-3 w-3" />
                    <span>
                      Page {ref.page_number}
                      {ref.paragraph_index != null ? ` · ¶${ref.paragraph_index + 1}` : ''}
                    </span>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
