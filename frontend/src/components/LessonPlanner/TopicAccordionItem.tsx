import { useState } from 'react'
import {
  BookMarked,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Eye,
  HelpCircle,
  Lightbulb,
  Sigma,
} from 'lucide-react'
import type { DocumentSection } from '../../types/document'
import type { LessonTopic } from '../../types/lesson'
import { MathRenderer } from '../Math/MathRenderer'
import { RichMathText } from '../Math/RichMathText'
import { SourceRefList } from './SourceRefList'

interface TopicAccordionItemProps {
  topic: LessonTopic
  sections: DocumentSection[]
  expanded: boolean
  isSelectedForStudio: boolean
  onToggleExpand: () => void
  onSelectForStudio: () => void
  onInspectPage: (pageNumber: number) => void
}

export function TopicAccordionItem({
  topic,
  sections,
  expanded,
  isSelectedForStudio,
  onToggleExpand,
  onSelectForStudio,
  onInspectPage,
}: TopicAccordionItemProps) {
  const [revealedHints, setRevealedHints] = useState<Record<string, boolean>>({})
  const [revealedAnswers, setRevealedAnswers] = useState<Record<string, boolean>>({})

  return (
    <article
      className={`rounded-[11px] border transition-colors ${
        isSelectedForStudio
          ? 'border-[#303c32] bg-[#f7f6ef]'
          : 'border-[#e4e0d6] bg-[#fdfcf9]'
      }`}
    >
      <div className="p-4">
        <div className="flex items-start justify-between gap-3">
          <button
            type="button"
            aria-expanded={expanded}
            onClick={onToggleExpand}
            className="flex min-w-0 flex-1 cursor-pointer items-start gap-2.5 border-0 bg-transparent p-0 text-left"
          >
            {expanded ? (
              <ChevronDown className="mt-0.5 h-4 w-4 shrink-0 text-[#a45d40]" />
            ) : (
              <ChevronRight className="mt-0.5 h-4 w-4 shrink-0 text-[#77786e]" />
            )}

            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded bg-[#eae6dc] px-1.5 py-0.5 font-mono text-[10px] text-[#5e5f55]">
                  TOPIC {topic.order_index + 1}
                </span>
                <span className="inline-flex items-center gap-1 font-mono text-[10px] text-[#77786e]">
                  <Clock className="h-3 w-3" />
                  {topic.estimated_minutes} min
                </span>
                <span className="font-mono text-[10px] text-[#77786e]">
                  · {topic.teaching_strategy.approach.replace(/_/g, ' ')}
                </span>
              </div>
              <h4 className="mt-1.5 mb-1 text-base font-semibold tracking-[-0.02em] text-[#262923]">
                {topic.title}
              </h4>
              <p className="m-0 text-xs leading-relaxed text-[#5c5d53]">{topic.summary}</p>
            </div>
          </button>

          <button
            type="button"
            onClick={onSelectForStudio}
            className={`shrink-0 cursor-pointer rounded-[6px] px-3 py-1.5 text-xs font-medium transition-colors ${
              isSelectedForStudio
                ? 'bg-[#303c32] text-[#fffdf6]'
                : 'border border-[#d5cfc0] bg-[#f7f5ef] text-[#2f3930] hover:border-[#303c32]'
            }`}
          >
            {isSelectedForStudio ? 'Selected for Studio' : 'Select Topic'}
          </button>
        </div>

        {topic.source_refs.length > 0 && (
          <div className="mt-2.5 pl-6">
            <SourceRefList
              refs={topic.source_refs}
              sections={sections}
              onInspectPage={onInspectPage}
            />
          </div>
        )}
      </div>

      {expanded && (
        <div className="space-y-4 border-t border-[#ece8de] px-4 pt-4 pb-5">
          {(topic.prerequisites.length > 0 || topic.subtopics.length > 0) && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {topic.prerequisites.length > 0 && (
                <div className="rounded-[8px] border border-[#ebe6da] bg-[#f8f6ef] p-3">
                  <span className="block font-mono text-[10px] tracking-[0.08em] text-[#77786e]">
                    PREREQUISITES
                  </span>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {topic.prerequisites.map((pre) => (
                      <span
                        key={pre}
                        className="rounded-full bg-[#eae6dc] px-2 py-0.5 text-[11px] text-[#464940]"
                      >
                        {pre}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {topic.subtopics.length > 0 && (
                <div className="rounded-[8px] border border-[#ebe6da] bg-[#f8f6ef] p-3">
                  <span className="block font-mono text-[10px] tracking-[0.08em] text-[#77786e]">
                    SUBTOPICS
                  </span>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {topic.subtopics.map((sub) => (
                      <span
                        key={sub}
                        className="rounded-full bg-[#f1ebe1] px-2 py-0.5 text-[11px] text-[#5e4d3b]"
                      >
                        {sub}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {topic.supplementary_guidance && (
            <div className="rounded-[8px] border border-[#e3d9c6] bg-[#faf4e8] p-3">
              <div className="flex items-center gap-1.5 font-mono text-[10px] tracking-[0.08em] text-[#8d5227]">
                <Lightbulb className="h-3.5 w-3.5" />
                <span>SUPPLEMENTARY AI TEACHER GUIDANCE</span>
              </div>
              <p className="mt-1.5 mb-0 text-xs leading-relaxed text-[#574534]">
                {topic.supplementary_guidance}
              </p>
            </div>
          )}

          <div className="rounded-[8px] border border-[#ebe6da] bg-[#fbfaf6] p-3.5">
            <span className="block font-mono text-[10px] tracking-[0.08em] text-[#a35e40]">
              TEACHING STRATEGY
            </span>
            <p className="mt-1 mb-0 text-xs leading-relaxed text-[#393c34]">
              <strong>{topic.teaching_strategy.approach.replace(/_/g, ' ')}:</strong>{' '}
              {topic.teaching_strategy.rationale}
            </p>
            {topic.teaching_strategy.adaptation_notes && (
              <p className="mt-1 mb-0 text-[11px] text-[#6d6e65]">
                Adaptation note: {topic.teaching_strategy.adaptation_notes}
              </p>
            )}
          </div>

          <div>
            <h5 className="mt-0 mb-2 flex items-center gap-1.5 font-mono text-[10px] tracking-[0.1em] text-[#52634f]">
              <CheckCircle2 className="h-3.5 w-3.5" />
              LEARNING OBJECTIVES ({topic.learning_objectives.length})
            </h5>
            <ul className="m-0 space-y-2 pl-0 list-none">
              {topic.learning_objectives.map((obj) => (
                <li
                  key={obj.id}
                  className="flex flex-wrap items-start justify-between gap-2 rounded-[7px] border border-[#ece8de] bg-[#fbfaf6] px-3 py-2"
                >
                  <div className="min-w-0 flex-1 text-xs text-[#2d3029]">
                    <span className="mr-2 rounded bg-[#e8efe6] px-1.5 py-0.5 font-mono text-[9px] uppercase text-[#416640]">
                      {obj.bloom_level}
                    </span>
                    <RichMathText text={obj.description} />
                  </div>
                  <SourceRefList
                    refs={obj.source_refs}
                    sections={sections}
                    onInspectPage={onInspectPage}
                  />
                </li>
              ))}
            </ul>
          </div>

          {topic.key_concepts.length > 0 && (
            <div>
              <h5 className="mt-0 mb-2 flex items-center gap-1.5 font-mono text-[10px] tracking-[0.1em] text-[#a35e40]">
                <BookMarked className="h-3.5 w-3.5" />
                KEY CONCEPTS & DEFINITIONS ({topic.key_concepts.length})
              </h5>
              <div className="space-y-2">
                {topic.key_concepts.map((concept, idx) => (
                  <div
                    key={`${concept.term}-${idx}`}
                    className="rounded-[8px] border border-[#ece8de] bg-[#fbfaf6] p-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <strong className="text-xs font-semibold text-[#262923]">
                        {concept.term}
                      </strong>
                      <SourceRefList
                        refs={concept.source_refs}
                        sections={sections}
                        onInspectPage={onInspectPage}
                      />
                    </div>
                    <p className="mt-1.5 mb-0 text-xs leading-relaxed text-[#3e4138]">
                      <span className="font-mono text-[10px] text-[#52634f]">[From PDF] </span>
                      <RichMathText text={concept.source_definition} />
                    </p>
                    {concept.teacher_explanation && (
                      <p className="mt-1 mb-0 text-xs leading-relaxed text-[#6b5a48]">
                        <span className="font-mono text-[10px] text-[#a35e40]">
                          [AI Teacher]{' '}
                        </span>
                        <RichMathText text={concept.teacher_explanation} />
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {topic.equations.length > 0 && (
            <div>
              <h5 className="mt-0 mb-2 flex items-center gap-1.5 font-mono text-[10px] tracking-[0.1em] text-[#4d594b]">
                <Sigma className="h-3.5 w-3.5" />
                IMPORTANT EQUATIONS ({topic.equations.length})
              </h5>
              <div className="space-y-2">
                {topic.equations.map((eq, idx) => (
                  <div
                    key={`${eq.label}-${idx}`}
                    className="rounded-[8px] border border-[#ece8de] bg-[#fbfaf6] p-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <strong className="text-xs text-[#262923]">{eq.label}</strong>
                      <SourceRefList
                        refs={eq.source_refs}
                        sections={sections}
                        onInspectPage={onInspectPage}
                      />
                    </div>
                    <MathRenderer latex={eq.latex} displayMode compact className="mt-1.5" />
                    <p className="mt-1.5 mb-0 text-xs text-[#5d5f56]">
                      <RichMathText text={eq.meaning} />
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {topic.examples.length > 0 && (
            <div>
              <h5 className="mt-0 mb-2 font-mono text-[10px] tracking-[0.1em] text-[#4d594b]">
                WORKED & ILLUSTRATIVE EXAMPLES ({topic.examples.length})
              </h5>
              <div className="space-y-2">
                {topic.examples.map((ex, idx) => (
                  <div
                    key={`${ex.title}-${idx}`}
                    className="rounded-[8px] border border-[#ece8de] bg-[#fbfaf6] p-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <strong className="text-xs text-[#262923]">{ex.title}</strong>
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono text-[9px] ${
                            ex.is_supplementary_ai_example
                              ? 'bg-[#faecd9] text-[#834d21]'
                              : 'bg-[#e6efe5] text-[#3d643d]'
                          }`}
                        >
                          {ex.is_supplementary_ai_example ? 'Supplementary AI' : 'From PDF'}
                        </span>
                      </div>
                      <SourceRefList
                        refs={ex.source_refs}
                        sections={sections}
                        onInspectPage={onInspectPage}
                      />
                    </div>
                    <p className="mt-1.5 mb-0 text-xs leading-relaxed text-[#4b4d44]">
                      <RichMathText text={ex.walkthrough} />
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {topic.visual_suggestions.length > 0 && (
            <div>
              <h5 className="mt-0 mb-2 flex items-center gap-1.5 font-mono text-[10px] tracking-[0.1em] text-[#4d594b]">
                <Eye className="h-3.5 w-3.5" />
                PLANNED VISUAL EXPLANATIONS ({topic.visual_suggestions.length})
              </h5>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {topic.visual_suggestions.map((vis, idx) => (
                  <div
                    key={`${vis.title}-${idx}`}
                    className="rounded-[8px] border border-[#ece8de] bg-[#fbfaf6] p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="rounded bg-[#eae6dc] px-1.5 py-0.5 font-mono text-[9px] uppercase text-[#5e5f55]">
                        {vis.visual_type.replace(/_/g, ' ')}
                      </span>
                      <SourceRefList
                        refs={vis.source_refs}
                        sections={sections}
                        onInspectPage={onInspectPage}
                      />
                    </div>
                    <p className="mt-1.5 mb-1 text-xs font-semibold text-[#262923]">
                      {vis.title}
                    </p>
                    <p className="m-0 text-[11px] leading-relaxed text-[#5c5d53]">
                      {vis.description}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div>
            <h5 className="mt-0 mb-2 flex items-center gap-1.5 font-mono text-[10px] tracking-[0.1em] text-[#4d594b]">
              <HelpCircle className="h-3.5 w-3.5" />
              CONCEPTUAL CHECKPOINTS ({topic.quiz_questions.length})
            </h5>
            <div className="space-y-2">
              {topic.quiz_questions.map((question) => {
                const showHint = Boolean(revealedHints[question.id])
                const showAnswer = Boolean(revealedAnswers[question.id])
                return (
                  <div
                    key={question.id}
                    className="rounded-[8px] border border-[#ece8de] bg-[#fbfaf6] p-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <p className="m-0 flex-1 text-xs font-medium text-[#262923]">
                        <RichMathText text={question.prompt} />
                      </p>
                      <SourceRefList
                        refs={question.source_refs}
                        sections={sections}
                        onInspectPage={onInspectPage}
                      />
                    </div>

                    {question.options.length > 0 && (
                      <ul className="mt-2 mb-0 space-y-1 pl-4 text-xs text-[#4e5047]">
                        {question.options.map((opt) => (
                          <li key={opt}>{opt}</li>
                        ))}
                      </ul>
                    )}

                    <div className="mt-2.5 flex flex-wrap gap-2">
                      {question.hint && (
                        <button
                          type="button"
                          onClick={() =>
                            setRevealedHints((prev) => ({
                              ...prev,
                              [question.id]: !prev[question.id],
                            }))
                          }
                          className="cursor-pointer rounded border border-[#dedbd1] bg-[#f7f5ef] px-2 py-1 font-mono text-[10px] text-[#5c5d53] hover:bg-[#ece7db]"
                        >
                          {showHint ? 'Hide hint' : 'Show hint'}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() =>
                          setRevealedAnswers((prev) => ({
                            ...prev,
                            [question.id]: !prev[question.id],
                          }))
                        }
                        className="cursor-pointer rounded border border-[#dedbd1] bg-[#f7f5ef] px-2 py-1 font-mono text-[10px] text-[#3d523d] hover:bg-[#e5ede3]"
                      >
                        {showAnswer ? 'Hide answer' : 'Reveal answer'}
                      </button>
                    </div>

                    {showHint && question.hint && (
                      <p className="mt-2 mb-0 rounded bg-[#faf4e8] px-2.5 py-1.5 text-[11px] text-[#784f2a]">
                        Hint: {question.hint}
                      </p>
                    )}

                    {showAnswer && (
                      <div className="mt-2 rounded bg-[#eef4ed] px-2.5 py-2 text-[11px] text-[#2f4b2f]">
                        <p className="m-0 font-semibold">
                          Answer: <RichMathText text={question.expected_answer} />
                        </p>
                        <p className="mt-1 mb-0 text-[#455c45]">
                          <RichMathText text={question.explanation} />
                        </p>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      )}
    </article>
  )
}
