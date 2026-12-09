import { useEffect, useState } from 'react'
import { AlertCircle, Loader2, PlayCircle, RefreshCw, Sparkles } from 'lucide-react'
import type { DocumentDetail } from '../../types/document'
import type {
  LessonErrorInfo,
  LessonGenerationStatus,
  LessonPreferences,
  LessonSummary,
} from '../../types/lesson'

interface LessonGeneratorCardProps {
  document: DocumentDetail
  lessons: LessonSummary[]
  activeLessonId: string | null
  generating: boolean
  generationStatus: LessonGenerationStatus | null
  errorInfo: LessonErrorInfo | null
  onGenerate: (params: {
    selectedSectionId: string | null
    preferences: LessonPreferences
    forceRegenerate: boolean
  }) => Promise<void>
  onSelectSavedLesson: (lessonId: string) => void
}

export function LessonGeneratorCard({
  document,
  lessons,
  activeLessonId,
  generating,
  generationStatus,
  errorInfo,
  onGenerate,
  onSelectSavedLesson,
}: LessonGeneratorCardProps) {
  const [selectedSectionId, setSelectedSectionId] = useState<string>('')
  const [targetLevel, setTargetLevel] = useState<LessonPreferences['target_level']>('auto')
  const [pacing, setPacing] = useState<LessonPreferences['pacing']>('balanced')
  const [learningGoal, setLearningGoal] = useState('')
  const [focusNotes, setFocusNotes] = useState('')

  useEffect(() => {
    setSelectedSectionId('')
  }, [document.document_id])

  const canGenerate = document.has_selectable_text && !generating
  const hasPartialProgress =
    !generating &&
    generationStatus?.status === 'partial_failed' &&
    generationStatus.completed_topics > 0

  async function submit(forceRegenerate: boolean) {
    if (!canGenerate) return
    await onGenerate({
      selectedSectionId: selectedSectionId || null,
      preferences: {
        learning_goal: learningGoal.trim(),
        target_level: targetLevel,
        pacing,
        focus_notes: focusNotes.trim(),
      },
      forceRegenerate,
    })
  }

  return (
    <section className="rounded-[13px] border border-[#e4e0d6] bg-[#fbfaf6] p-6 shadow-[0_12px_35px_rgba(80,69,42,0.04)]">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#ece8de] pb-4">
        <div>
          <p className="m-0 font-mono text-[10px] tracking-[0.15em] text-[#a35e40]">
            PHASE 02 · AI LESSON PLANNER
          </p>
          <h3 className="mt-1 mb-1 font-serif text-xl font-medium text-[#262923]">
            Build a structured learning path
          </h3>
          <p className="m-0 text-xs text-[#6e6f66]">
            Runs staged generation (outline first, then topic-by-topic with page-scoped context
            and SQLite checkpoint recovery).
          </p>
        </div>

        {lessons.length > 0 && (
          <div className="flex flex-col items-end gap-1">
            <label
              htmlFor="saved-lessons-select"
              className="font-mono text-[10px] tracking-[0.08em] text-[#77786e]"
            >
              SAVED IN SQLITE ({lessons.length})
            </label>
            <select
              id="saved-lessons-select"
              value={activeLessonId ?? ''}
              onChange={(e) => {
                if (e.target.value) onSelectSavedLesson(e.target.value)
              }}
              className="max-w-[260px] rounded-[6px] border border-[#dedbd1] bg-[#f7f5ef] px-2.5 py-1.5 text-xs text-[#262923]"
            >
              {lessons.map((lesson) => (
                <option key={lesson.lesson_id} value={lesson.lesson_id}>
                  {lesson.subject} ({lesson.topic_count} topics)
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div>
          <label
            htmlFor="lesson-section-scope"
            className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#77786e]"
          >
            DOCUMENT SCOPE
          </label>
          <select
            id="lesson-section-scope"
            value={selectedSectionId}
            onChange={(e) => setSelectedSectionId(e.target.value)}
            disabled={generating}
            className="w-full rounded-[7px] border border-[#dedbd1] bg-[#f7f5ef] px-2.5 py-2 text-xs text-[#262923]"
          >
            <option value="">Entire document ({document.page_count} pages)</option>
            {document.sections.map((sec) => (
              <option key={sec.id} value={sec.id}>
                {sec.title} (p. {sec.page_start}–{sec.page_end})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="lesson-target-level"
            className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#77786e]"
          >
            DEPTH LEVEL
          </label>
          <select
            id="lesson-target-level"
            value={targetLevel}
            onChange={(e) =>
              setTargetLevel(e.target.value as LessonPreferences['target_level'])
            }
            disabled={generating}
            className="w-full rounded-[7px] border border-[#dedbd1] bg-[#f7f5ef] px-2.5 py-2 text-xs text-[#262923]"
          >
            <option value="auto">Auto-detect from PDF</option>
            <option value="beginner">Beginner friendly</option>
            <option value="intermediate">Intermediate</option>
            <option value="advanced">Advanced / rigorous</option>
          </select>
        </div>

        <div>
          <label
            htmlFor="lesson-pacing"
            className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#77786e]"
          >
            PACING
          </label>
          <select
            id="lesson-pacing"
            value={pacing}
            onChange={(e) => setPacing(e.target.value as LessonPreferences['pacing'])}
            disabled={generating}
            className="w-full rounded-[7px] border border-[#dedbd1] bg-[#f7f5ef] px-2.5 py-2 text-xs text-[#262923]"
          >
            <option value="concise">Concise overview</option>
            <option value="balanced">Balanced study path</option>
            <option value="deep_dive">Deep dive</option>
          </select>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div>
          <label
            htmlFor="lesson-learning-goal"
            className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#77786e]"
          >
            LEARNING GOAL (OPTIONAL)
          </label>
          <input
            id="lesson-learning-goal"
            type="text"
            value={learningGoal}
            onChange={(e) => setLearningGoal(e.target.value)}
            disabled={generating}
            placeholder="e.g., Master eigenvalues and intuition for exam prep"
            className="w-full rounded-[7px] border border-[#dedbd1] bg-[#f7f5ef] px-3 py-2 text-xs text-[#262923] placeholder:text-[#99978d] focus:border-[#a45d40] focus:outline-none"
          />
        </div>
        <div>
          <label
            htmlFor="lesson-focus-notes"
            className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#77786e]"
          >
            FOCUS PREFERENCES (OPTIONAL)
          </label>
          <input
            id="lesson-focus-notes"
            type="text"
            value={focusNotes}
            onChange={(e) => setFocusNotes(e.target.value)}
            disabled={generating}
            placeholder="e.g., Emphasize worked examples and visual derivations"
            className="w-full rounded-[7px] border border-[#dedbd1] bg-[#f7f5ef] px-3 py-2 text-xs text-[#262923] placeholder:text-[#99978d] focus:border-[#a45d40] focus:outline-none"
          />
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={!canGenerate}
          onClick={() => void submit(false)}
          className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-[7px] bg-[#303c32] px-5 py-2.5 text-[13px] font-medium text-[#fffdf6] transition-colors hover:bg-[#242e26] disabled:cursor-not-allowed disabled:opacity-45"
        >
          {generating ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Analyzing PDF & generating learning path…</span>
            </>
          ) : hasPartialProgress ? (
            <>
              <PlayCircle className="h-4 w-4" />
              <span>Resume Learning Path</span>
            </>
          ) : (
            <>
              <Sparkles className="h-4 w-4" />
              <span>Generate Learning Path</span>
            </>
          )}
        </button>

        {(activeLessonId || hasPartialProgress) && (
          <button
            type="button"
            disabled={!canGenerate}
            onClick={() => void submit(true)}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-[7px] border border-[#d6d0c2] bg-[#f7f5ef] px-3.5 py-2.5 text-xs font-medium text-[#3b3e36] hover:bg-[#ede9dd] disabled:cursor-not-allowed disabled:opacity-45"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>{hasPartialProgress ? 'Start over fresh' : 'Regenerate fresh'}</span>
          </button>
        )}
      </div>

      {!document.has_selectable_text && (
        <p className="mt-3 mb-0 text-xs text-[#80532f]">
          Cannot generate a learning path because this PDF has no selectable text (scanned/image-only).
        </p>
      )}

      {generating && (
        <div
          role="status"
          className="mt-3 rounded-[8px] border border-[#e3dccb] bg-[#f7f3e8] px-3.5 py-3 text-xs text-[#4f493b]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <strong className="font-medium text-[#2f2b22]">
              {generationStatus?.message ||
                'Building bounded source context and starting Stage 1 outline analysis…'}
            </strong>
            {generationStatus && generationStatus.total_topics > 0 && (
              <span className="rounded bg-[#eae2ce] px-2 py-0.5 font-mono text-[10px] text-[#5e5138]">
                {generationStatus.completed_topics} of {generationStatus.total_topics} topics saved
              </span>
            )}
          </div>
          {generationStatus?.active_model && (
            <p className="mt-1 mb-0 font-mono text-[10px] text-[#756b56]">
              Active model: {generationStatus.active_model}
              {generationStatus.resumed_from_partial ? ' · Resumed from SQLite checkpoint' : ''}
            </p>
          )}
        </div>
      )}

      {hasPartialProgress && generationStatus && (
        <div className="mt-3 rounded-[8px] border border-[#e2cfa9] bg-[#faf2e1] px-3.5 py-2.5 text-xs text-[#6f4c1f]">
          <strong>Partial progress saved in SQLite:</strong> {generationStatus.completed_topics} of{' '}
          {generationStatus.total_topics} topics were completed and verified. Click{' '}
          <strong>Resume Learning Path</strong> to finish the remaining topics without redoing
          earlier ones.
        </div>
      )}

      {errorInfo && (
        <div
          role="alert"
          className="mt-3 rounded-[8px] border border-[#e3c3be] bg-[#fbefed] px-3.5 py-3 text-xs leading-relaxed text-[#8f2e24]"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#9c3227]" />
            <div>
              <strong className="block font-semibold text-[#782118]">{errorInfo.title}</strong>
              <p className="mt-0.5 mb-0">{errorInfo.message}</p>
              {errorInfo.guidance && (
                <p className="mt-1 mb-0 text-[11px] text-[#6e3a33]">{errorInfo.guidance}</p>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
