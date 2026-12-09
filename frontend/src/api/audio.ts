import type {
  AudioCapabilitiesResponse,
  AudioGenerationJobStatus,
  AudioSegmentPart,
  LectureAudioDeleteResponse,
  LectureAudioManifestResponse,
  NarrationStyle,
  SegmentAudioMetadata,
} from '../types/audio'
import { API_BASE, parseJsonOrThrow } from './client'

export function resolveAudioStreamUrl(audioUrl: string): string {
  if (!audioUrl) return ''
  if (/^https?:\/\//i.test(audioUrl)) return audioUrl
  return `${API_BASE}${audioUrl.startsWith('/') ? audioUrl : `/${audioUrl}`}`
}

export async function fetchAudioCapabilities(): Promise<AudioCapabilitiesResponse> {
  const response = await fetch(`${API_BASE}/api/audio/capabilities`)
  return parseJsonOrThrow<AudioCapabilitiesResponse>(
    response,
    'Unable to query voice synthesis capabilities.',
  )
}

export async function generateSegmentAudio(
  lectureId: string,
  segmentId: string,
  payload: {
    part?: AudioSegmentPart
    voice?: string
    style?: NarrationStyle
    speaking_rate?: number
    force_regenerate?: boolean
  } = {},
): Promise<SegmentAudioMetadata> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/segments/${encodeURIComponent(segmentId)}/audio/generate`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<SegmentAudioMetadata>(
    response,
    'Failed to synthesize voice narration for this lecture step.',
  )
}

export async function startLectureAudioGeneration(
  lectureId: string,
  payload: {
    voice?: string
    style?: NarrationStyle
    speaking_rate?: number
    force_regenerate?: boolean
    include_checkpoint_explanations?: boolean
  } = {},
): Promise<AudioGenerationJobStatus> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/audio/generate`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<AudioGenerationJobStatus>(
    response,
    'Failed to start whole-lecture audio generation.',
  )
}

export async function fetchAudioJobStatus(jobId: string): Promise<AudioGenerationJobStatus> {
  const response = await fetch(
    `${API_BASE}/api/audio/jobs/${encodeURIComponent(jobId)}`,
  )
  return parseJsonOrThrow<AudioGenerationJobStatus>(
    response,
    'Failed to load audio generation progress.',
  )
}

export async function fetchLectureAudioManifest(
  lectureId: string,
  params: {
    voice?: string
    style?: NarrationStyle
    speaking_rate?: number
  } = {},
): Promise<LectureAudioManifestResponse> {
  const query = new URLSearchParams()
  if (params.voice) query.set('voice', params.voice)
  if (params.style) query.set('style', params.style)
  if (params.speaking_rate != null) query.set('speaking_rate', String(params.speaking_rate))
  const suffix = query.toString() ? `?${query.toString()}` : ''
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/audio${suffix}`,
  )
  return parseJsonOrThrow<LectureAudioManifestResponse>(
    response,
    'Failed to load lecture audio manifest.',
  )
}

export async function deleteLectureAudio(
  lectureId: string,
): Promise<LectureAudioDeleteResponse> {
  const response = await fetch(
    `${API_BASE}/api/lectures/${encodeURIComponent(lectureId)}/audio`,
    { method: 'DELETE' },
  )
  return parseJsonOrThrow<LectureAudioDeleteResponse>(
    response,
    'Failed to clear cached audio for this lecture.',
  )
}
