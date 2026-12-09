import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Compass,
  Lightbulb,
  Loader2,
  MessageSquarePlus,
  RefreshCw,
  Search,
  Sparkles,
} from 'lucide-react'
import { askDocumentQuestion } from '../../api/ai'
import type { DocumentDetail, DocumentSection } from '../../types/document'
import type { LessonPlan, LessonTopic } from '../../types/lesson'
import type { ConversationTurn, GroundedAnswerResponse } from '../../types/qa'
import { SourceRefList } from '../LessonPlanner/SourceRefList'
import type { BoardFrame } from './whiteboardSteps'

interface TutorPanelProps {
  document: DocumentDetail
  lesson: LessonPlan
  activeTopic: LessonTopic
  sections: DocumentSection[]
  frames: BoardFrame[]
  activeStepIndex: number
  generating: boolean
  onSelectTopic: (topicId: string) => void
  onSelectStep: (index: number) => void
  onInspectPage: (pageNumber: number) => void
  onFocusRegenerate: (question: string) => Promise<void>
}

export function TutorPanel({
  document,
  lesson,
  activeTopic,
  sections,
  frames,
  activeStepIndex,
  generating,
  onSelectTopic,
  onSelectStep,
  onInspectPage,
  onFocusRegenerate,
}: TutorPanelProps) {
  const [followUp, setFollowUp] = useState('')
  const [submittedQuery, setSubmittedQuery] = useState('')
  const [askingAI, setAskingAI] = useState(false)
  const [qaAnswer, setQaAnswer] = useState<GroundedAnswerResponse | null>(null)
  const [qaError, setQaError] = useState('')
  const [qaHistory, setQaHistory] = useState<ConversationTurn[]>([])

  useEffect(() => {
    setQaAnswer(null)
    setQaError('')
    setQaHistory([])
    setSubmittedQuery('')
  }, [document.document_id])

  const queryMatches = useMemo(() => {
    const q = submittedQuery.trim().toLowerCase()
    if (!q) return { matchingPages: [] as number[], matchingTopics: [] as LessonTopic[] }

    const matchingPages = document.pages
      .filter((page) => page.text.toLowerCase().includes(q))
      .map((page) => page.page_number)
      .slice(0, 6)

    const matchingTopics = lesson.topics.filter((topic) =>
      `${topic.title} ${topic.summary} ${topic.supplementary_guidance} ${topic.key_concepts
        .map((c) => `${c.term} ${c.source_definition} ${c.teacher_explanation}`)
        .join(' ')}`
        .toLowerCase()
        .includes(q),
    )

    return { matchingPages, matchingTopics }
  }, [submittedQuery, document.pages, lesson.topics])

  function handleLocalLookup() {
    if (!followUp.trim()) return
    setSubmittedQuery(followUp.trim())
  }

  async function runGroundedAsk(questionText?: string) {
    const q = (questionText ?? followUp).trim()
    if (!q || askingAI) return
    setAskingAI(true)
    setQaError('')
    try {
      const response = await askDocumentQuestion({
        document_id: document.document_id,
        question: q,
        lesson_id: lesson.lesson_id,
        topic_id: activeTopic.id,
        conversation_history: qaHistory,
      })
      setQaAnswer(response)
      setQaHistory((prev) =>
        [
          ...prev,
          { role: 'user' as const, content: q },
          { role: 'assistant' as const, content: response.main_explanation },
        ].slice(-6),
      )
    } catch (err) {
      setQaError(
        err instanceof Error
          ? err.message
          : 'Failed to retrieve a grounded explanation from the AI provider.',
      )
    } finally {
      setAskingAI(false)
    }
  }

  function handleAskSubmit(event: FormEvent) {
    event.preventDefault()
    void runGroundedAsk()
  }

  return (
    <aside
      aria-label="AI Tutor and Lesson Navigation"
      className="flex flex-col gap-4"
    >
      {/* Active Tutor Explanation Card */}
      <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_14px_38px_rgba(45,42,33,0.05)]">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[#ece7dc] pb-3">
          <div>
            <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#b85d38] uppercase">
              AI TUTOR EXPLANATION
            </p>
            <h3 className="mt-1 mb-0 font-serif text-lg font-medium text-[#1f241d]">
              How we approach this concept
            </h3>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full bg-[#f4f1e8] px-2.5 py-1 font-mono text-[10px] text-[#5c6155]">
            <Clock className="h-3 w-3" />
            {activeTopic.estimated_minutes} min
          </span>
        </div>

        <div className="space-y-3 text-xs leading-relaxed text-[#3c4037]">
          <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3.5">
            <span className="flex items-center gap-1.5 font-mono text-[10px] text-[#436b4f] uppercase">
              <Compass className="h-3.5 w-3.5" />
              Pedagogical Strategy · {activeTopic.teaching_strategy.approach.replace(/_/g, ' ')}
            </span>
            <p className="mt-1.5 mb-0">{activeTopic.teaching_strategy.rationale}</p>
          </div>

          {activeTopic.supplementary_guidance && (
            <div className="rounded-xl border border-[#e7d8c2] bg-[#faf3e6] p-3.5 text-[#5a4229]">
              <span className="flex items-center gap-1.5 font-mono text-[10px] text-[#9b5b2a] uppercase">
                <Lightbulb className="h-3.5 w-3.5" />
                Teacher Note (Supplementary)
              </span>
              <p className="mt-1.5 mb-0">{activeTopic.supplementary_guidance}</p>
            </div>
          )}

          {activeTopic.source_refs.length > 0 && (
            <div className="pt-1">
              <span className="mb-1.5 block font-mono text-[10px] text-[#7a7e72] uppercase">
                Grounded PDF References
              </span>
              <SourceRefList
                refs={activeTopic.source_refs}
                sections={sections}
                onInspectPage={onInspectPage}
              />
            </div>
          )}
        </div>
      </section>

      {/* Follow-up Question / Redirect Tutor */}
      <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_14px_38px_rgba(45,42,33,0.05)]">
        <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#7a7e72] uppercase">
          ASK OR INTERRUPT
        </p>
        <h3 className="mt-1 mb-2 font-serif text-base font-medium text-[#1f241d]">
          Ask a follow-up question
        </h3>

        <form onSubmit={handleAskSubmit} className="space-y-2.5">
          <div className="relative">
            <input
              type="text"
              aria-label="Ask a follow-up question"
              value={followUp}
              onChange={(e) => setFollowUp(e.target.value)}
              placeholder="e.g., Explain emitter stability or collector bias…"
              className="w-full rounded-xl border border-[#ded8ca] bg-[#f8f6f0] py-2 pr-3 pl-9 text-xs text-[#1f241d] placeholder:text-[#8d9084] focus:border-[#b85d38] focus:bg-white focus:outline-none"
            />
            <MessageSquarePlus className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[#8d9084]" />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="submit"
              disabled={!followUp.trim() || askingAI}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] disabled:cursor-not-allowed disabled:opacity-45"
            >
              {askingAI ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Grounding…</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-3.5 w-3.5 text-[#f2a679]" />
                  <span>Ask AI Tutor</span>
                </>
              )}
            </button>

            <button
              type="button"
              disabled={!followUp.trim()}
              onClick={handleLocalLookup}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#ded8ca] bg-[#f6f3eb] px-3 py-1.5 text-xs font-medium text-[#2d3129] hover:border-[#2d3b31]/40 disabled:cursor-not-allowed disabled:opacity-45"
            >
              <Search className="h-3.5 w-3.5" />
              <span>Find in Lesson & PDF</span>
            </button>

            <button
              type="button"
              disabled={!followUp.trim() || generating}
              onClick={() => void onFocusRegenerate(followUp.trim())}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#4d5247] hover:border-[#b85d38] disabled:cursor-not-allowed disabled:opacity-45"
            >
              <span>{generating ? 'Updating lesson…' : 'Refocus Lesson'}</span>
            </button>
          </div>
        </form>

        {qaError && (
          <div
            role="alert"
            className="mt-3 rounded-xl border border-[#e3c3be] bg-[#fbefed] p-3 text-xs text-[#8f2e24]"
          >
            <div className="flex items-start gap-2">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#9c3227]" />
              <div className="min-w-0 flex-1">
                <p className="m-0 leading-relaxed">{qaError}</p>
                {followUp.trim() && !askingAI && (
                  <button
                    type="button"
                    onClick={() => void runGroundedAsk()}
                    className="mt-2 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-white px-2.5 py-1 text-[11px] font-medium text-[#7c231a] hover:bg-[#f7dedb]"
                  >
                    <RefreshCw className="h-3 w-3" />
                    <span>Retry Answer</span>
                  </button>
                )}
              </div>
            </div>
          </div>
        )}

        {qaAnswer && (
          <div
            role="status"
            aria-label="Grounded AI Tutor Answer"
            className="mt-3 space-y-2.5 rounded-xl border border-[#dcd6c7] bg-[#f8f6f0] p-3.5 text-xs text-[#262b23]"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[10px] ${
                  qaAnswer.grounding_status === 'grounded'
                    ? 'bg-[#e6f0e6] text-[#2e5831]'
                    : qaAnswer.grounding_status === 'partially_grounded'
                      ? 'bg-[#faf0df] text-[#84531d]'
                      : 'bg-[#f4ece4] text-[#7a4b2b]'
                }`}
              >
                <CheckCircle2 className="h-3 w-3" />
                {qaAnswer.grounding_status === 'grounded'
                  ? 'Grounded in PDF'
                  : qaAnswer.grounding_status === 'partially_grounded'
                    ? 'Partially Grounded'
                    : 'Not Found in PDF'}
              </span>

              <span className="font-mono text-[10px] text-[#787c70]">
                {qaAnswer.retrieval.pages_retrieved.length > 0
                  ? `Retrieved p. ${qaAnswer.retrieval.pages_retrieved.join(', ')}`
                  : '0 matching pages'}
              </span>
            </div>

            <p className="m-0 leading-relaxed text-[#1f241d]">{qaAnswer.main_explanation}</p>

            {qaAnswer.supplementary_explanation && (
              <div className="rounded-lg border border-[#e7d8c2] bg-[#faf3e6] px-3 py-2 text-[11px] text-[#5a4229]">
                <span className="block font-mono text-[9px] text-[#9b5b2a] uppercase">
                  Supplementary Intuition
                </span>
                <p className="mt-0.5 mb-0 leading-relaxed">
                  {qaAnswer.supplementary_explanation}
                </p>
              </div>
            )}

            {qaAnswer.equations.length > 0 && (
              <div className="space-y-1.5">
                {qaAnswer.equations.map((eq, idx) => (
                  <div
                    key={`${eq.label}-${idx}`}
                    className="rounded-lg border border-[#e3ddd0] bg-white px-2.5 py-2"
                  >
                    <span className="block font-medium text-[11px] text-[#1f241d]">
                      {eq.label}
                    </span>
                    <code className="mt-0.5 block overflow-x-auto font-mono text-[11px] text-[#2d3b31]">
                      {eq.latex}
                    </code>
                  </div>
                ))}
              </div>
            )}

            {qaAnswer.source_refs.length > 0 && (
              <div className="pt-0.5">
                <SourceRefList
                  refs={qaAnswer.source_refs}
                  sections={sections}
                  onInspectPage={onInspectPage}
                />
              </div>
            )}

            {qaAnswer.follow_up_suggestions.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {qaAnswer.follow_up_suggestions.slice(0, 3).map((sug) => (
                  <button
                    key={sug}
                    type="button"
                    onClick={() => {
                      setFollowUp(sug)
                      void runGroundedAsk(sug)
                    }}
                    className="cursor-pointer rounded-full border border-[#ded8ca] bg-white px-2.5 py-0.5 text-[10px] text-[#4d5247] hover:border-[#b85d38] hover:text-[#1f241d]"
                  >
                    {sug}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {submittedQuery && (
          <div className="mt-3 rounded-xl border border-[#e7e2d5] bg-[#f8f6f0] p-3 text-xs">
            <p className="m-0 font-medium text-[#1f241d]">
              Grounded lookup for &ldquo;{submittedQuery}&rdquo;:
            </p>
            {queryMatches.matchingTopics.length === 0 &&
            queryMatches.matchingPages.length === 0 ? (
              <p className="mt-1 mb-0 text-[11px] text-[#696d61]">
                No direct keyword match in the current text—click{' '}
                <strong>Refocus Lesson</strong> to ask Gemini to rebuild this learning path
                around your question.
              </p>
            ) : (
              <div className="mt-2 space-y-2">
                {queryMatches.matchingTopics.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {queryMatches.matchingTopics.map((topic) => (
                      <button
                        key={topic.id}
                        type="button"
                        onClick={() => onSelectTopic(topic.id)}
                        className="cursor-pointer rounded-md border border-[#d9d2c3] bg-white px-2 py-1 text-[11px] text-[#2d3b31] hover:border-[#b85d38]"
                      >
                        Jump to: {topic.title}
                      </button>
                    ))}
                  </div>
                )}
                {queryMatches.matchingPages.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-[10px] text-[#7a7e72]">PDF matches:</span>
                    {queryMatches.matchingPages.map((pg) => (
                      <button
                        key={pg}
                        type="button"
                        onClick={() => onInspectPage(pg)}
                        className="cursor-pointer rounded-full border border-[#d9d2c3] bg-[#f4efe4] px-2 py-0.5 font-mono text-[10px] text-[#5c5345] hover:border-[#b85d38]"
                      >
                        p. {pg}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        <p className="mt-2.5 mb-0 font-mono text-[10px] text-[#8a8d82]">
          Explanations are grounded in extracted SQLite PDF pages with traceable source citations.
        </p>
      </section>

      {/* Topic & Step Navigation Rail */}
      <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_14px_38px_rgba(45,42,33,0.05)]">
        <div className="mb-3 flex items-center justify-between">
          <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#7a7e72] uppercase">
            LESSON SEQUENCE ({lesson.topics.length} TOPICS)
          </p>
        </div>

        <ul className="m-0 space-y-1.5 pl-0 list-none">
          {lesson.topics.map((topic, idx) => {
            const isSelected = topic.id === activeTopic.id
            return (
              <li key={topic.id}>
                <button
                  type="button"
                  onClick={() => onSelectTopic(topic.id)}
                  className={`flex w-full cursor-pointer items-start justify-between gap-2 rounded-xl border px-3 py-2 text-left transition-colors ${
                    isSelected
                      ? 'border-[#2d3b31] bg-[#eef2ee] text-[#1f241d]'
                      : 'border-[#ebe6da] bg-white text-[#4d5247] hover:border-[#cfc7b5]'
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <span className="font-mono text-[10px] text-[#8a8d82]">
                      0{idx + 1} · {topic.estimated_minutes} min
                    </span>
                    <p className="m-0 truncate text-xs font-medium">{topic.title}</p>
                  </div>
                </button>

                {isSelected && frames.length > 1 && (
                  <div className="mt-1.5 ml-3 space-y-1 border-l border-[#ded8ca] pl-2.5">
                    {frames.map((frame, stepIdx) => (
                      <button
                        key={frame.id}
                        type="button"
                        onClick={() => onSelectStep(stepIdx)}
                        className={`block w-full cursor-pointer truncate rounded-lg px-2 py-1 text-left text-[11px] transition-colors ${
                          stepIdx === activeStepIndex
                            ? 'bg-[#b85d38]/12 font-semibold text-[#9a4624]'
                            : 'text-[#696d61] hover:bg-[#f4f1e8] hover:text-[#1f241d]'
                        }`}
                      >
                        {stepIdx + 1}. {frame.title}
                      </button>
                    ))}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      </section>
    </aside>
  )
}
