export type NarrationStyle = 'calm_teacher' | 'clear_slow' | 'focused_review'
export type AudioSegmentPart = 'main' | 'explanation'

export interface TTSVoiceInfo {
  voice_id: string
  label: string
  language: string
  gender: string
  provider: string
  description: string
  style_support: NarrationStyle[]
}

export interface AudioCapabilitiesResponse {
  provider: string
  fallback_provider?: string | null
  available: boolean
  supports_styles: boolean
  supports_speed: boolean
  supported_formats: string[]
  default_voice: string
  default_style: NarrationStyle
  default_rate: number
  max_text_chars: number
  voices: TTSVoiceInfo[]
  status_message: string
}

export interface SegmentAudioMetadata {
  audio_id: string
  document_id: string
  lecture_id: string
  section_id: string
  segment_id: string
  part: AudioSegmentPart
  provider: string
  voice: string
  style: NarrationStyle
  speaking_rate: number
  audio_format: string
  mime_type: string
  byte_size: number
  duration_seconds: number
  narration_text: string
  narration_hash: string
  voice_config_hash: string
  status: 'completed' | 'failed'
  error_message?: string | null
  audio_url: string
  cached: boolean
  created_at: string
  updated_at: string
}

export interface AudioJobItemResult {
  segment_id: string
  part: AudioSegmentPart
  status: 'completed' | 'cached' | 'failed'
  audio_id?: string | null
  error_message?: string | null
}

export interface AudioGenerationJobStatus {
  job_id: string
  lecture_id: string
  document_id: string
  status: 'pending' | 'running' | 'completed' | 'partially_completed' | 'failed'
  voice: string
  style: NarrationStyle
  speaking_rate: number
  total_segments: number
  completed_segments: number
  failed_segments: number
  current_segment_id?: string | null
  error_message?: string | null
  results: AudioJobItemResult[]
  created_at: string
  updated_at: string
}

export interface LectureAudioManifestResponse {
  lecture_id: string
  document_id: string
  total_segments: number
  ready_main_segments: number
  total_duration_seconds: number
  provider_available: boolean
  assets: SegmentAudioMetadata[]
  latest_job?: AudioGenerationJobStatus | null
}

export interface LectureAudioDeleteResponse {
  lecture_id: string
  deleted_records: number
  deleted_files: number
  status: 'deleted'
}

export interface AudioVoicePreferences {
  voice: string
  style: NarrationStyle
  playbackRate: number
  autoAdvanceOnAudioEnd: boolean
}
