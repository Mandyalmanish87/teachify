import { useMemo, useState } from 'react'
import {
  AlertCircle,
  BookMarked,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Compass,
  GitBranch,
  HelpCircle,
  Loader2,
  Presentation,
  RefreshCw,
  Sigma,
  Sparkles,
} from 'lucide-react'
import type { DocumentDetail } from '../../types/document'
import type {
  Curriculum,
  CurriculumDepth,
  CurriculumFocus,
  CurriculumGenerationStatus,
  CurriculumLength,
  CurriculumLesson,
  CurriculumPreferences,
} from '../../types/curriculum'
import type {
  DocumentKnowledgeResponse,
  KnowledgeConcept,
  KnowledgeEquation,
  KnowledgeTopic,
} from '../../types/knowledge'
import { MathRenderer } from '../Math/MathRenderer'
import { RichMathText } from '../Math/RichMathText'

interface CurriculumPanelProps {
  document: DocumentDetail
  knowledge: DocumentKnowledgeResponse | null
  curriculum: Curriculum | null
  status: CurriculumGenerationStatus | null
  busy: boolean
  error: string
  activeClassroomLessonId?: string | null
  onBuildCurriculum: (
    preferences: CurriculumPreferences,
    options?: { force?: boolean; resume?: boolean },
  ) => Promise<void>
  onRegenerate: (preferences: CurriculumPreferences) => Promise<void>
  onOpenKnowledgeTab: () => void
  onOpenLessonInClassroom: (lesson: CurriculumLesson) => void
  onOpenLessonLecture?: (lesson: CurriculumLesson) => void
  onInspectPage: (pageNumber: number) => void
}

function difficultyBadgeClasses(difficulty: CurriculumLesson['difficulty']): string {
  switch (difficulty) {
    case 'beginner':
      return 'bg-[#e8f1e7] text-[#355c37] border-[#cde0cb]'
    case 'advanced':
      return 'bg-[#fbefed] text-[#8f2e24] border-[#e6c4be]'
    default:
      return 'bg-[#f8efe7] text-[#8d4b26] border-[#e7cfc0]'
  }
}

export function CurriculumPanel({
  document,
  knowledge,
  curriculum,
  status,
  busy,
  error,
  activeClassroomLessonId = null,
  onBuildCurriculum,
  onRegenerate,
  onOpenKnowledgeTab,
  onOpenLessonInClassroom,
  onOpenLessonLecture,
  onInspectPage,
}: CurriculumPanelProps) {
  const [depth, setDepth] = useState<CurriculumDepth>(
    curriculum?.preferences.depth ?? 'standard',
  )
  const [focus, setFocus] = useState<CurriculumFocus>(
    curriculum?.preferences.focus ?? 'balanced',
  )
  const [lessonLength, setLessonLength] = useState<CurriculumLength>(
    curriculum?.preferences.lesson_length ?? 'standard',
  )
  const [expandedLessonIds, setExpandedLessonIds] = useState<Set<string>>(new Set())

  const knowledgeIndexes = useMemo(() => {
    const topics = new Map<string, KnowledgeTopic>()
    const concepts = new Map<string, KnowledgeConcept>()
    const equations = new Map<string, KnowledgeEquation>()
    if (!knowledge) return { topics, concepts, equations }

    for (const ch of knowledge.chapters) {
      for (const topic of ch.topics) {
        topics.set(topic.id, topic)
        for (const c of topic.key_concepts) concepts.set(c.id, c)
        for (const eq of topic.equations) equations.set(eq.id, eq)
      }
    }
    return { topics, concepts, equations }
  }, [knowledge])

  const hasKnowledge = Boolean(
    knowledge &&
      knowledge.overview.understanding_status === 'completed' &&
      knowledge.chapters.length > 0,
  )

  const effectiveStatus = busy
    ? 'processing'
    : status?.status ?? (curriculum ? 'ready' : 'not_started')

  const canResume =
    !busy &&
    status?.status === 'partially_completed' &&
    status.completed_steps > 0

  const currentPrefs: CurriculumPreferences = {
    depth,
    focus,
    lesson_length: lessonLength,
    study_time_minutes: null,
  }

  function toggleLessonDetails(lessonId: string) {
    setExpandedLessonIds((prev) => {
      const next = new Set(prev)
      if (next.has(lessonId)) next.delete(lessonId)
      else next.add(lessonId)
      return next
    })
  }

  return (
    <section
      aria-label="Curriculum Planner"
      className="space-y-5 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-6 shadow-[0_14px_38px_rgba(45,42,33,0.05)]"
    >
      {/* Header & Customization Controls */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#ece7dc] pb-4">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {effectiveStatus === 'processing' ? (
              <Loader2 className="h-4 w-4 animate-spin text-[#b85d38]" />
            ) : effectiveStatus === 'failed' ? (
              <AlertCircle className="h-4 w-4 text-[#9c3227]" />
            ) : effectiveStatus === 'ready' && curriculum ? (
              <CheckCircle2 className="h-4 w-4 text-[#436b4f]" />
            ) : (
              <Compass className="h-4 w-4 text-[#b85d38]" />
            )}
            <span className="font-mono text-[10px] tracking-[0.14em] text-[#6d7064] uppercase">
              {effectiveStatus === 'processing'
                ? status && status.total_steps > 0
                  ? `Planning Step ${status.completed_steps}/${status.total_steps}`
                  : 'Sequencing Curriculum…'
                : effectiveStatus === 'partially_completed'
                  ? `Paused · Step ${status?.completed_steps ?? 0}/${status?.total_steps ?? 0} saved`
                  : effectiveStatus === 'failed'
                    ? 'Curriculum Build Failed'
                    : curriculum
                      ? `Dependency-Validated Curriculum · v${curriculum.planner_version}`
                      : 'Day 7 · Intelligent Curriculum Planner'}
            </span>
          </div>

          <h2 className="mt-1.5 mb-1 font-serif text-2xl font-medium text-[#1f241d]">
            {curriculum?.title || 'Structured Teaching Curriculum'}
          </h2>
          <p className="m-0 text-xs leading-relaxed text-[#5c6155]">
            {busy && status?.message
              ? status.message
              : curriculum?.description ||
                `Transforms Day 6 extracted concepts, equations, and prerequisite dependencies for ${document.metadata.title || document.filename} into an ordered teaching plan.`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!hasKnowledge ? (
            <button
              type="button"
              onClick={onOpenKnowledgeTab}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#b85d38] px-4 py-2 text-xs font-medium text-white hover:bg-[#9c4c2b]"
            >
              <BookMarked className="h-3.5 w-3.5" />
              <span>Run Document Understanding First</span>
            </button>
          ) : (
            <>
              {canResume && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void onBuildCurriculum(currentPrefs, { force: false, resume: true })
                  }
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#b85d38] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#9c4c2b] disabled:opacity-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span>Resume Build</span>
                </button>
              )}

              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  curriculum
                    ? void onRegenerate(currentPrefs)
                    : void onBuildCurriculum(currentPrefs, { force: false, resume: true })
                }
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-4 py-2 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {busy ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5 text-[#f2a679]" />
                )}
                <span>
                  {busy
                    ? 'Building Curriculum…'
                    : curriculum
                      ? 'Regenerate Curriculum'
                      : 'Build Curriculum'}
                </span>
              </button>
            </>
          )}
        </div>
      </div>

      {/* Compact Learner Customization Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div>
          <label
            htmlFor="curriculum-depth"
            className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#787c70] uppercase"
          >
            Learning Depth
          </label>
          <select
            id="curriculum-depth"
            value={depth}
            disabled={busy}
            onChange={(e) => setDepth(e.target.value as CurriculumDepth)}
            className="w-full rounded-lg border border-[#ded8ca] bg-[#f8f6f0] px-3 py-1.5 text-xs text-[#262923]"
          >
            <option value="beginner_friendly">Beginner-friendly</option>
            <option value="standard">Standard academic depth</option>
            <option value="detailed_mastery">Detailed mastery</option>
          </select>
        </div>

        <div>
          <label
            htmlFor="curriculum-focus"
            className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#787c70] uppercase"
          >
            Teaching Focus
          </label>
          <select
            id="curriculum-focus"
            value={focus}
            disabled={busy}
            onChange={(e) => setFocus(e.target.value as CurriculumFocus)}
            className="w-full rounded-lg border border-[#ded8ca] bg-[#f8f6f0] px-3 py-1.5 text-xs text-[#262923]"
          >
            <option value="balanced">Balanced progression</option>
            <option value="concept_first">Concept-first intuition</option>
            <option value="exam_oriented">Exam-oriented problems</option>
          </select>
        </div>

        <div>
          <label
            htmlFor="curriculum-length"
            className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#787c70] uppercase"
          >
            Lesson Duration Preference
          </label>
          <select
            id="curriculum-length"
            value={lessonLength}
            disabled={busy}
            onChange={(e) => setLessonLength(e.target.value as CurriculumLength)}
            className="w-full rounded-lg border border-[#ded8ca] bg-[#f8f6f0] px-3 py-1.5 text-xs text-[#262923]"
          >
            <option value="short">Shorter focused lessons</option>
            <option value="standard">Standard lessons</option>
            <option value="long">Longer lecture modules</option>
          </select>
        </div>
      </div>

      {/* Honest Error & Retry Alert */}
      {(error || effectiveStatus === 'failed' || effectiveStatus === 'partially_completed') && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e3c3be] bg-[#fbefed] px-4 py-3 text-xs text-[#8f2e24]"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              {error ||
                status?.error_detail ||
                status?.message ||
                'Curriculum generation failed.'}
            </span>
          </div>
          {hasKnowledge && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void onBuildCurriculum(currentPrefs, {
                  force: !canResume,
                  resume: canResume,
                })
              }
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-white px-3 py-1 font-medium text-[#7c231a] hover:bg-[#f7dedb] disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Retry</span>
            </button>
          )}
        </div>
      )}

      {!curriculum ? (
        <div className="rounded-xl border border-dashed border-[#d8d2c3] bg-[#f8f6f0]/70 p-6 text-center text-xs text-[#696d61]">
          {hasKnowledge
            ? `Knowledge structure ready (${knowledge?.overview.topic_count ?? 0} topics across ${knowledge?.overview.chapter_count ?? 0} chapters). Click Build Curriculum above to sequence prerequisite-validated lessons.`
            : 'Document Understanding must complete before generating a dependency-ordered curriculum.'}
        </div>
      ) : (
        <div className="space-y-4">
          {/* Curriculum Summary Metrics */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
              <span className="block font-mono text-[10px] text-[#787c70]">SUBJECT</span>
              <strong className="mt-0.5 block truncate text-sm font-semibold text-[#1f241d]">
                {curriculum.subject}
              </strong>
            </div>
            <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
              <span className="block font-mono text-[10px] text-[#787c70]">LESSONS</span>
              <strong className="mt-0.5 block text-lg font-semibold text-[#1f241d]">
                {curriculum.total_lessons}
              </strong>
            </div>
            <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
              <span className="block font-mono text-[10px] text-[#787c70]">
                EST. STUDY TIME
              </span>
              <strong className="mt-0.5 flex items-center gap-1 text-lg font-semibold text-[#1f241d]">
                <Clock className="h-4 w-4 text-[#b85d38]" />
                <span>~{curriculum.estimated_total_minutes} min</span>
              </strong>
            </div>
            <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
              <span className="block font-mono text-[10px] text-[#787c70]">ORDERING</span>
              <strong className="mt-0.5 block truncate text-sm font-semibold text-[#355c37]">
                DAG Verified
              </strong>
            </div>
          </div>

          <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-4 text-xs">
            <span className="block font-mono text-[10px] font-semibold text-[#787c70] uppercase">
              Pedagogical Sequence Rationale
            </span>
            <p className="mt-1 mb-2 leading-relaxed text-[#383d33]">
              {curriculum.sequence_rationale}
            </p>
            {curriculum.learning_objectives.length > 0 && (
              <div className="flex flex-wrap gap-1.5 border-t border-[#e4dfd2] pt-2.5">
                {curriculum.learning_objectives.map((obj, idx) => (
                  <span
                    key={idx}
                    className="rounded-full border border-[#ded8ca] bg-white px-2.5 py-0.5 text-[11px] text-[#2d3129]"
                  >
                    {obj}
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* Ordered Learning Path Cards */}
          <div className="space-y-3" aria-label="Curriculum Lesson Sequence">
            {curriculum.lessons.map((lesson) => {
              const isExpanded = expandedLessonIds.has(lesson.id)
              const isOpenInClassroom = activeClassroomLessonId === lesson.id
              const lessonTopics = lesson.topic_ids
                .map((id) => knowledgeIndexes.topics.get(id))
                .filter((t): t is KnowledgeTopic => Boolean(t))
              const lessonConcepts = lesson.concept_ids
                .map((id) => knowledgeIndexes.concepts.get(id))
                .filter((c): c is KnowledgeConcept => Boolean(c))
              const lessonEquations = lesson.equation_ids
                .map((id) => knowledgeIndexes.equations.get(id))
                .filter((eq): eq is KnowledgeEquation => Boolean(eq))

              return (
                <article
                  key={lesson.id}
                  className={`rounded-xl border p-4 transition-colors ${
                    isOpenInClassroom
                      ? 'border-[#b85d38] bg-[#f9f2ec]'
                      : 'border-[#e4dfd2] bg-white hover:border-[#cfc7b6]'
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-md bg-[#2d3b31] px-2 py-0.5 font-mono text-[10px] font-medium text-[#fcfbf7]">
                          LESSON {lesson.order_index + 1}
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase ${difficultyBadgeClasses(lesson.difficulty)}`}
                        >
                          {lesson.difficulty}
                        </span>
                        <span className="font-mono text-[10px] text-[#787c70]">
                          ~{lesson.estimated_minutes} min est. · {lesson.topic_ids.length}{' '}
                          {lesson.topic_ids.length === 1 ? 'topic' : 'topics'} ·{' '}
                          {lesson.equation_ids.length} eq
                        </span>
                      </div>

                      <h3 className="mt-1.5 mb-1 font-serif text-lg font-medium text-[#1f241d]">
                        {lesson.title}
                      </h3>
                      <p className="m-0 text-xs leading-relaxed text-[#55594f]">
                        <RichMathText text={lesson.short_description} />
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        onClick={() => toggleLessonDetails(lesson.id)}
                        className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-[#f8f6f0] px-2.5 py-1.5 text-xs font-medium text-[#2d3129] hover:border-[#b85d38]"
                      >
                        {isExpanded ? (
                          <ChevronDown className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5" />
                        )}
                        <span>{isExpanded ? 'Hide Details' : 'Details'}</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => onOpenLessonInClassroom(lesson)}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
                      >
                        <Presentation className="h-3.5 w-3.5 text-[#f2a679]" />
                        <span>{isOpenInClassroom ? 'Active on Board' : 'Open in Classroom'}</span>
                      </button>

                      {onOpenLessonLecture && (
                        <button
                          type="button"
                          onClick={() => onOpenLessonLecture(lesson)}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#b85d38]/40 bg-[#f8efe7] px-3 py-1.5 text-xs font-medium text-[#7c3d23] hover:border-[#b85d38] hover:bg-[#f4e4d6]"
                        >
                          <Sparkles className="h-3.5 w-3.5 text-[#b85d38]" />
                          <span>Start Lecture</span>
                        </button>
                      )}
                    </div>
                  </div>

                  {isExpanded && (
                    <div className="mt-4 space-y-3 border-t border-[#ece7dc] pt-3.5 text-xs">
                      <p className="m-0 leading-relaxed text-[#2d3129]">
                        <RichMathText text={lesson.detailed_description} />
                      </p>

                      {/* Source Pages */}
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-[10px] text-[#787c70]">SOURCE PAGES:</span>
                        {lesson.source_pages.map((p) => (
                          <button
                            key={p}
                            type="button"
                            onClick={() => onInspectPage(p)}
                            className="cursor-pointer rounded border border-[#ded8ca] bg-[#f8f6f0] px-2 py-0.5 font-mono text-[10px] font-medium text-[#6e3f23] hover:border-[#b85d38] hover:bg-[#f6ece3]"
                          >
                            p. {p}
                          </button>
                        ))}
                      </div>

                      {/* Topics & Prerequisites */}
                      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                        <div className="rounded-lg border border-[#ece7dc] bg-[#f8f6f0] p-3">
                          <span className="block font-mono text-[10px] font-semibold text-[#2d3b31] uppercase">
                            Topics Covered ({lessonTopics.length || lesson.topic_ids.length})
                          </span>
                          <ul className="mt-1.5 mb-0 space-y-1 pl-4 text-[#383d33]">
                            {(lessonTopics.length
                              ? lessonTopics.map((t) => `${t.title} (p. ${t.start_page}–${t.end_page})`)
                              : lesson.topic_ids
                            ).map((label, idx) => (
                              <li key={idx}>{label}</li>
                            ))}
                          </ul>
                        </div>

                        <div className="rounded-lg border border-[#ece7dc] bg-[#f8f6f0] p-3">
                          <span className="flex items-center gap-1 font-mono text-[10px] font-semibold text-[#436b4f] uppercase">
                            <GitBranch className="h-3 w-3" />
                            <span>Prerequisites & Objectives</span>
                          </span>
                          {lesson.prerequisites.length > 0 && (
                            <p className="mt-1 mb-1 text-[11px] text-[#6d7064]">
                              Builds on:{' '}
                              {lesson.prerequisites
                                .map(
                                  (e) =>
                                    knowledgeIndexes.topics.get(e.prerequisite_topic_id)?.title ??
                                    e.prerequisite_topic_id,
                                )
                                .join(', ')}
                            </p>
                          )}
                          <ul className="mt-1 mb-0 space-y-1 pl-4 text-[#383d33]">
                            {lesson.learning_objectives.map((obj, idx) => (
                              <li key={idx}>
                                <RichMathText text={obj} />
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>

                      {/* Key Concepts & Equations */}
                      {(lessonConcepts.length > 0 || lessonEquations.length > 0) && (
                        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                          {lessonConcepts.length > 0 && (
                            <div className="rounded-lg border border-[#ece7dc] bg-[#faf9f5] p-3">
                              <span className="block font-mono text-[10px] font-semibold text-[#787c70] uppercase">
                                Key Concepts ({lessonConcepts.length})
                              </span>
                              <ul className="mt-1.5 mb-0 space-y-1.5 pl-4 text-[#2d3129]">
                                {lessonConcepts.slice(0, 6).map((c) => (
                                  <li key={c.id}>
                                    <strong>{c.name}:</strong>{' '}
                                    <RichMathText text={c.definition} />
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}

                          {lessonEquations.length > 0 && (
                            <div className="rounded-lg border border-[#ece7dc] bg-[#faf9f5] p-3">
                              <span className="flex items-center gap-1 font-mono text-[10px] font-semibold text-[#b85d38] uppercase">
                                <Sigma className="h-3 w-3" />
                                <span>Equations ({lessonEquations.length})</span>
                              </span>
                              <div className="mt-1.5 space-y-1.5">
                                {lessonEquations.map((eq, idx) => (
                                  <MathRenderer
                                    key={eq.id}
                                    latex={eq.latex}
                                    displayMode={false}
                                    label={eq.name}
                                    number={idx + 1}
                                    compact
                                  />
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      )}

                      {/* Grounded Checkpoints */}
                      {lesson.checkpoints.length > 0 && (
                        <div className="rounded-lg border border-[#dfd8c8] bg-[#f6f1e6] p-3">
                          <span className="flex items-center gap-1 font-mono text-[10px] font-semibold text-[#8d4b26] uppercase">
                            <HelpCircle className="h-3 w-3" />
                            <span>Understanding Checkpoint</span>
                          </span>
                          {lesson.checkpoints.map((cp) => (
                            <div key={cp.id} className="mt-1.5">
                              <p className="m-0 font-medium text-[#1f241d]">
                                <RichMathText text={cp.question} />
                              </p>
                              <p className="mt-0.5 mb-0 text-[11px] text-[#55594f]">
                                Target outcome:{' '}
                                <RichMathText text={cp.expected_learning_outcome} />
                              </p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </article>
              )
            })}
          </div>
        </div>
      )}
    </section>
  )
}
