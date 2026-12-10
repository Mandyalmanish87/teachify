import { useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  BarChart3,
  BookOpen,
  Clock,
  Layers,
  Loader2,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react'
import type { CurriculumLesson } from '../../types/curriculum'
import type { KnowledgeTopic } from '../../types/knowledge'
import type { LectureSummary } from '../../types/lecture'
import type {
  DocumentQuizAnalyticsResponse,
  QuizDifficulty,
  QuizGenerateRequest,
  QuizMode,
  QuizPreset,
  QuizQuestionType,
  QuizScope,
  QuizSummary,
} from '../../types/quiz'

const ALL_TYPE_OPTIONS: Array<{ id: QuizQuestionType; label: string }> = [
  { id: 'single_choice', label: 'Single Choice' },
  { id: 'multiple_choice', label: 'Multiple Choice' },
  { id: 'true_false', label: 'True / False' },
  { id: 'short_answer', label: 'Short Answer' },
  { id: 'numerical', label: 'Numerical (+Units)' },
  { id: 'fill_blank', label: 'Fill in the Blank' },
  { id: 'conceptual_reasoning', label: 'Conceptual Reasoning' },
  { id: 'equation_interpretation', label: 'Equation Interpretation' },
  { id: 'sequence_ordering', label: 'Sequence Ordering' },
]

const PRESETS: Array<{ id: QuizPreset; label: string; count: number }> = [
  { id: 'quick_5', label: 'Quick Check (5)', count: 5 },
  { id: 'topic_10', label: 'Topic Quiz (10)', count: 10 },
  { id: 'lesson_15', label: 'Lesson Exam (15)', count: 15 },
  { id: 'comprehensive_20', label: 'Comprehensive (20)', count: 20 },
]

interface QuizHubViewProps {
  documentId: string
  documentFilename: string
  topics: KnowledgeTopic[]
  curriculumLessons: CurriculumLesson[]
  lectures: LectureSummary[]
  activeLectureId: string | null
  activeCurriculumId: string | null
  activeLessonId: string | null
  quizzes: QuizSummary[]
  analytics: DocumentQuizAnalyticsResponse | null
  loading: boolean
  generating: boolean
  error: string
  onGenerateQuiz: (req: QuizGenerateRequest) => Promise<void>
  onStartQuiz: (quizId: string, mode: QuizMode) => Promise<void>
  onResumeAttempt: (attemptId: string) => Promise<void>
  onViewResults: (attemptId: string) => Promise<void>
  onDeleteQuiz: (quizId: string) => Promise<void>
  onRefresh: () => Promise<void>
}

export function QuizHubView({
  documentId,
  documentFilename,
  topics,
  curriculumLessons,
  lectures,
  activeLectureId,
  activeCurriculumId,
  activeLessonId,
  quizzes,
  analytics,
  loading,
  generating,
  error,
  onGenerateQuiz,
  onStartQuiz,
  onResumeAttempt,
  onViewResults,
  onDeleteQuiz,
  onRefresh,
}: QuizHubViewProps) {
  const defaultScope: QuizScope = activeLectureId
    ? 'lecture'
    : activeLessonId
      ? 'lesson'
      : topics.length > 0
        ? 'topic'
        : 'document'

  const [preset, setPreset] = useState<QuizPreset>('topic_10')
  const [customCount, setCustomCount] = useState<number>(10)
  const [scope, setScope] = useState<QuizScope>(defaultScope)
  const [selectedTopicId, setSelectedTopicId] = useState<string>(topics[0]?.id ?? '')
  const [selectedLessonId, setSelectedLessonId] = useState<string>(
    activeLessonId ?? curriculumLessons[0]?.id ?? '',
  )
  const [selectedLectureId, setSelectedLectureId] = useState<string>(
    activeLectureId ?? lectures[0]?.id ?? '',
  )
  const [difficulty, setDifficulty] = useState<QuizDifficulty>('mixed')
  const [mode, setMode] = useState<QuizMode>('practice')
  const [timedEnabled, setTimedEnabled] = useState<boolean>(false)
  const [timeMinutes, setTimeMinutes] = useState<number>(15)
  const [negativeMarking, setNegativeMarking] = useState<boolean>(false)
  const [randomizeOrder, setRandomizeOrder] = useState<boolean>(false)
  const [selectedTypes, setSelectedTypes] = useState<QuizQuestionType[]>([
    'single_choice',
    'multiple_choice',
    'true_false',
    'numerical',
    'fill_blank',
    'conceptual_reasoning',
    'equation_interpretation',
    'sequence_ordering',
  ])
  const [focusPrompt, setFocusPrompt] = useState('')
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null)
  const [configOpen, setConfigOpen] = useState<boolean>(quizzes.length === 0)

  useEffect(() => {
    if (!selectedTopicId && topics[0]?.id) setSelectedTopicId(topics[0].id)
  }, [topics, selectedTopicId])

  useEffect(() => {
    const fallbackLes = activeLessonId ?? curriculumLessons[0]?.id ?? ''
    if (!selectedLessonId && fallbackLes) setSelectedLessonId(fallbackLes)
  }, [activeLessonId, curriculumLessons, selectedLessonId])

  useEffect(() => {
    const fallbackLec = activeLectureId ?? lectures[0]?.id ?? ''
    if (!selectedLectureId && fallbackLec) setSelectedLectureId(fallbackLec)
  }, [activeLectureId, lectures, selectedLectureId])

  const resolvedCount = useMemo(() => {
    if (preset === 'custom') return Math.max(1, Math.min(25, customCount))
    return PRESETS.find((p) => p.id === preset)?.count ?? 10
  }, [preset, customCount])

  function toggleQuestionType(t: QuizQuestionType) {
    setSelectedTypes((prev) => {
      if (prev.includes(t)) {
        if (prev.length === 1) return prev
        return prev.filter((item) => item !== t)
      }
      return [...prev, t]
    })
  }

  async function handleSubmitGenerate(e: React.FormEvent) {
    e.preventDefault()
    const topicIds =
      scope === 'topic' && selectedTopicId ? [selectedTopicId] : []
    await onGenerateQuiz({
      document_id: documentId,
      curriculum_id: activeCurriculumId,
      lesson_id: scope === 'lesson' ? selectedLessonId || null : activeLessonId,
      lecture_id: scope === 'lecture' ? selectedLectureId || null : null,
      topic_ids: topicIds,
      scope,
      preset,
      question_count: resolvedCount,
      difficulty,
      question_types: selectedTypes,
      mode,
      time_limit_seconds: timedEnabled ? Math.max(60, timeMinutes * 60) : null,
      negative_marking_enabled: negativeMarking,
      negative_marking_fraction: 0.25,
      randomize_question_order: randomizeOrder,
      randomize_option_order: true,
      focus_prompt: focusPrompt.trim(),
    })
    setConfigOpen(false)
  }

  return (
    <div className="space-y-5">
      {/* Header Card */}
      <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="font-mono text-[10px] font-semibold tracking-[0.12em] text-[#787c70] uppercase">
              Practice & Quizzes · {documentFilename}
            </p>
            <h2 className="mt-1 font-serif text-xl font-medium text-[#1f241d]">
              Test Your Understanding from the Source PDF
            </h2>
            <p className="mt-1 max-w-2xl text-xs leading-relaxed text-[#5c6155]">
              Every question, numerical calculation, derivation ordering, and explanation is
              verified against your extracted PDF pages and lectures.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void onRefresh()}
              disabled={loading}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#3c4036] hover:border-[#2d3b31]"
            >
              <RotateCcw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              onClick={() => setConfigOpen((prev) => !prev)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-3.5 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>{configOpen ? 'Hide Builder' : 'New Quiz'}</span>
            </button>
          </div>
        </div>

        {/* Real SQLite Learning Analytics Summary */}
        <div className="mt-4 rounded-xl border border-[#e6e1d4] bg-[#f8f6f0] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-mono text-[10px] font-semibold tracking-[0.08em] text-[#4d5247] uppercase">
              <BarChart3 className="h-3.5 w-3.5 text-[#355c37]" />
              Stored Performance Analytics
            </span>
            {analytics && analytics.total_completed_attempts > 0 && (
              <span className="font-mono text-[10.5px] text-[#5c6155]">
                {analytics.total_completed_attempts} completed attempt
                {analytics.total_completed_attempts === 1 ? '' : 's'}
              </span>
            )}
          </div>

          {!analytics || analytics.total_completed_attempts === 0 ? (
            <p className="mt-2 text-xs text-[#6d7064]">
              No completed quiz attempts recorded yet for this document. Complete a quiz to unlock
              topic mastery tracking and weak-area diagnostics.
            </p>
          ) : (
            <div className="mt-3 space-y-3">
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <div className="rounded-lg border border-[#e3ddd0] bg-white px-3 py-2">
                  <div className="font-mono text-[9.5px] text-[#787c70] uppercase">Quizzes</div>
                  <div className="mt-0.5 font-serif text-lg font-medium text-[#1f241d]">
                    {analytics.total_quizzes}
                  </div>
                </div>
                <div className="rounded-lg border border-[#e3ddd0] bg-white px-3 py-2">
                  <div className="font-mono text-[9.5px] text-[#787c70] uppercase">
                    Avg Accuracy
                  </div>
                  <div className="mt-0.5 font-serif text-lg font-medium text-[#1f241d]">
                    {analytics.average_accuracy_percent ?? 0}%
                  </div>
                </div>
                <div className="rounded-lg border border-[#e3ddd0] bg-white px-3 py-2">
                  <div className="font-mono text-[9.5px] text-[#787c70] uppercase">Best Score</div>
                  <div className="mt-0.5 font-serif text-lg font-medium text-[#2f5233]">
                    {analytics.best_accuracy_percent ?? 0}%
                  </div>
                </div>
                <div className="rounded-lg border border-[#e3ddd0] bg-white px-3 py-2">
                  <div className="font-mono text-[9.5px] text-[#787c70] uppercase">Answered</div>
                  <div className="mt-0.5 font-serif text-lg font-medium text-[#1f241d]">
                    {analytics.total_questions_answered}
                  </div>
                </div>
              </div>

              {analytics.weak_topics.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span className="font-mono text-[10px] font-semibold text-[#9c4c2b] uppercase">
                    Needs Review:
                  </span>
                  {analytics.weak_topics.map((topic) => (
                    <span
                      key={topic}
                      className="rounded-full border border-[#ebcbc2] bg-[#f8eae6] px-2.5 py-0.5 text-[11px] font-medium text-[#7e3022]"
                    >
                      {topic}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-[#ebcbc2] bg-[#f8eae6] px-4 py-3 text-xs text-[#7e3022]"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-semibold">Quiz Error</p>
            <p className="mt-0.5">{error}</p>
          </div>
        </div>
      )}

      {/* Quiz Generator Configuration Form */}
      {configOpen && (
        <form
          onSubmit={(e) => void handleSubmitGenerate(e)}
          className="space-y-4 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-serif text-base font-medium text-[#1f241d]">
              Configure Grounded Quiz
            </h3>
            <span className="font-mono text-[10px] text-[#6d7064]">
              Batch-validated against retrieved PDF passages
            </span>
          </div>

          {/* Presets */}
          <div>
            <span className="mb-1.5 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
              Quiz Size Preset
            </span>
            <div className="flex flex-wrap items-center gap-1.5">
              {PRESETS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => setPreset(p.id)}
                  className={`cursor-pointer rounded-xl border px-3 py-1.5 text-xs font-medium transition-colors ${
                    preset === p.id
                      ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                      : 'border-[#ded8ca] bg-white text-[#4d5247] hover:border-[#2d3b31]'
                  }`}
                >
                  {p.label}
                </button>
              ))}
              <button
                type="button"
                onClick={() => setPreset('custom')}
                className={`cursor-pointer rounded-xl border px-3 py-1.5 text-xs font-medium transition-colors ${
                  preset === 'custom'
                    ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                    : 'border-[#ded8ca] bg-white text-[#4d5247] hover:border-[#2d3b31]'
                }`}
              >
                Custom
              </button>
              {preset === 'custom' && (
                <input
                  type="number"
                  min={1}
                  max={25}
                  aria-label="Custom question count"
                  value={customCount}
                  onChange={(e) => setCustomCount(Number(e.target.value) || 5)}
                  className="w-20 rounded-xl border border-[#ded8ca] bg-white px-2.5 py-1.5 font-mono text-xs text-[#1f241d]"
                />
              )}
            </div>
          </div>

          {/* Scope + Difficulty + Mode */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <label className="block text-xs">
              <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                Study Scope
              </span>
              <select
                aria-label="Quiz scope"
                value={scope}
                onChange={(e) => setScope(e.target.value as QuizScope)}
                className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-2 text-xs text-[#1f241d]"
              >
                {topics.length > 0 && <option value="topic">Knowledge Graph Topic</option>}
                {curriculumLessons.length > 0 && (
                  <option value="lesson">Curriculum Lesson</option>
                )}
                {lectures.length > 0 && <option value="lecture">AI Lecture Session</option>}
                <option value="document">Entire Document</option>
              </select>
            </label>

            <label className="block text-xs">
              <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                Difficulty
              </span>
              <select
                aria-label="Quiz difficulty"
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value as QuizDifficulty)}
                className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-2 text-xs text-[#1f241d]"
              >
                <option value="mixed">Mixed Progression (Recommended)</option>
                <option value="easy">Easy · Core Recall</option>
                <option value="medium">Medium · Standard Problems</option>
                <option value="hard">Hard · Deep Derivation & Transfer</option>
              </select>
            </label>

            <label className="block text-xs">
              <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                Default Mode
              </span>
              <select
                aria-label="Quiz default mode"
                value={mode}
                onChange={(e) => setMode(e.target.value as QuizMode)}
                className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-2 text-xs text-[#1f241d]"
              >
                <option value="practice">Practice Mode (Hints & Check Answer)</option>
                <option value="assessment">Assessment Mode (Strict Exam Confidentiality)</option>
              </select>
            </label>
          </div>

          {/* Scope Sub-Selector */}
          {scope === 'topic' && topics.length > 0 && (
            <label className="block text-xs">
              <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                Target Topic
              </span>
              <select
                aria-label="Select quiz topic"
                value={selectedTopicId}
                onChange={(e) => setSelectedTopicId(e.target.value)}
                className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-2 text-xs text-[#1f241d]"
              >
                {topics.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.title} (pp. {t.start_page}–{t.end_page})
                  </option>
                ))}
              </select>
            </label>
          )}

          {scope === 'lesson' && curriculumLessons.length > 0 && (
            <label className="block text-xs">
              <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                Target Lesson
              </span>
              <select
                aria-label="Select quiz lesson"
                value={selectedLessonId}
                onChange={(e) => setSelectedLessonId(e.target.value)}
                className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-2 text-xs text-[#1f241d]"
              >
                {curriculumLessons.map((les) => (
                  <option key={les.id} value={les.id}>
                    {les.title} ({les.topic_ids.length} topics)
                  </option>
                ))}
              </select>
            </label>
          )}

          {scope === 'lecture' && lectures.length > 0 && (
            <label className="block text-xs">
              <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                Target Lecture
              </span>
              <select
                aria-label="Select quiz lecture"
                value={selectedLectureId}
                onChange={(e) => setSelectedLectureId(e.target.value)}
                className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-2 text-xs text-[#1f241d]"
              >
                {lectures.map((lec) => (
                  <option key={lec.id} value={lec.id}>
                    {lec.title} ({lec.segment_count} segments)
                  </option>
                ))}
              </select>
            </label>
          )}

          {/* Question Type Mix */}
          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <span className="font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
                Question Formats ({selectedTypes.length}/9 selected)
              </span>
              <button
                type="button"
                onClick={() => setSelectedTypes(ALL_TYPE_OPTIONS.map((t) => t.id))}
                className="cursor-pointer font-mono text-[10px] text-[#b85d38] underline"
              >
                Select All 9 Formats
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {ALL_TYPE_OPTIONS.map((opt) => {
                const active = selectedTypes.includes(opt.id)
                return (
                  <button
                    key={opt.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => toggleQuestionType(opt.id)}
                    className={`cursor-pointer rounded-lg border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                      active
                        ? 'border-[#355c37] bg-[#eef5ed] text-[#213a23]'
                        : 'border-[#ded8ca] bg-white text-[#6d7064] hover:border-[#2d3b31]'
                    }`}
                  >
                    {opt.label}
                  </button>
                )
              })}
            </div>
          </div>

          {/* Exam Options */}
          <div className="flex flex-wrap items-center gap-4 border-t border-[#ece7da] pt-3 text-xs text-[#3c4036]">
            <label className="inline-flex cursor-pointer items-center gap-1.5">
              <input
                type="checkbox"
                checked={timedEnabled}
                onChange={(e) => setTimedEnabled(e.target.checked)}
                className="accent-[#2d3b31]"
              />
              <span>Timed Quiz</span>
            </label>
            {timedEnabled && (
              <label className="inline-flex items-center gap-1.5">
                <span className="font-mono text-[10px] text-[#6d7064]">Minutes:</span>
                <input
                  type="number"
                  min={1}
                  max={180}
                  aria-label="Timer minutes"
                  value={timeMinutes}
                  onChange={(e) => setTimeMinutes(Number(e.target.value) || 10)}
                  className="w-16 rounded-lg border border-[#ded8ca] bg-white px-2 py-1 font-mono text-xs"
                />
              </label>
            )}
            <label className="inline-flex cursor-pointer items-center gap-1.5">
              <input
                type="checkbox"
                checked={negativeMarking}
                onChange={(e) => setNegativeMarking(e.target.checked)}
                className="accent-[#2d3b31]"
              />
              <span>Negative Marking (-25% wrong)</span>
            </label>
            <label className="inline-flex cursor-pointer items-center gap-1.5">
              <input
                type="checkbox"
                checked={randomizeOrder}
                onChange={(e) => setRandomizeOrder(e.target.checked)}
                className="accent-[#2d3b31]"
              />
              <span>Shuffle Question Order</span>
            </label>
          </div>

          {/* Focus Prompt + Generate CTA */}
          <div className="flex flex-wrap items-center gap-2.5">
            <input
              type="text"
              value={focusPrompt}
              onChange={(e) => setFocusPrompt(e.target.value)}
              placeholder="Optional focus (e.g. Thévenin voltage-divider numerical problems)"
              className="min-w-[240px] flex-1 rounded-xl border border-[#ded8ca] bg-white px-3 py-2 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
            />
            <button
              type="submit"
              disabled={generating}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#b85d38] px-4 py-2 text-xs font-medium text-white hover:bg-[#9c4c2b] disabled:opacity-55"
            >
              {generating ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Generating {resolvedCount} Questions…</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>Generate Quiz</span>
                </>
              )}
            </button>
          </div>
        </form>
      )}

      {/* Existing Quizzes Library */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-mono text-[10.5px] font-semibold tracking-[0.08em] text-[#6d7064] uppercase">
            Available Quizzes ({quizzes.length})
          </h3>
        </div>

        {loading && quizzes.length === 0 ? (
          <div className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-6 text-center text-xs text-[#6d7064]">
            Loading document quizzes…
          </div>
        ) : quizzes.length === 0 ? (
          <div className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-6 text-center text-xs text-[#5c6155]">
            No quizzes have been generated for this PDF yet. Configure a preset above and click{' '}
            <strong>Generate Quiz</strong>.
          </div>
        ) : (
          <div className="space-y-3">
            {quizzes.map((quiz) => {
              const latest = quiz.latest_attempt
              const canResume = latest && latest.status === 'in_progress'
              const canViewResults =
                latest && (latest.status === 'submitted' || latest.status === 'expired')
              return (
                <article
                  key={quiz.id}
                  className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-4 transition-colors hover:border-[#c8c0ae]"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded-full bg-[#2d3b31] px-2.5 py-0.5 font-mono text-[9.5px] text-[#fcfbf7] uppercase">
                          {quiz.scope}
                        </span>
                        <span className="rounded-full border border-[#ded8ca] bg-[#f4f1e8] px-2.5 py-0.5 font-mono text-[9.5px] text-[#4d5247]">
                          {quiz.question_count} questions · {quiz.total_points} pts
                        </span>
                        <span className="rounded-full border border-[#ded8ca] bg-white px-2.5 py-0.5 font-mono text-[9.5px] text-[#4d5247] capitalize">
                          {quiz.difficulty}
                        </span>
                        {quiz.time_limit_seconds && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-[#e2d4c2] bg-[#faf3ea] px-2.5 py-0.5 font-mono text-[9.5px] text-[#7a4b1f]">
                            <Clock className="h-3 w-3" />
                            {Math.round(quiz.time_limit_seconds / 60)} min
                          </span>
                        )}
                        {quiz.best_accuracy_percent !== null &&
                          quiz.best_accuracy_percent !== undefined && (
                            <span className="rounded-full border border-[#cfe0ce] bg-[#eef5ed] px-2.5 py-0.5 font-mono text-[9.5px] font-medium text-[#2f5233]">
                              Best: {quiz.best_accuracy_percent}%
                            </span>
                          )}
                      </div>
                      <h4 className="font-serif text-base font-medium text-[#1f241d]">
                        {quiz.title}
                      </h4>
                      <p className="text-xs leading-relaxed text-[#5c6155]">{quiz.description}</p>
                      <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[10.5px] text-[#787c70]">
                        <Layers className="h-3 w-3" />
                        <span>{quiz.question_types.map((t) => t.replace('_', ' ')).join(' · ')}</span>
                        {quiz.model && <span>· Model: {quiz.model}</span>}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {canResume && latest && (
                        <button
                          type="button"
                          onClick={() => void onResumeAttempt(latest.id)}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#b85d38] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#9c4c2b]"
                        >
                          <Play className="h-3.5 w-3.5" />
                          <span>
                            Resume ({latest.answered_count}/{quiz.question_count})
                          </span>
                        </button>
                      )}
                      {canViewResults && latest && (
                        <button
                          type="button"
                          onClick={() => void onViewResults(latest.id)}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#2d3b31] bg-white px-3 py-1.5 text-xs font-medium text-[#2d3b31] hover:bg-[#f4f1e8]"
                        >
                          <BookOpen className="h-3.5 w-3.5" />
                          <span>Last Results ({latest.accuracy_percent ?? 0}%)</span>
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => void onStartQuiz(quiz.id, 'practice')}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
                      >
                        <Play className="h-3.5 w-3.5" />
                        <span>Practice</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => void onStartQuiz(quiz.id, 'assessment')}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#3c4036] hover:border-[#2d3b31]"
                      >
                        <ShieldCheck className="h-3.5 w-3.5 text-[#355c37]" />
                        <span>Assessment</span>
                      </button>
                      {confirmDeleteId === quiz.id ? (
                        <span className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => {
                              setConfirmDeleteId(null)
                              void onDeleteQuiz(quiz.id)
                            }}
                            className="cursor-pointer rounded-lg bg-[#9c4c2b] px-2.5 py-1 text-[11px] font-medium text-white"
                          >
                            Confirm Delete
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white px-2 py-1 text-[11px] text-[#4d5247]"
                          >
                            Cancel
                          </button>
                        </span>
                      ) : (
                        <button
                          type="button"
                          aria-label={`Delete ${quiz.title}`}
                          onClick={() => setConfirmDeleteId(quiz.id)}
                          className="cursor-pointer rounded-xl border border-transparent p-1.5 text-[#787c70] hover:border-[#ebcbc2] hover:bg-[#f8eae6] hover:text-[#7e3022]"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </section>
    </div>
  )
}
