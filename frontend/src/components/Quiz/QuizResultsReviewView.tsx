import { useMemo, useState } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  Clock,
  GraduationCap,
  HelpCircle,
  MessageSquarePlus,
  RotateCcw,
  Sparkles,
  XCircle,
} from 'lucide-react'
import type { DocumentSection } from '../../types/document'
import type {
  QuizQuestionReviewItem,
  QuizResultSummary,
  RetryFilter,
} from '../../types/quiz'
import { SourceRefList } from '../LessonPlanner/SourceRefList'
import { MathRenderer } from '../Math/MathRenderer'
import { RichMathText } from '../Math/RichMathText'
import { VisualComponentRenderer } from '../Visuals/VisualComponentRenderer'

function formatElapsed(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds))
  const m = Math.floor(safe / 60)
  const s = safe % 60
  return m > 0 ? `${m}m ${s}s` : `${s}s`
}

function formatStudentAnswerSummary(item: QuizQuestionReviewItem): string {
  const { question, student_answer } = item
  if (!student_answer.has_answer) return 'No answer submitted'
  const r = student_answer.response
  if (question.question_type === 'single_choice' || question.question_type === 'equation_interpretation') {
    const match = question.options.find((o) => o.id === r.selected_option_id)
    if (match) return match.text
  }
  if (question.question_type === 'multiple_choice') {
    const picked = new Set(r.selected_option_ids ?? [])
    const texts = question.options.filter((o) => picked.has(o.id)).map((o) => o.text)
    if (texts.length > 0) return texts.join('; ')
  }
  if (question.question_type === 'true_false') {
    return r.selected_bool === true ? 'True' : r.selected_bool === false ? 'False' : 'Unanswered'
  }
  if (question.question_type === 'numerical') {
    if (r.numeric_value !== undefined && r.numeric_value !== null) {
      return `${r.numeric_value}${r.numeric_unit ? ` ${r.numeric_unit}` : ''}`
    }
    return r.text_answer || 'Unanswered'
  }
  if (question.question_type === 'fill_blank') {
    const vals = question.blanks.map(
      (b) => `${b.label}: "${r.blank_values?.[b.blank_id] || '—'}"`,
    )
    return vals.join(' · ')
  }
  if (question.question_type === 'sequence_ordering') {
    const byId = new Map(question.options.map((o) => [o.id, o.text]))
    return (r.ordered_ids ?? [])
      .map((id, idx) => `${idx + 1}. ${byId.get(id) ?? id}`)
      .join(' → ')
  }
  return r.text_answer || 'Unanswered'
}

function formatCorrectAnswerSummary(item: QuizQuestionReviewItem): string {
  const { question, answer_key } = item
  if (question.question_type === 'single_choice' || (question.question_type === 'equation_interpretation' && question.options.length > 0)) {
    const match = question.options.find((o) => o.id === answer_key.correct_option_id)
    return match ? match.text : answer_key.expected_answer
  }
  if (question.question_type === 'multiple_choice') {
    const expected = new Set(answer_key.correct_option_ids)
    return question.options
      .filter((o) => expected.has(o.id))
      .map((o) => o.text)
      .join('; ')
  }
  if (question.question_type === 'true_false') {
    return answer_key.correct_bool ? 'True' : 'False'
  }
  if (question.question_type === 'numerical') {
    return `${answer_key.expected_value ?? ''}${answer_key.expected_unit ? ` ${answer_key.expected_unit}` : ''} (±${answer_key.tolerance}${answer_key.tolerance_type === 'percent' ? '%' : ''})`
  }
  if (question.question_type === 'fill_blank') {
    return question.blanks
      .map((b) => `${b.label}: ${(answer_key.blank_answers[b.blank_id] ?? []).join(' / ')}`)
      .join(' · ')
  }
  if (question.question_type === 'sequence_ordering') {
    const byId = new Map(question.options.map((o) => [o.id, o.text]))
    return answer_key.correct_order_ids
      .map((id, idx) => `${idx + 1}. ${byId.get(id) ?? id}`)
      .join(' → ')
  }
  return answer_key.expected_answer || answer_key.rubric_points.join('; ')
}

interface QuizResultsReviewViewProps {
  results: QuizResultSummary
  sections: DocumentSection[]
  onBackToHub: () => void
  onRetry: (filter: RetryFilter) => Promise<void>
  onInspectPage: (pageNumber: number) => void
  onAskTutor: (prompt: string) => void
  onJumpToLecture?: (segmentId?: string | null) => void
}

export function QuizResultsReviewView({
  results,
  sections,
  onBackToHub,
  onRetry,
  onInspectPage,
  onAskTutor,
  onJumpToLecture,
}: QuizResultsReviewViewProps) {
  const { quiz, attempt, topic_breakdown, difficulty_breakdown, weak_topics, review_items } =
    results
  const [filter, setFilter] = useState<'all' | 'wrong' | 'flagged' | 'correct'>('all')

  const filteredItems = useMemo(() => {
    return review_items.filter((item) => {
      if (filter === 'wrong') return !item.student_answer.is_correct
      if (filter === 'flagged') return item.student_answer.flagged_for_review
      if (filter === 'correct') return Boolean(item.student_answer.is_correct)
      return true
    })
  }, [review_items, filter])

  const hasWrong = attempt.wrong_count + attempt.unanswered_count > 0
  const hasFlagged = attempt.flagged_count > 0

  return (
    <div className="space-y-5">
      {/* Consolidated Score & Accuracy Card */}
      <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <button
              type="button"
              onClick={onBackToHub}
              className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] font-medium text-[#3c4036] hover:border-[#2d3b31]"
            >
              <ArrowLeft className="h-3 w-3" />
              <span>All Quizzes</span>
            </button>
            <p className="mt-2 font-mono text-[10px] font-semibold tracking-[0.1em] text-[#787c70] uppercase">
              Attempt Results · {attempt.mode === 'assessment' ? 'Assessment Mode' : 'Practice Mode'}
              {attempt.auto_submitted ? ' · Auto-Submitted at Timer Expiry' : ''}
            </p>
            <h2 className="mt-0.5 font-serif text-xl font-medium text-[#1f241d]">
              {quiz.title}
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {hasWrong && (
              <button
                type="button"
                onClick={() => void onRetry('wrong_only')}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#b85d38] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#9c4c2b]"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>Retry Wrong Questions</span>
              </button>
            )}
            {hasFlagged && (
              <button
                type="button"
                onClick={() => void onRetry('flagged_only')}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#d6a38d] bg-[#fdf1eb] px-3 py-1.5 text-xs font-medium text-[#9c4c2b]"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>Retry Flagged</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => void onRetry('all')}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#3c4036] hover:border-[#2d3b31]"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>Retake All</span>
            </button>
          </div>
        </div>

        {/* Summary KPI Strip (Strictly derived from this finalized attempt) */}
        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-5">
          <div className="rounded-xl border border-[#e3ddd0] bg-white px-3.5 py-2.5">
            <div className="font-mono text-[9.5px] text-[#787c70] uppercase">Score</div>
            <div className="mt-0.5 font-serif text-lg font-semibold text-[#1f241d]">
              {attempt.score ?? 0} / {attempt.max_score}
            </div>
          </div>
          <div className="rounded-xl border border-[#e3ddd0] bg-white px-3.5 py-2.5">
            <div className="font-mono text-[9.5px] text-[#787c70] uppercase">Accuracy</div>
            <div className="mt-0.5 font-serif text-lg font-semibold text-[#2f5233]">
              {attempt.accuracy_percent ?? 0}%
            </div>
          </div>
          <div className="rounded-xl border border-[#e3ddd0] bg-white px-3.5 py-2.5">
            <div className="font-mono text-[9.5px] text-[#787c70] uppercase">Correct</div>
            <div className="mt-0.5 font-serif text-lg font-medium text-[#1f241d]">
              {attempt.correct_count}
              {attempt.partial_count > 0 ? ` (+${attempt.partial_count} partial)` : ''}
            </div>
          </div>
          <div className="rounded-xl border border-[#e3ddd0] bg-white px-3.5 py-2.5">
            <div className="font-mono text-[9.5px] text-[#787c70] uppercase">Missed</div>
            <div className="mt-0.5 font-serif text-lg font-medium text-[#8f2d1d]">
              {attempt.wrong_count} wrong · {attempt.unanswered_count} skipped
            </div>
          </div>
          <div className="rounded-xl border border-[#e3ddd0] bg-white px-3.5 py-2.5">
            <div className="font-mono text-[9.5px] text-[#787c70] uppercase">Time Taken</div>
            <div className="mt-0.5 inline-flex items-center gap-1 font-serif text-lg font-medium text-[#1f241d]">
              <Clock className="h-4 w-4 text-[#6d7064]" />
              <span>{formatElapsed(attempt.elapsed_seconds)}</span>
            </div>
          </div>
        </div>

        {attempt.negative_deductions > 0 && (
          <p className="mt-2.5 font-mono text-[11px] text-[#8f2d1d]">
            Negative marking deductions applied: -{attempt.negative_deductions} pts
          </p>
        )}
      </section>

      {/* Topic & Difficulty Breakdown */}
      {(topic_breakdown.length > 0 || difficulty_breakdown.length > 0) && (
        <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-4">
            <h3 className="font-mono text-[10px] font-semibold tracking-[0.08em] text-[#6d7064] uppercase">
              Topic Mastery Breakdown
            </h3>
            <div className="mt-3 space-y-2.5">
              {topic_breakdown.map((tb) => (
                <div key={tb.topic_title} className="space-y-1 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-medium text-[#1f241d]">{tb.topic_title}</span>
                    <span className="shrink-0 font-mono text-[10.5px] text-[#4d5247]">
                      {tb.correct_count}/{tb.question_count} ({tb.accuracy_percent}%)
                    </span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-[#e8e2d4]">
                    <div
                      className={`h-full rounded-full ${
                        tb.accuracy_percent >= 70 ? 'bg-[#355c37]' : 'bg-[#b85d38]'
                      }`}
                      style={{ width: `${Math.min(100, Math.max(0, tb.accuracy_percent))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
            {weak_topics.length > 0 && (
              <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-[#ece7da] pt-2.5 text-[11px]">
                <AlertTriangle className="h-3.5 w-3.5 text-[#9c4c2b]" />
                <span className="font-medium text-[#7e3022]">Recommended Focus:</span>
                <span>{weak_topics.join(', ')}</span>
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-4">
            <h3 className="font-mono text-[10px] font-semibold tracking-[0.08em] text-[#6d7064] uppercase">
              Difficulty Breakdown
            </h3>
            <div className="mt-3 space-y-2">
              {difficulty_breakdown.map((db) => (
                <div
                  key={db.difficulty}
                  className="flex items-center justify-between rounded-xl border border-[#ece7da] bg-white px-3 py-2 text-xs"
                >
                  <span className="font-medium text-[#1f241d] capitalize">{db.difficulty}</span>
                  <span className="font-mono text-[11px] text-[#4d5247]">
                    {db.correct_count}/{db.question_count} correct · {db.earned_points}/
                    {db.max_points} pts ({db.accuracy_percent}%)
                  </span>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      {/* Question-by-Question Review Controls */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-mono text-[10.5px] font-semibold tracking-[0.08em] text-[#6d7064] uppercase">
          Detailed Answer Review ({filteredItems.length}/{review_items.length})
        </h3>
        <div className="inline-flex flex-wrap gap-1 rounded-full border border-[#e3ddd0] bg-[#f4f1e8] p-1">
          {(
            [
              ['all', `All (${review_items.length})`],
              ['wrong', `Needs Review (${review_items.filter((r) => !r.student_answer.is_correct).length})`],
              ['flagged', `Flagged (${attempt.flagged_count})`],
              ['correct', `Correct (${attempt.correct_count})`],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setFilter(id)}
              className={`cursor-pointer rounded-full px-3 py-1 text-[11px] font-medium ${
                filter === id
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#4d5247] hover:bg-[#e8e3d6]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Reviewed Questions */}
      <div className="space-y-4">
        {filteredItems.map((item) => {
          const { question, student_answer, explanation } = item
          const isCorrect = Boolean(student_answer.is_correct)
          const isPartial = Boolean(student_answer.is_partial)
          const studentSummary = formatStudentAnswerSummary(item)
          const correctSummary = formatCorrectAnswerSummary(item)
          const snippetPreview = question.source_refs[0]?.quote_snippet ?? ''

          return (
            <article
              key={question.id}
              data-review-question={question.id}
              className="space-y-3 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ece7da] pb-2.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-mono text-[10px] font-semibold ${
                      isCorrect
                        ? 'border border-[#cfe0ce] bg-[#eef5ed] text-[#213a23]'
                        : isPartial
                          ? 'border border-[#e3d2ab] bg-[#fcf6e8] text-[#5e4716]'
                          : 'border border-[#ebcbc2] bg-[#f8eae6] text-[#7e3022]'
                    }`}
                  >
                    {isCorrect ? (
                      <CheckCircle2 className="h-3 w-3" />
                    ) : (
                      <XCircle className="h-3 w-3" />
                    )}
                    {isCorrect ? 'Correct' : isPartial ? 'Partial Credit' : 'Incorrect'}
                  </span>
                  <span className="font-mono text-[10px] text-[#5c6155]">
                    Question {question.order_index + 1} · {question.question_type.replace('_', ' ')} ·{' '}
                    {student_answer.earned_points ?? 0}/{question.points} pts
                  </span>
                  {student_answer.grading_method && (
                    <span className="rounded-full border border-[#ded8ca] bg-white px-2 py-0.5 font-mono text-[9.5px] text-[#6d7064]">
                      {student_answer.grading_method.replace('_', ' ')}
                    </span>
                  )}
                </div>

                {question.topic_title && (
                  <span className="font-mono text-[10px] text-[#787c70]">
                    {question.topic_title}
                  </span>
                )}
              </div>

              <div className="font-serif text-base leading-relaxed text-[#1f241d]">
                <RichMathText text={question.prompt} />
              </div>

              {question.prompt_latex && (
                <div className="rounded-xl border border-[#e3ddd0] bg-white p-3">
                  <MathRenderer latex={question.prompt_latex} displayMode />
                </div>
              )}

              {question.visual_component && (
                <div className="rounded-xl border border-[#e3ddd0] bg-white p-3">
                  <VisualComponentRenderer spec={question.visual_component} />
                </div>
              )}

              {/* Student Answer vs Verified Answer Comparison */}
              <div className="grid grid-cols-1 gap-2.5 text-xs md:grid-cols-2">
                <div
                  className={`rounded-xl border p-3 ${
                    isCorrect
                      ? 'border-[#cfe0ce] bg-[#f3f9f2]'
                      : 'border-[#ebcbc2] bg-[#fdf5f3]'
                  }`}
                >
                  <div className="font-mono text-[9.5px] font-semibold text-[#6d7064] uppercase">
                    Your Answer
                  </div>
                  <div className="mt-1 text-[#1f241d]">
                    <RichMathText text={studentSummary} />
                  </div>
                </div>

                <div className="rounded-xl border border-[#cfe0ce] bg-[#f3f9f2] p-3">
                  <div className="font-mono text-[9.5px] font-semibold text-[#2f5233] uppercase">
                    Verified Answer Key
                  </div>
                  <div className="mt-1 font-medium text-[#1f241d]">
                    <RichMathText text={correctSummary} />
                  </div>
                </div>
              </div>

              {student_answer.grading_feedback && (
                <p className="text-xs text-[#4d5247]">
                  <strong>Grading Note:</strong> {student_answer.grading_feedback}
                </p>
              )}

              {/* Pedagogical Reasoning & Common Misconception */}
              <div className="space-y-2 rounded-xl border border-[#e3ddd0] bg-white p-3.5 text-xs text-[#2b3028]">
                <p className="font-medium">
                  <RichMathText text={explanation.summary} />
                </p>
                {explanation.reasoning_steps.length > 0 && (
                  <ol className="list-decimal space-y-1 pl-4">
                    {explanation.reasoning_steps.map((step, sIdx) => (
                      <li key={sIdx}>
                        <RichMathText text={step} />
                      </li>
                    ))}
                  </ol>
                )}
                {explanation.common_misconception && (
                  <p className="rounded-lg bg-[#fbf6ea] px-3 py-1.5 text-[11px] text-[#59441d]">
                    <strong>Common Misconception:</strong>{' '}
                    <RichMathText text={explanation.common_misconception} />
                  </p>
                )}
                {explanation.key_takeaway && (
                  <p className="font-mono text-[10.5px] text-[#2d3b31]">
                    Key Takeaway: <RichMathText text={explanation.key_takeaway} inlineOnly />
                  </p>
                )}
              </div>

              {/* Citations + Lecture Jump */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <SourceRefList
                  refs={question.source_refs}
                  sections={sections}
                  onInspectPage={onInspectPage}
                />

                {onJumpToLecture && (quiz.lecture_id || question.lecture_segment_id) && (
                  <button
                    type="button"
                    onClick={() => onJumpToLecture(question.lecture_segment_id)}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] font-medium text-[#3c4036] hover:border-[#2d3b31]"
                  >
                    <GraduationCap className="h-3.5 w-3.5 text-[#355c37]" />
                    <span>Open in Lecture</span>
                  </button>
                )}
              </div>

              {/* Direct AI Tutor Cross-Integration Quick Actions */}
              <div className="flex flex-wrap items-center gap-1.5 border-t border-[#ece7da] pt-2.5">
                <span className="mr-1 font-mono text-[9.5px] font-semibold text-[#787c70] uppercase">
                  Ask AI Tutor:
                </span>
                <button
                  type="button"
                  onClick={() =>
                    onAskTutor(
                      `Explain step by step why the verified answer (${correctSummary}) is correct for this question: "${question.prompt}".`,
                    )
                  }
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] text-[#2d3b31] hover:border-[#2d3b31]"
                >
                  <HelpCircle className="h-3 w-3 text-[#b85d38]" />
                  <span>Explain why this answer is correct</span>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    onAskTutor(
                      `Teach me the concept "${question.topic_title || question.prompt.slice(0, 80)}" again from the beginning using PDF page ${question.source_refs[0]?.page_number ?? 1}.`,
                    )
                  }
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] text-[#2d3b31] hover:border-[#2d3b31]"
                >
                  <BookOpen className="h-3 w-3 text-[#355c37]" />
                  <span>Teach me this concept again</span>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    onAskTutor(
                      `Give me another similar worked practice problem like: "${question.prompt}" and walk through its solution.`,
                    )
                  }
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] text-[#2d3b31] hover:border-[#2d3b31]"
                >
                  <Sparkles className="h-3 w-3 text-[#b85d38]" />
                  <span>Give me another similar question</span>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    onAskTutor(
                      `Explain the exact source passage on page ${question.source_refs[0]?.page_number ?? 1}${snippetPreview ? ` ("${snippetPreview}")` : ''} behind this question.`,
                    )
                  }
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] text-[#2d3b31] hover:border-[#2d3b31]"
                >
                  <MessageSquarePlus className="h-3 w-3 text-[#355c37]" />
                  <span>Explain the source passage</span>
                </button>
              </div>
            </article>
          )
        })}
      </div>
    </div>
  )
}
