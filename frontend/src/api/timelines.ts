import type {
  LectureTimelineBundleResponse,
  SyncClassroomMode,
  SyncProgressState,
  TeachingTimeline,
} from '../types/timeline'
import { API_BASE, parseJsonOrThrow } from './client'

export async function generateSegmentTimeline(
  lectureId: string,
  segmentId: string,
  payload: {
    voice?: string
    style?: string
    speaking_rate?: number
    force_regenerate?: boolean
  } = {},
): Promise<TeachingTimeline> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/segments/${encodeURIComponent(segmentId)}/timeline/generate`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<TeachingTimeline>(
    response,
    'Failed to generate synchronized teaching timeline.',
  )
}

export async function fetchSegmentTimeline(
  lectureId: string,
  segmentId: string,
): Promise<TeachingTimeline> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/segments/${encodeURIComponent(segmentId)}/timeline`,
  )
  return parseJsonOrThrow<TeachingTimeline>(
    response,
    'Failed to load synchronized teaching timeline.',
  )
}

export async function fetchLectureTimelineBundle(
  lectureId: string,
): Promise<LectureTimelineBundleResponse> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/timeline`,
  )
  return parseJsonOrThrow<LectureTimelineBundleResponse>(
    response,
    'Failed to load lecture synchronization timelines.',
  )
}

export async function patchSyncProgress(
  lectureId: string,
  update: {
    current_segment_id?: string | null
    playback_position_ms?: number | null
    active_cue_id?: string | null
    completed_segment_id?: string | null
    mark_segment_complete?: boolean
    sync_mode?: SyncClassroomMode
  },
): Promise<SyncProgressState> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/sync-progress`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(update),
    },
  )
  return parseJsonOrThrow<SyncProgressState>(
    response,
    'Failed to save synchronized playback progress.',
  )
}

export async function regenerateLectureTimelines(
  lectureId: string,
  payload: {
    voice?: string
    style?: string
    speaking_rate?: number
    force_regenerate?: boolean
  } = {},
): Promise<LectureTimelineBundleResponse> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/timeline/regenerate`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...payload, force_regenerate: true }),
    },
  )
  return parseJsonOrThrow<LectureTimelineBundleResponse>(
    response,
    'Failed to regenerate lecture synchronization timelines.',
  )
}
