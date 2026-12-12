import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, ArrowLeft, BookMarked, ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Layers } from 'lucide-react'
import type { ClassroomDeckDetailResponse, ClassroomDeckScenesResponse } from '../../types/classroomRun'
import type { DocumentSection } from '../../types/document'
import type { CitationInspectionTarget } from '../../types/qa'
import { ClassroomSceneRenderer } from './ClassroomSceneRenderer'

interface ClassroomDeckStageProps {
  deck: ClassroomDeckDetailResponse
  scenesPayload: ClassroomDeckScenesResponse
  sections?: DocumentSection[]
  onInspectPage?: (pageNumber: number, target?: CitationInspectionTarget) => void
  onBackToBuilder?: () => void
}

export function ClassroomDeckStage({
  deck,
  scenesPayload,
  sections = [],
  onInspectPage,
  onBackToBuilder,
}: ClassroomDeckStageProps) {
  const [activeIdx, setActiveIdx] = useState(0)
  const [showTeacherPlan, setShowTeacherPlan] = useState(false)
  const scenes = scenesPayload.scenes

  const incompleteRecords = useMemo(
    () =>
      (scenesPayload.scene_records ?? []).filter(
        (rec) => rec.generation_status !== 'completed',
      ),
    [scenesPayload.scene_records],
  )

  useEffect(() => {
    setActiveIdx(0)
    setShowTeacherPlan(false)
  }, [deck.id])

  const safeIdx = Math.max(0, Math.min(activeIdx, Math.max(0, scenes.length - 1)))
  const currentScene = scenes[safeIdx] ?? null

  if (!currentScene) {
    return (
      <div className="rounded-2xl border border-dashed border-[#d6cfc0] bg-[#fcfbf8] p-8 text-center text-sm text-[#5c6155]">
        No validated classroom scenes are available for this deck yet.
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] px-4 py-3">
        <div className="min-w-0 space-y-0.5">
          <div className="flex flex-wrap items-center gap-2">
            {onBackToBuilder && (
              <button
                type="button"
                onClick={onBackToBuilder}
                className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#d6cfc0] bg-white px-2.5 py-0.5 text-xs text-[#2d3b31] hover:border-[#2d3b31]"
              >
                <ArrowLeft className="h-3 w-3" />
                <span>Runs & Outline</span>
              </button>
            )}
            <span className="inline-flex items-center gap-1 rounded-full border border-[#d6cfc0] bg-[#f4efe4] px-2.5 py-0.5 font-mono text-[10px] text-[#5c5345]">
              <Layers className="h-3 w-3" />
              <span>
                {deck.status === 'partial' ? 'Partial Classroom' : 'Ready Classroom'} · {scenes.length}/{scenesPayload.total_scenes} scenes
              </span>
            </span>
            {deck.teacher_plan && (
              <button
                type="button"
                onClick={() => setShowTeacherPlan((v) => !v)}
                className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#d6cfc0] bg-white px-2.5 py-0.5 font-mono text-[10px] text-[#2d3b31] hover:border-[#2d3b31]"
              >
                <BookMarked className="h-3 w-3" />
                <span>Teacher Plan</span>
                {showTeacherPlan ? (
                  <ChevronUp className="h-3 w-3" />
                ) : (
                  <ChevronDown className="h-3 w-3" />
                )}
              </button>
            )}
          </div>
          <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">{deck.title}</h3>
          {deck.subject && (
            <p className="m-0 font-mono text-[11px] text-[#6d7064]">{deck.subject}</p>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={safeIdx <= 0}
            onClick={() => setActiveIdx((i) => Math.max(0, i - 1))}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#d6cfc0] bg-white px-2.5 py-1.5 text-xs text-[#2d3b31] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            <span>Previous Scene</span>
          </button>
          <span className="px-2 font-mono text-xs text-[#4f5449]">
            {safeIdx + 1} / {scenes.length}
          </span>
          <button
            type="button"
            disabled={safeIdx >= scenes.length - 1}
            onClick={() => setActiveIdx((i) => Math.min(scenes.length - 1, i + 1))}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#2d3b31] bg-[#2d3b31] px-2.5 py-1.5 text-xs text-[#fcfbf7] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <span>Next Scene</span>
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {showTeacherPlan && deck.teacher_plan && (
        <section
          data-testid="deck-teacher-plan"
          className="space-y-2.5 rounded-2xl border border-[#ded8ca] bg-[#fbf8f2] p-4 text-xs text-[#3f443c]"
        >
          <div className="font-mono text-[10px] font-semibold uppercase tracking-wide text-[#6b6557]">
            Pedagogical Preparation Plan · {deck.teacher_plan.subject}
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {deck.teacher_plan.learning_objectives.length > 0 && (
              <div>
                <div className="font-semibold text-[#2d3b31]">Learning Objectives</div>
                <ul className="m-0 mt-1 space-y-0.5 pl-4">
                  {deck.teacher_plan.learning_objectives.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
            {deck.teacher_plan.likely_misconceptions.length > 0 && (
              <div>
                <div className="font-semibold text-[#7a351c]">Target Misconceptions</div>
                <ul className="m-0 mt-1 space-y-0.5 pl-4">
                  {deck.teacher_plan.likely_misconceptions.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          {deck.teacher_plan.source_limitations.length > 0 && (
            <div className="border-t border-[#e5dfd2] pt-2 text-[11px] text-[#5d5a50]">
              <strong>Source Notes:</strong> {deck.teacher_plan.source_limitations.join(' ')}
            </div>
          )}
        </section>
      )}

      {(deck.status === 'partial' || incompleteRecords.length > 0) && (
        <div
          data-testid="partial-deck-banner"
          className="rounded-xl border border-[#e3d2b6] bg-[#faf3e6] px-3.5 py-2.5 text-xs text-[#6b4415]"
        >
          <div className="flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="h-3.5 w-3.5" />
            <span>
              Partial Classroom: {scenes.length} of {scenesPayload.total_scenes} scenes ready
              {scenesPayload.failed_scenes > 0 ? ` (${scenesPayload.failed_scenes} failed)` : ''}
            </span>
          </div>
          {incompleteRecords.length > 0 && (
            <ul className="m-0 mt-1 space-y-0.5 pl-5 text-[11px]">
              {incompleteRecords.map((rec) => (
                <li key={rec.id}>
                  Scene {rec.position + 1} ({rec.scene_type.replace('_', ' ')}):{' '}
                  {rec.generation_status}
                  {rec.error_message ? ` — ${rec.error_message}` : ''}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Classroom scenes">
        {scenes.map((scene, idx) => {
          const active = idx === safeIdx
          return (
            <button
              key={scene.scene_id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setActiveIdx(idx)}
              className={`cursor-pointer rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                active
                  ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                  : 'border-[#ded8ca] bg-[#fcfbf8] text-[#454a40] hover:border-[#2d3b31]'
              }`}
            >
              {idx + 1}. {scene.title}
            </button>
          )
        })}
      </div>

      <ClassroomSceneRenderer
        scene={currentScene}
        sections={sections}
        onInspectPage={onInspectPage}
      />
    </div>
  )
}
