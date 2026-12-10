import type { SourceReference } from './lesson'

export type TeachingCueType =
  | 'narration'
  | 'reveal_text'
  | 'highlight_equation'
  | 'show_equation'
  | 'highlight_visual'
  | 'show_visual'
  | 'focus_component'
  | 'show_annotation'
  | 'reveal_derivation_step'
  | 'checkpoint_pause'
  | 'section_transition'
  | 'summary'

export type TimelineAlignmentMethod =
  | 'provider_sentence_boundary'
  | 'provider_word_boundary'
  | 'estimated_proportional'
  | 'static_fallback'

export type TimelineConfidence = 'high' | 'moderate' | 'estimated'
export type TimelineSyncStatus = 'synced' | 'estimated' | 'missing_audio' | 'stale'
export type SyncClassroomMode = 'synchronized' | 'manual'

export type CueTargetKind =
  | 'segment'
  | 'paragraph'
  | 'key_point'
  | 'equation'
  | 'derivation_step'
  | 'worked_example_step'
  | 'visual'
  | 'visual_component'
  | 'checkpoint'
  | 'summary'

export interface CueContentReference {
  target_kind: CueTargetKind
  target_id?: string | null
  target_index?: number | null
  visual_id?: string | null
  component_ids: string[]
  annotation_text?: string | null
}

export interface TeachingCue {
  cue_id: string
  segment_id: string
  sequence_number: number
  start_ms: number
  end_ms: number
  cue_type: TeachingCueType
  content_ref: CueContentReference
  narration_text?: string | null
  source_ref?: SourceReference | null
}

export interface TeachingTimeline {
  timeline_id: string
  lecture_id: string
  segment_id: string
  audio_asset_id?: string | null
  duration_ms: number
  timeline_version: string
  synchronization_status: TimelineSyncStatus
  alignment_method: TimelineAlignmentMethod
  alignment_confidence: TimelineConfidence
  alignment_note: string
  source_signature: string
  ordered_cues: TeachingCue[]
  cached: boolean
  created_at: string
  updated_at: string
}

export interface SyncProgressState {
  lecture_id: string
  current_segment_id?: string | null
  playback_position_ms: number
  active_cue_id?: string | null
  completed_segment_ids: string[]
  sync_mode: SyncClassroomMode
  updated_at: string
}

export interface LectureTimelineBundleResponse {
  lecture_id: string
  document_id: string
  timelines: TeachingTimeline[]
  sync_progress: SyncProgressState
}
