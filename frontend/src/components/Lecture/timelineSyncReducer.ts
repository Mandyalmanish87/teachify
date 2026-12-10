import type { LectureSegment } from '../../types/lecture'
import type { SyncClassroomMode, TeachingCue, TeachingTimeline } from '../../types/timeline'

export interface SyncBoardProjection {
  isSynchronized: boolean
  activePrimaryCue: TeachingCue | null
  activeOverlayCues: TeachingCue[]
  revealedParagraphIndices: Set<number>
  revealedEquationIndices: Set<number>
  highlightedEquationIndices: Set<number>
  revealedDerivationIndices: Set<number>
  revealedExampleStepIndices: Set<number>
  revealedKeyPointIndices: Set<number>
  visualRevealed: boolean
  highlightedComponentIds: string[]
  boardAnnotations: string[]
  checkpointPauseCue: TeachingCue | null
  activePhraseText: string | null
}

/**
 * Deterministically reconstruct visible lecture elements, highlights, and checkpoint
 * pause markers from actual audio playback position `positionMs` (ms).
 */
export function projectTimelineState(
  timeline: TeachingTimeline | null,
  segment: LectureSegment | null,
  positionMs: number,
  mode: SyncClassroomMode,
  acknowledgedCheckpointIds?: Set<string>,
): SyncBoardProjection {
  const emptyAllVisible: SyncBoardProjection = {
    isSynchronized: false,
    activePrimaryCue: null,
    activeOverlayCues: [],
    revealedParagraphIndices: new Set(
      segment ? segment.body.split(/\n{2,}/).map((_, idx) => idx) : [],
    ),
    revealedEquationIndices: new Set(segment ? segment.equations.map((_, idx) => idx) : []),
    highlightedEquationIndices: new Set(),
    revealedDerivationIndices: new Set(
      segment ? segment.derivation_steps.map((_, idx) => idx) : [],
    ),
    revealedExampleStepIndices: new Set(
      segment?.worked_example ? segment.worked_example.solution_steps.map((_, idx) => idx) : [],
    ),
    revealedKeyPointIndices: new Set(segment ? segment.key_points.map((_, idx) => idx) : []),
    visualRevealed: true,
    highlightedComponentIds: [],
    boardAnnotations: [],
    checkpointPauseCue: null,
    activePhraseText: null,
  }

  if (mode === 'manual' || !timeline || !segment || timeline.ordered_cues.length === 0) {
    return emptyAllVisible
  }

  const clampedMs = Math.max(0, Math.min(timeline.duration_ms, Math.round(positionMs)))
  const revealedParagraphIndices = new Set<number>([0])
  const revealedEquationIndices = new Set<number>()
  const highlightedEquationIndices = new Set<number>()
  const revealedDerivationIndices = new Set<number>()
  const revealedExampleStepIndices = new Set<number>()
  const revealedKeyPointIndices = new Set<number>()
  const highlightedComponentIds: string[] = []
  const boardAnnotations: string[] = []

  let visualRevealed = false
  let activePrimaryCue: TeachingCue | null = null
  const activeOverlayCues: TeachingCue[] = []
  let checkpointPauseCue: TeachingCue | null = null
  let activePhraseText: string | null = null

  for (const cue of timeline.ordered_cues) {
    const started = clampedMs >= cue.start_ms
    const activeNow = clampedMs >= cue.start_ms && clampedMs <= cue.end_ms
    const ref = cue.content_ref

    if (started) {
      if (ref.target_kind === 'paragraph' && ref.target_index != null) {
        revealedParagraphIndices.add(ref.target_index)
      } else if (
        cue.cue_type === 'show_equation' &&
        ref.target_kind === 'equation' &&
        ref.target_index != null
      ) {
        revealedEquationIndices.add(ref.target_index)
      } else if (ref.target_kind === 'derivation_step' && ref.target_index != null) {
        revealedDerivationIndices.add(ref.target_index)
      } else if (ref.target_kind === 'worked_example_step' && ref.target_index != null) {
        revealedExampleStepIndices.add(ref.target_index)
      } else if (ref.target_kind === 'key_point' && ref.target_index != null) {
        revealedKeyPointIndices.add(ref.target_index)
      } else if (cue.cue_type === 'show_visual' || ref.target_kind === 'visual') {
        visualRevealed = true
      }

      if (cue.cue_type === 'checkpoint_pause') {
        const ackKey = ref.target_id || segment.id
        if (!acknowledgedCheckpointIds?.has(ackKey)) {
          checkpointPauseCue = cue
        }
      }
    }

    if (activeNow) {
      const isOverlay =
        cue.cue_type === 'highlight_equation' ||
        cue.cue_type === 'highlight_visual' ||
        cue.cue_type === 'focus_component' ||
        cue.cue_type === 'show_annotation'

      if (isOverlay) {
        activeOverlayCues.push(cue)
        if (cue.cue_type === 'highlight_equation' && ref.target_index != null) {
          revealedEquationIndices.add(ref.target_index)
          highlightedEquationIndices.add(ref.target_index)
        }
        if (cue.cue_type === 'focus_component') {
          visualRevealed = true
          for (const cid of ref.component_ids) {
            if (!highlightedComponentIds.includes(cid)) {
              highlightedComponentIds.push(cid)
            }
          }
        }
        if (cue.cue_type === 'show_annotation' && ref.annotation_text) {
          if (!boardAnnotations.includes(ref.annotation_text)) {
            boardAnnotations.push(ref.annotation_text)
          }
        }
      } else {
        activePrimaryCue = cue
        if (cue.narration_text) {
          activePhraseText = cue.narration_text
        }
      }
    }
  }

  return {
    isSynchronized: true,
    activePrimaryCue,
    activeOverlayCues,
    revealedParagraphIndices,
    revealedEquationIndices,
    highlightedEquationIndices,
    revealedDerivationIndices,
    revealedExampleStepIndices,
    revealedKeyPointIndices,
    visualRevealed,
    highlightedComponentIds,
    boardAnnotations,
    checkpointPauseCue,
    activePhraseText,
  }
}
