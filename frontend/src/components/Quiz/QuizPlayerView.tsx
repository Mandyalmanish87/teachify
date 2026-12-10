import { useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  CheckCircle2,
  Clock,
  Flag,
  HelpCircle,
  Loader2,
  Send,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import type { DocumentSection } from '../../types/document'
import type {
  PublicQuizQuestionView,
  QuizAttemptDetailResponse,
  SavedAnswerState,
  StudentAnswerResponse,
} from '../../types/quiz'
import { SourceRefList } from '../LessonPlanner/SourceRefList'
import { MathRenderer } from '../Math/MathRenderer'
import { RichMathText } from '../Math/RichMathText'
import { VisualComponentRenderer } from '../Visuals/VisualComponentRenderer'

const QUESTION_TYPE_LABELS: Record<string, string> = {
  single_choice: 'Single Choice',
  multiple_choice: 'Multiple Choice',
  true_false: 'True / False',
  short_answer: 'Short Answer',
  numerical: 'Numerical Calculation',
  fill_blank: 'Fill in the Blank',
  conceptual_reasoning: 'Conceptual Reasoning',
  equation_interpretation: 'Equation Interpretation',
  sequence_ordering: 'Sequence Ordering',
}

function formatClockSeconds(total: number): string {
  const safe = Math.max(0, Math.floor(total))
  const hrs = Math.floor(safe / 3600)
  const mins = Math.floor((safe % 3600) / 60)
  const secs = safe % 60
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

interface QuizPlayerViewProps {
  bundle: QuizAttemptDetailResponse
  sections: DocumentSection[]
  savingQuestionId: string | null
  submitting: boolean
  error: string
  onSaveAnswer: (
    questionId: string,
    payload: {
      response?: StudentAnswerResponse
      flagged_for_review?: boolean
      check_answer?: boolean
    },
  ) => Promise<void>
  onSubmitAttempt: (useAiGrading: boolean) => Promise<void>
  onBackToHub: () => void
  onInspectPage: (pageNumber: number) => void
}

export function QuizPlayerView({
  bundle,
  sections,
  savingQuestionId,
  submitting,
  error,
  onSaveAnswer,
  onSubmitAttempt,
  onBackToHub,
  onInspectPage,
}: QuizPlayerViewProps) {
  const { quiz, attempt, questions, answers } = bundle
  const [activeIndex, setActiveIndex] = useState(0)
  const [confirmingSubmit, setConfirmingSubmit] = useState(false)
  const [showHintByQ, setShowHintByQ] = useState<Record<string, boolean>>({})
  const [useAiWrittenEval, setUseAiWrittenEval] = useState(false)

  // Local instant draft map overlaid on server state for glitch-free typing & clicks
  const [localResponses, setLocalResponses] = useState<Record<string, StudentAnswerResponse>>({})

  // Authoritative server-synced countdown for timed attempts
  const [remainingSecs, setRemainingSecs] = useState<number | null>(
    attempt.remaining_seconds ?? null,
  )

  useEffect(() => {
    setRemainingSecs(attempt.remaining_seconds ?? null)
  }, [attempt.id, attempt.remaining_seconds])

  useEffect(() => {
    if (
      attempt.status !== 'in_progress' ||
      attempt.expires_at === null ||
      attempt.expires_at === undefined
    ) {
      return
    }
    const expiresMs = Date.parse(attempt.expires_at)
    if (Number.isNaN(expiresMs)) return

    const tick = () => {
      const left = Math.max(0, Math.floor((expiresMs - Date.now()) / 1000))
      setRemainingSecs(left)
      if (left <= 0 && !submitting) {
        void onSubmitAttempt(useAiWrittenEval)
      }
    }
    tick()
    const id = window.setInterval(tick, 1000)
    return () => window.clearInterval(id)
  }, [attempt.id, attempt.status, attempt.expires_at, submitting])

  const answerMap = useMemo(() => {
    const map: Record<string, SavedAnswerState> = {}
    for (const a of answers) {
      map[a.question_id] = a
    }
    return map
  }, [answers])

  const activeQuestion: PublicQuizQuestionView | undefined = questions[activeIndex]
  const serverAns = activeQuestion ? answerMap[activeQuestion.id] : undefined
  const activeResponse: StudentAnswerResponse = useMemo(() => {
    if (!activeQuestion) return {}
    if (localResponses[activeQuestion.id]) return localResponses[activeQuestion.id]
    const srv = serverAns?.response ?? {}
    if (
      activeQuestion.question_type === 'sequence_ordering' &&
      (!srv.ordered_ids || srv.ordered_ids.length === 0) &&
      activeQuestion.options.length > 0
    ) {
      return { ...srv, ordered_ids: activeQuestion.options.map((o) => o.id) }
    }
    return srv
  }, [activeQuestion, localResponses, serverAns])

  const paletteCounts = useMemo(() => {
    let answered = 0
    let flagged = 0
    for (const q of questions) {
      const srv = answerMap[q.id]
      if (srv?.flagged_for_review) flagged += 1
      const resp = localResponses[q.id] ?? srv?.response
      const hasContent = Boolean(
        srv?.has_answer ||
          resp?.selected_option_id ||
          (resp?.selected_option_ids && resp.selected_option_ids.length > 0) ||
          resp?.selected_bool !== undefined && resp?.selected_bool !== null ||
          (resp?.text_answer && resp.text_answer.trim()) ||
          (resp?.numeric_value !== undefined && resp?.numeric_value !== null) ||
          (resp?.blank_values && Object.values(resp.blank_values).some((v) => v.trim())) ||
          (resp?.ordered_ids && resp.ordered_ids.length > 0),
      )
      if (hasContent) answered += 1
    }
    return {
      answered,
      flagged,
      unanswered: Math.max(0, questions.length - answered),
    }
  }, [questions, answerMap, localResponses])

  function updateLocalAndSave(
    q: PublicQuizQuestionView,
    nextResp: StudentAnswerResponse,
    immediateSave = true,
  ) {
    setLocalResponses((prev) => ({ ...prev, [q.id]: nextResp }))
    if (immediateSave) {
      void onSaveAnswer(q.id, { response: nextResp })
    }
  }

  function handleMoveOrderItem(q: PublicQuizQuestionView, idx: number, dir: -1 | 1) {
    const current = activeResponse.ordered_ids ?? q.options.map((o) => o.id)
    const nextIdx = idx + dir
    if (nextIdx < 0 || nextIdx >= current.length) return
    const copy = [...current]
    const tmp = copy[idx]
    copy[idx] = copy[nextIdx]
    copy[nextIdx] = tmp
    updateLocalAndSave(q, { ...activeResponse, ordered_ids: copy }, true)
  }

  if (!activeQuestion) {
    return (
      <div className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-6 text-xs text-[#5c6155]">
        No questions available in this quiz attempt.{' '}
        <button type="button" onClick={onBackToHub} className="underline">
          Back to Quizzes
        </button>
      </div>
    )
  }

  const isAssessment = attempt.mode === 'assessment'
  const isFlagged = Boolean(serverAns?.flagged_for_review)
  const isPracticeChecked = !isAssessment && Boolean(serverAns?.checked_in_practice)
  const hasWrittenQuestions = questions.some(
    (q) => q.question_type === 'short_answer' || q.question_type === 'conceptual_reasoning',
  )

  return (
    <div className="space-y-4">
      {/* Top Status & Server Countdown Bar */}
      <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={onBackToHub}
                className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] font-medium text-[#3c4036] hover:border-[#2d3b31]"
              >
                <ArrowLeft className="h-3 w-3" />
                <span>Quizzes</span>
              </button>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase ${
                  isAssessment
                    ? 'bg-[#2d3b31] text-[#fcfbf7]'
                    : 'border border-[#cfe0ce] bg-[#eef5ed] text-[#213a23]'
                }`}
              >
                {isAssessment && <ShieldCheck className="h-3 w-3" />}
                {isAssessment ? 'Assessment Mode' : 'Practice Mode'}
              </span>
              <span className="font-mono text-[10.5px] text-[#5c6155]">
                {paletteCounts.answered}/{questions.length} answered · {paletteCounts.flagged} flagged
              </span>
            </div>
            <h2 className="mt-1.5 truncate font-serif text-lg font-medium text-[#1f241d]">
              {quiz.title}
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {remainingSecs !== null && (
              <div
                aria-label="Quiz countdown timer"
                data-timer-warning={remainingSecs <= 60 ? 'true' : 'false'}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 font-mono text-xs font-semibold ${
                  remainingSecs <= 60
                    ? 'border-[#e0b8ab] bg-[#f8eae6] text-[#8f2d1d]'
                    : 'border-[#ded8ca] bg-white text-[#1f241d]'
                }`}
              >
                <Clock className="h-3.5 w-3.5" />
                <span>{formatClockSeconds(remainingSecs)}</span>
              </div>
            )}

            <button
              type="button"
              disabled={submitting}
              onClick={() => setConfirmingSubmit(true)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#b85d38] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#9c4c2b] disabled:opacity-55"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Submitting…</span>
                </>
              ) : (
                <>
                  <Send className="h-3.5 w-3.5" />
                  <span>Submit Quiz</span>
                </>
              )}
            </button>
          </div>
        </div>

        {/* Progress Bar */}
        <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-[#e8e2d4]">
          <div
            className="h-full rounded-full bg-[#2d3b31] transition-all duration-300"
            style={{
              width: `${questions.length > 0 ? Math.round((paletteCounts.answered / questions.length) * 100) : 0}%`,
            }}
          />
        </div>
      </section>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-[#ebcbc2] bg-[#f8eae6] px-4 py-2.5 text-xs text-[#7e3022]"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Submit Confirmation Bar */}
      {confirmingSubmit && (
        <section
          aria-label="Confirm quiz submission"
          className="rounded-2xl border border-[#d6b6a8] bg-[#fdf5f2] p-4 text-xs text-[#4f2419]"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-1">
              <p className="font-semibold">Ready to submit and lock your answers?</p>
              <p>
                Answered: <strong>{paletteCounts.answered}</strong> · Unanswered:{' '}
                <strong>{paletteCounts.unanswered}</strong> · Flagged for review:{' '}
                <strong>{paletteCounts.flagged}</strong>
              </p>
              {hasWrittenQuestions && (
                <label className="mt-1 inline-flex cursor-pointer items-center gap-1.5 text-[11px]">
                  <input
                    type="checkbox"
                    checked={useAiWrittenEval}
                    onChange={(e) => setUseAiWrittenEval(e.target.checked)}
                    className="accent-[#b85d38]"
                  />
                  <span>
                    Allow optional AI rubric review on long written responses (labeled cleanly as
                    AI-evaluated)
                  </span>
                </label>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setConfirmingSubmit(false)}
                className="cursor-pointer rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#3c4036]"
              >
                Keep Working
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => void onSubmitAttempt(useAiWrittenEval)}
                className="cursor-pointer rounded-xl bg-[#b85d38] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#9c4c2b]"
              >
                Confirm & Submit
              </button>
            </div>
          </div>
        </section>
      )}

      {/* Question Card + Palette Sidebar */}
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_240px]">
        {/* Active Question Workspace */}
        <article className="space-y-4 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5">
          {/* Question Metadata Header */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ece7da] pb-3">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="rounded-full bg-[#2d3b31] px-2.5 py-0.5 font-mono text-[10px] font-semibold text-[#fcfbf7]">
                Q{activeIndex + 1} / {questions.length}
              </span>
              <span className="rounded-full border border-[#ded8ca] bg-[#f4f1e8] px-2.5 py-0.5 font-mono text-[10px] text-[#4d5247]">
                {QUESTION_TYPE_LABELS[activeQuestion.question_type] ?? activeQuestion.question_type}
              </span>
              <span className="rounded-full border border-[#ded8ca] bg-white px-2.5 py-0.5 font-mono text-[10px] text-[#4d5247] capitalize">
                {activeQuestion.difficulty}
              </span>
              <span className="font-mono text-[10px] text-[#5c6155]">
                +{activeQuestion.points} pt{activeQuestion.points === 1 ? '' : 's'}
                {quiz.negative_marking_enabled && activeQuestion.negative_points > 0
                  ? ` / -${activeQuestion.negative_points} wrong`
                  : ''}
              </span>
            </div>

            <div className="flex items-center gap-2">
              {savingQuestionId === activeQuestion.id && (
                <span className="font-mono text-[10px] text-[#6d7064]">Saving…</span>
              )}
              <button
                type="button"
                aria-pressed={isFlagged}
                onClick={() =>
                  void onSaveAnswer(activeQuestion.id, {
                    flagged_for_review: !isFlagged,
                  })
                }
                className={`inline-flex cursor-pointer items-center gap-1 rounded-xl border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  isFlagged
                    ? 'border-[#d6a38d] bg-[#fdf1eb] text-[#9c4c2b]'
                    : 'border-[#ded8ca] bg-white text-[#4d5247] hover:border-[#2d3b31]'
                }`}
              >
                <Flag className="h-3 w-3" />
                <span>{isFlagged ? 'Flagged' : 'Mark for Review'}</span>
              </button>
            </div>
          </div>

          {activeQuestion.topic_title && (
            <p className="font-mono text-[10px] tracking-[0.06em] text-[#787c70] uppercase">
              Topic: {activeQuestion.topic_title}
            </p>
          )}

          {/* Prompt + Equation + Optional Visual */}
          <div className="space-y-3">
            <div className="font-serif text-base leading-relaxed text-[#1f241d]">
              <RichMathText text={activeQuestion.prompt} />
            </div>

            {activeQuestion.prompt_latex && (
              <div className="rounded-xl border border-[#e3ddd0] bg-white p-3">
                <MathRenderer latex={activeQuestion.prompt_latex} displayMode />
              </div>
            )}

            {activeQuestion.visual_component && (
              <div className="rounded-xl border border-[#e3ddd0] bg-white p-3">
                <VisualComponentRenderer spec={activeQuestion.visual_component} />
              </div>
            )}
          </div>

          {/* Interactive Response Input by Question Type */}
          <div className="space-y-2.5 pt-1">
            {(activeQuestion.question_type === 'single_choice' ||
              (activeQuestion.question_type === 'equation_interpretation' &&
                activeQuestion.options.length > 0)) && (
              <div className="space-y-2" role="radiogroup" aria-label="Select one option">
                {activeQuestion.options.map((opt, oIdx) => {
                  const selected = activeResponse.selected_option_id === opt.id
                  return (
                    <label
                      key={opt.id}
                      className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 text-xs transition-colors ${
                        selected
                          ? 'border-[#2d3b31] bg-[#eff4ee] text-[#1f241d]'
                          : 'border-[#e3ddd0] bg-white text-[#3c4036] hover:border-[#c8c0ae]'
                      }`}
                    >
                      <input
                        type="radio"
                        name={`q_${activeQuestion.id}`}
                        checked={selected}
                        onChange={() =>
                          updateLocalAndSave(activeQuestion, {
                            ...activeResponse,
                            selected_option_id: opt.id,
                          })
                        }
                        className="mt-0.5 accent-[#2d3b31]"
                      />
                      <span className="font-mono text-[10.5px] font-semibold text-[#6d7064]">
                        {String.fromCharCode(65 + oIdx)}.
                      </span>
                      <div className="min-w-0 flex-1 space-y-1">
                        <RichMathText text={opt.text} />
                        {opt.latex && <MathRenderer latex={opt.latex} />}
                      </div>
                    </label>
                  )
                })}
              </div>
            )}

            {activeQuestion.question_type === 'multiple_choice' && (
              <div className="space-y-2" role="group" aria-label="Select all matching options">
                <p className="font-mono text-[10px] text-[#6d7064]">
                  Select all options that apply:
                </p>
                {activeQuestion.options.map((opt, oIdx) => {
                  const chosen = activeResponse.selected_option_ids ?? []
                  const checked = chosen.includes(opt.id)
                  return (
                    <label
                      key={opt.id}
                      className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 text-xs transition-colors ${
                        checked
                          ? 'border-[#2d3b31] bg-[#eff4ee] text-[#1f241d]'
                          : 'border-[#e3ddd0] bg-white text-[#3c4036] hover:border-[#c8c0ae]'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => {
                          const next = checked
                            ? chosen.filter((id) => id !== opt.id)
                            : [...chosen, opt.id]
                          updateLocalAndSave(activeQuestion, {
                            ...activeResponse,
                            selected_option_ids: next,
                          })
                        }}
                        className="mt-0.5 accent-[#2d3b31]"
                      />
                      <span className="font-mono text-[10.5px] font-semibold text-[#6d7064]">
                        {String.fromCharCode(65 + oIdx)}.
                      </span>
                      <div className="min-w-0 flex-1 space-y-1">
                        <RichMathText text={opt.text} />
                        {opt.latex && <MathRenderer latex={opt.latex} />}
                      </div>
                    </label>
                  )
                })}
              </div>
            )}

            {activeQuestion.question_type === 'true_false' && (
              <div className="grid grid-cols-2 gap-3" role="radiogroup" aria-label="True or False">
                {([true, false] as const).map((val) => {
                  const selected = activeResponse.selected_bool === val
                  return (
                    <button
                      key={String(val)}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      onClick={() =>
                        updateLocalAndSave(activeQuestion, {
                          ...activeResponse,
                          selected_bool: val,
                        })
                      }
                      className={`cursor-pointer rounded-xl border px-4 py-3 text-xs font-semibold transition-colors ${
                        selected
                          ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                          : 'border-[#ded8ca] bg-white text-[#3c4036] hover:border-[#2d3b31]'
                      }`}
                    >
                      {val ? 'True' : 'False'}
                    </button>
                  )
                })}
              </div>
            )}

            {activeQuestion.question_type === 'numerical' && (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(0,1fr)_180px]">
                <label className="block text-xs">
                  <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                    Calculated Value
                  </span>
                  <input
                    type="number"
                    step="any"
                    aria-label="Numerical answer value"
                    value={activeResponse.numeric_value ?? ''}
                    onChange={(e) => {
                      const raw = e.target.value
                      const num = raw === '' ? null : Number(raw)
                      const next: StudentAnswerResponse = {
                        ...activeResponse,
                        numeric_value: num !== null && !Number.isNaN(num) ? num : null,
                      }
                      setLocalResponses((prev) => ({ ...prev, [activeQuestion.id]: next }))
                    }}
                    onBlur={() => {
                      void onSaveAnswer(activeQuestion.id, { response: activeResponse })
                    }}
                    placeholder="e.g. 2.43"
                    className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-2 font-mono text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
                  />
                </label>
                <label className="block text-xs">
                  <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                    Unit
                  </span>
                  <input
                    type="text"
                    aria-label="Numerical answer unit"
                    value={activeResponse.numeric_unit ?? ''}
                    onChange={(e) => {
                      const next: StudentAnswerResponse = {
                        ...activeResponse,
                        numeric_unit: e.target.value,
                      }
                      setLocalResponses((prev) => ({ ...prev, [activeQuestion.id]: next }))
                    }}
                    onBlur={() => {
                      void onSaveAnswer(activeQuestion.id, { response: activeResponse })
                    }}
                    placeholder="e.g. mA, V, kΩ"
                    className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-2 font-mono text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
                  />
                </label>
              </div>
            )}

            {activeQuestion.question_type === 'fill_blank' && (
              <div className="space-y-2.5">
                {activeQuestion.blanks.map((slot, bIdx) => (
                  <label key={slot.blank_id} className="block text-xs">
                    <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                      Blank {bIdx + 1}: {slot.label}
                      {slot.unit ? ` (${slot.unit})` : ''}
                    </span>
                    <input
                      type="text"
                      aria-label={slot.label}
                      value={activeResponse.blank_values?.[slot.blank_id] ?? ''}
                      onChange={(e) => {
                        const next: StudentAnswerResponse = {
                          ...activeResponse,
                          blank_values: {
                            ...(activeResponse.blank_values ?? {}),
                            [slot.blank_id]: e.target.value,
                          },
                        }
                        setLocalResponses((prev) => ({ ...prev, [activeQuestion.id]: next }))
                      }}
                      onBlur={() => {
                        void onSaveAnswer(activeQuestion.id, { response: activeResponse })
                      }}
                      placeholder="Type missing term or value…"
                      className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-2 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
                    />
                  </label>
                ))}
              </div>
            )}

            {(activeQuestion.question_type === 'short_answer' ||
              activeQuestion.question_type === 'conceptual_reasoning' ||
              (activeQuestion.question_type === 'equation_interpretation' &&
                activeQuestion.options.length === 0)) && (
              <label className="block text-xs">
                <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                  Your Response
                </span>
                <textarea
                  rows={activeQuestion.question_type === 'conceptual_reasoning' ? 4 : 2}
                  aria-label="Written answer"
                  value={activeResponse.text_answer ?? ''}
                  onChange={(e) => {
                    const next: StudentAnswerResponse = {
                      ...activeResponse,
                      text_answer: e.target.value,
                    }
                    setLocalResponses((prev) => ({ ...prev, [activeQuestion.id]: next }))
                  }}
                  onBlur={() => {
                    void onSaveAnswer(activeQuestion.id, { response: activeResponse })
                  }}
                  placeholder="Write a clear explanation referencing the physical mechanism or equation…"
                  className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-2 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
                />
              </label>
            )}

            {activeQuestion.question_type === 'sequence_ordering' && (
              <div className="space-y-2">
                <p className="font-mono text-[10px] text-[#6d7064]">
                  Arrange these steps from first (top) to final (bottom):
                </p>
                {(activeResponse.ordered_ids ?? activeQuestion.options.map((o) => o.id)).map(
                  (itemId, sIdx, arr) => {
                    const item = activeQuestion.options.find((o) => o.id === itemId)
                    if (!item) return null
                    return (
                      <div
                        key={item.id}
                        className="flex items-center justify-between gap-3 rounded-xl border border-[#ded8ca] bg-white p-3 text-xs text-[#1f241d]"
                      >
                        <div className="flex min-w-0 items-center gap-2.5">
                          <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#f4f1e8] font-mono text-[10px] font-semibold text-[#4d5247]">
                            {sIdx + 1}
                          </span>
                          <div className="min-w-0">
                            <RichMathText text={item.text} />
                          </div>
                        </div>
                        <div className="flex shrink-0 items-center gap-1">
                          <button
                            type="button"
                            disabled={sIdx === 0}
                            aria-label={`Move step ${sIdx + 1} up`}
                            onClick={() => handleMoveOrderItem(activeQuestion, sIdx, -1)}
                            className="cursor-pointer rounded-lg border border-[#ded8ca] bg-[#faf8f3] p-1 text-[#3c4036] hover:border-[#2d3b31] disabled:opacity-35"
                          >
                            <ArrowUp className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            disabled={sIdx === arr.length - 1}
                            aria-label={`Move step ${sIdx + 1} down`}
                            onClick={() => handleMoveOrderItem(activeQuestion, sIdx, 1)}
                            className="cursor-pointer rounded-lg border border-[#ded8ca] bg-[#faf8f3] p-1 text-[#3c4036] hover:border-[#2d3b31] disabled:opacity-35"
                          >
                            <ArrowDown className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    )
                  },
                )}
              </div>
            )}
          </div>

          {/* Practice Hint & Instant Check Controls (STRICTLY hidden in Assessment Mode) */}
          {!isAssessment && (
            <div className="flex flex-wrap items-center gap-2 border-t border-[#ece7da] pt-3">
              {activeQuestion.hint && (
                <button
                  type="button"
                  onClick={() =>
                    setShowHintByQ((prev) => ({
                      ...prev,
                      [activeQuestion.id]: !prev[activeQuestion.id],
                    }))
                  }
                  className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#4d5247] hover:border-[#2d3b31]"
                >
                  <HelpCircle className="h-3.5 w-3.5" />
                  <span>{showHintByQ[activeQuestion.id] ? 'Hide Hint' : 'Show Hint'}</span>
                </button>
              )}

              <button
                type="button"
                disabled={savingQuestionId === activeQuestion.id}
                onClick={() =>
                  void onSaveAnswer(activeQuestion.id, {
                    response: activeResponse,
                    check_answer: true,
                  })
                }
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-3.5 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] disabled:opacity-55"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>Check Answer</span>
              </button>
            </div>
          )}

          {!isAssessment && showHintByQ[activeQuestion.id] && activeQuestion.hint && (
            <div className="rounded-xl border border-[#e3d4b8] bg-[#fbf6ea] px-3.5 py-2.5 text-xs text-[#59441d]">
              <strong>Hint:</strong> <RichMathText text={activeQuestion.hint} />
            </div>
          )}

          {/* Practice Instant Feedback Panel */}
          {isPracticeChecked && serverAns && (
            <div
              data-testid="practice-feedback-card"
              className={`space-y-2.5 rounded-xl border p-4 text-xs ${
                serverAns.is_correct
                  ? 'border-[#c5dac4] bg-[#eef5ed] text-[#1f3b21]'
                  : serverAns.is_partial
                    ? 'border-[#e3d2ab] bg-[#fcf6e8] text-[#5e4716]'
                    : 'border-[#ebcbc2] bg-[#f8eae6] text-[#7e3022]'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-semibold">
                  {serverAns.is_correct ? (
                    <CheckCircle2 className="h-4 w-4" />
                  ) : (
                    <XCircle className="h-4 w-4" />
                  )}
                  {serverAns.is_correct
                    ? 'Correct'
                    : serverAns.is_partial
                      ? 'Partial Credit'
                      : 'Incorrect'}
                </span>
                <span className="font-mono text-[10.5px]">
                  {serverAns.earned_points ?? 0} / {activeQuestion.points} pts
                </span>
              </div>
              {serverAns.grading_feedback && <p>{serverAns.grading_feedback}</p>}
              {serverAns.explanation && (
                <div className="space-y-1.5 border-t border-black/10 pt-2 text-[#2b3028]">
                  <p className="font-medium">
                    <RichMathText text={serverAns.explanation.summary} />
                  </p>
                  {serverAns.explanation.reasoning_steps.length > 0 && (
                    <ol className="list-decimal space-y-1 pl-4">
                      {serverAns.explanation.reasoning_steps.map((step, sIdx) => (
                        <li key={sIdx}>
                          <RichMathText text={step} />
                        </li>
                      ))}
                    </ol>
                  )}
                </div>
              )}
              {activeQuestion.source_refs.length > 0 && (
                <div className="pt-1">
                  <SourceRefList
                    refs={activeQuestion.source_refs}
                    sections={sections}
                    onInspectPage={onInspectPage}
                  />
                </div>
              )}
            </div>
          )}

          {/* Prev / Next Navigation Footer */}
          <div className="flex items-center justify-between border-t border-[#ece7da] pt-3">
            <button
              type="button"
              disabled={activeIndex === 0}
              onClick={() => setActiveIndex((i) => Math.max(0, i - 1))}
              className="cursor-pointer rounded-xl border border-[#ded8ca] bg-white px-3.5 py-1.5 text-xs font-medium text-[#3c4036] hover:border-[#2d3b31] disabled:opacity-40"
            >
              Previous Question
            </button>
            <button
              type="button"
              disabled={activeIndex >= questions.length - 1}
              onClick={() => setActiveIndex((i) => Math.min(questions.length - 1, i + 1))}
              className="cursor-pointer rounded-xl bg-[#2d3b31] px-3.5 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] disabled:opacity-40"
            >
              Next Question
            </button>
          </div>
        </article>

        {/* Question Navigation Palette Sidebar */}
        <aside className="space-y-3 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-4">
          <h3 className="font-mono text-[10px] font-semibold tracking-[0.08em] text-[#6d7064] uppercase">
            Question Palette
          </h3>
          <div className="grid grid-cols-5 gap-1.5">
            {questions.map((q, idx) => {
              const srv = answerMap[q.id]
              const resp = localResponses[q.id] ?? srv?.response
              const isAns = Boolean(
                srv?.has_answer ||
                  resp?.selected_option_id ||
                  (resp?.selected_option_ids && resp.selected_option_ids.length > 0) ||
                  (resp?.selected_bool !== undefined && resp?.selected_bool !== null) ||
                  (resp?.text_answer && resp.text_answer.trim()) ||
                  (resp?.numeric_value !== undefined && resp?.numeric_value !== null) ||
                  (resp?.blank_values && Object.values(resp.blank_values).some((v) => v.trim())) ||
                  (resp?.ordered_ids && resp.ordered_ids.length > 0),
              )
              const flag = Boolean(srv?.flagged_for_review)
              const isCurrent = idx === activeIndex
              return (
                <button
                  key={q.id}
                  type="button"
                  aria-label={`Jump to question ${idx + 1}${flag ? ' (flagged)' : isAns ? ' (answered)' : ''}`}
                  onClick={() => setActiveIndex(idx)}
                  className={`relative flex h-8 cursor-pointer items-center justify-center rounded-lg border font-mono text-[11px] font-semibold transition-all ${
                    flag
                      ? 'border-[#d6a38d] bg-[#fdf1eb] text-[#9c4c2b]'
                      : isAns
                        ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                        : 'border-[#ded8ca] bg-white text-[#4d5247] hover:border-[#2d3b31]'
                  } ${isCurrent ? 'ring-2 ring-[#b85d38] ring-offset-1' : ''}`}
                >
                  {idx + 1}
                  {flag && (
                    <span
                      aria-hidden="true"
                      className="absolute top-0.5 right-0.5 h-1.5 w-1.5 rounded-full bg-[#b85d38]"
                    />
                  )}
                </button>
              )
            })}
          </div>
          <div className="space-y-1 border-t border-[#ece7da] pt-2.5 text-[10.5px] text-[#5c6155]">
            <div className="flex items-center gap-2">
              <span className="h-3 w-3 rounded bg-[#2d3b31]" />
              <span>Answered ({paletteCounts.answered})</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="h-3 w-3 rounded border border-[#d6a38d] bg-[#fdf1eb]" />
              <span>Marked for Review ({paletteCounts.flagged})</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="h-3 w-3 rounded border border-[#ded8ca] bg-white" />
              <span>Unanswered ({paletteCounts.unanswered})</span>
            </div>
          </div>
        </aside>
      </div>
    </div>
  )
}
