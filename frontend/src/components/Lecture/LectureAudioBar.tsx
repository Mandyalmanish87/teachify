import { useState } from 'react'
import {
  AlertCircle,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  RotateCw,
  SlidersHorizontal,
  Sparkles,
  Square,
  Trash2,
  Volume2,
  VolumeX,
} from 'lucide-react'
import type {
  AudioCapabilitiesResponse,
  AudioGenerationJobStatus,
  AudioVoicePreferences,
  NarrationStyle,
  SegmentAudioMetadata,
} from '../../types/audio'
import type { SyncClassroomMode, TeachingTimeline } from '../../types/timeline'
import { RichMathText } from '../Math/RichMathText'

interface LectureAudioBarProps {
  capabilities: AudioCapabilitiesResponse | null
  loadingCapabilities: boolean
  activeSegmentHeading: string
  activeSegmentIsCheckpoint: boolean
  activeAudio: SegmentAudioMetadata | null
  activePartLabel: string | null
  activeTimeline?: TeachingTimeline | null
  syncMode: SyncClassroomMode
  activeCuePhrase?: string | null
  isPlaying: boolean
  isMuted: boolean
  generatingSegmentAudio: boolean
  batchJob: AudioGenerationJobStatus | null
  totalSegments: number
  readyMainCount: number
  currentTimeSeconds: number
  durationSeconds: number
  audioError: string
  voicePrefs: AudioVoicePreferences
  onChangeSyncMode: (mode: SyncClassroomMode) => void
  onPlayOrPauseSegment: () => void
  onStopAudio: () => void
  onToggleMute: () => void
  onSeek: (nextSeconds: number) => void
  onSeekDelta: (deltaSeconds: number) => void
  onChangePlaybackRate: (nextRate: number) => void
  onUpdateVoicePrefs: (patch: Partial<AudioVoicePreferences>) => void
  onGenerateFullLectureAudio: () => void
  onClearLectureAudio: () => void
  onDismissError: () => void
}

const SPEED_OPTIONS = [0.75, 1.0, 1.25, 1.5]
const STYLE_OPTIONS: { value: NarrationStyle; label: string }[] = [
  { value: 'calm_teacher', label: 'Calm Teacher' },
  { value: 'clear_slow', label: 'Clear & Slow' },
  { value: 'focused_review', label: 'Focused Review' },
]

function formatClock(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return '0:00'
  const total = Math.floor(seconds)
  const mins = Math.floor(total / 60)
  const secs = total % 60
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

export function LectureAudioBar({
  capabilities,
  loadingCapabilities,
  activeSegmentHeading,
  activeSegmentIsCheckpoint,
  activeAudio,
  activePartLabel,
  activeTimeline = null,
  syncMode,
  activeCuePhrase = null,
  isPlaying,
  isMuted,
  generatingSegmentAudio,
  batchJob,
  totalSegments,
  readyMainCount,
  currentTimeSeconds,
  durationSeconds,
  audioError,
  voicePrefs,
  onChangeSyncMode,
  onPlayOrPauseSegment,
  onStopAudio,
  onToggleMute,
  onSeek,
  onSeekDelta,
  onChangePlaybackRate,
  onUpdateVoicePrefs,
  onGenerateFullLectureAudio,
  onClearLectureAudio,
  onDismissError,
}: LectureAudioBarProps) {
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [showTranscript, setShowTranscript] = useState(false)

  const batchRunning = batchJob?.status === 'running' || batchJob?.status === 'pending'
  const effectiveDuration = durationSeconds > 0 ? durationSeconds : activeAudio?.duration_seconds ?? 0
  const providerAvailable = capabilities ? capabilities.available : true

  if (!loadingCapabilities && capabilities && !capabilities.available) {
    return (
      <div
        role="status"
        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e7d8c2] bg-[#faf3e6] px-3.5 py-2.5 text-xs text-[#6d4f2a]"
      >
        <div className="flex items-center gap-2">
          <VolumeX className="h-4 w-4 shrink-0 text-[#b85d38]" />
          <span>
            Voice narration is unavailable on this server right now ({capabilities.status_message}). Reading mode and equations remain fully interactive.
          </span>
        </div>
      </div>
    )
  }

  return (
    <section
      aria-label="Teacher audio narration controls"
      className="space-y-3 rounded-xl border border-[#ded8ca] bg-[#f8f6f0] p-3.5 sm:p-4"
    >
      {/* Classroom Synchronization Mode Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e7e2d5] pb-2.5">
        <div
          role="group"
          aria-label="Classroom playback mode"
          className="inline-flex flex-wrap items-center rounded-xl border border-[#ded8ca] bg-white p-0.5"
        >
          <button
            type="button"
            aria-pressed={syncMode === 'synchronized'}
            onClick={() => onChangeSyncMode('synchronized')}
            className={`cursor-pointer rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
              syncMode === 'synchronized'
                ? 'bg-[#2d3b31] text-[#fcfbf7]'
                : 'text-[#4d5247] hover:text-[#1f241d]'
            }`}
          >
            Synchronized Classroom
          </button>
          <button
            type="button"
            aria-pressed={syncMode === 'manual'}
            onClick={() => onChangeSyncMode('manual')}
            className={`cursor-pointer rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
              syncMode === 'manual'
                ? 'bg-[#2d3b31] text-[#fcfbf7]'
                : 'text-[#4d5247] hover:text-[#1f241d]'
            }`}
          >
            Manual Classroom
          </button>
        </div>

        {activeTimeline && (
          <span
            title={activeTimeline.alignment_note}
            className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] ${
              activeTimeline.synchronization_status === 'synced'
                ? 'border-[#cedcc9] bg-[#eef5ed] text-[#2e5231]'
                : 'border-[#e7d6be] bg-[#faf3e6] text-[#84531d]'
            }`}
          >
            {activeTimeline.alignment_method === 'provider_sentence_boundary' ||
            activeTimeline.alignment_method === 'provider_word_boundary'
              ? 'Provider Boundary Sync'
              : activeTimeline.synchronization_status === 'missing_audio'
                ? 'Fallback Pacing (No Audio)'
                : 'Estimated Duration Sync'}
          </span>
        )}
      </div>

      {/* Top Row: Play/Pause, Stop, Seek Back/Fwd, Speed, Voice Settings, Generate Lecture Audio */}
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={generatingSegmentAudio || !providerAvailable}
            onClick={onPlayOrPauseSegment}
            className="inline-flex min-h-[36px] cursor-pointer items-center gap-1.5 rounded-xl bg-[#b85d38] px-3.5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[#9c4c2b] disabled:cursor-not-allowed disabled:opacity-55"
          >
            {generatingSegmentAudio ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>Generating Voice…</span>
              </>
            ) : isPlaying ? (
              <>
                <Pause className="h-3.5 w-3.5" />
                <span>Pause Voice</span>
              </>
            ) : activeAudio ? (
              <>
                <Play className="h-3.5 w-3.5" />
                <span>
                  {currentTimeSeconds > 0.4 ? 'Resume Voice' : 'Play Narration'}
                </span>
              </>
            ) : (
              <>
                <Volume2 className="h-3.5 w-3.5" />
                <span>
                  {activeSegmentIsCheckpoint ? 'Narrate Question' : 'Narrate Step'}
                </span>
              </>
            )}
          </button>

          {(isPlaying || currentTimeSeconds > 0 || activeAudio) && (
            <>
              <button
                type="button"
                onClick={() => onSeekDelta(-10)}
                aria-label="Seek backward 10 seconds"
                className="inline-flex cursor-pointer items-center gap-0.5 rounded-xl border border-[#d6cfc0] bg-white px-2 py-1.5 font-mono text-[11px] font-medium text-[#3c4036] hover:border-[#2d3b31]"
                title="Rewind 10s"
              >
                <RotateCcw className="h-3 w-3" />
                <span>-10s</span>
              </button>

              <button
                type="button"
                onClick={() => onSeekDelta(10)}
                aria-label="Seek forward 10 seconds"
                className="inline-flex cursor-pointer items-center gap-0.5 rounded-xl border border-[#d6cfc0] bg-white px-2 py-1.5 font-mono text-[11px] font-medium text-[#3c4036] hover:border-[#2d3b31]"
                title="Forward 10s"
              >
                <span>+10s</span>
                <RotateCw className="h-3 w-3" />
              </button>

              <button
                type="button"
                onClick={onStopAudio}
                disabled={!isPlaying && currentTimeSeconds <= 0}
                aria-label="Stop narration playback"
                className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-[#d6cfc0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3c4036] hover:border-[#2d3b31] disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Square className="h-3 w-3" />
                <span>Stop</span>
              </button>
            </>
          )}

          <button
            type="button"
            onClick={onToggleMute}
            aria-label={isMuted ? 'Unmute teacher audio' : 'Mute teacher audio'}
            aria-pressed={isMuted}
            className="inline-flex cursor-pointer items-center justify-center rounded-xl border border-[#d6cfc0] bg-white p-1.5 text-[#3c4036] hover:border-[#2d3b31]"
            title={isMuted ? 'Unmute audio' : 'Mute audio'}
          >
            {isMuted ? (
              <VolumeX className="h-3.5 w-3.5 text-[#b85d38]" />
            ) : (
              <Volume2 className="h-3.5 w-3.5 text-[#2d3b31]" />
            )}
          </button>

          {/* Compact Speed Pills */}
          <div
            role="group"
            aria-label="Playback speed"
            className="inline-flex items-center rounded-xl border border-[#ded8ca] bg-white p-0.5"
          >
            {SPEED_OPTIONS.map((rate) => {
              const selected = Math.abs(voicePrefs.playbackRate - rate) < 0.01
              return (
                <button
                  key={rate}
                  type="button"
                  onClick={() => onChangePlaybackRate(rate)}
                  aria-pressed={selected}
                  className={`cursor-pointer rounded-lg px-2 py-1 font-mono text-[10px] transition-colors ${
                    selected
                      ? 'bg-[#2d3b31] font-semibold text-[#fcfbf7]'
                      : 'text-[#5c6155] hover:text-[#1f241d]'
                  }`}
                >
                  {rate === 1 ? '1×' : `${rate}×`}
                </button>
              )
            })}
          </div>
        </div>

        {/* Right Controls: Batch Progress + Voice Settings */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full border border-[#ded8ca] bg-white px-2.5 py-0.5 font-mono text-[10px] text-[#5c6155]">
            {readyMainCount}/{totalSegments} narrated
          </span>

          <button
            type="button"
            disabled={batchRunning || !providerAvailable || totalSegments === 0}
            onClick={onGenerateFullLectureAudio}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#cfd9cf] bg-[#eef5ed] px-3 py-1.5 text-xs font-medium text-[#2d3b31] hover:border-[#2d3b31] disabled:cursor-not-allowed disabled:opacity-55"
          >
            {batchRunning ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin text-[#355c37]" />
                <span>
                  Narrating {batchJob?.completed_segments ?? 0}/{batchJob?.total_segments ?? totalSegments}…
                </span>
              </>
            ) : (
              <>
                <Sparkles className="h-3.5 w-3.5 text-[#355c37]" />
                <span>
                  {readyMainCount >= totalSegments && totalSegments > 0
                    ? 'Audio Ready'
                    : 'Generate Lecture Audio'}
                </span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={() => setSettingsOpen((prev) => !prev)}
            aria-expanded={settingsOpen}
            className={`inline-flex cursor-pointer items-center gap-1 rounded-xl border px-2.5 py-1.5 text-xs font-medium transition-colors ${
              settingsOpen
                ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                : 'border-[#ded8ca] bg-white text-[#4d5247] hover:border-[#2d3b31]'
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            <span>Voice</span>
          </button>
        </div>
      </div>

      {/* Seek Timeline & Active Asset Details */}
      {activeAudio && (
        <div className="space-y-1.5 border-t border-[#e7e2d5] pt-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5c6155]">
            <div className="flex min-w-0 flex-wrap items-center gap-1.5">
              <span className="truncate font-medium text-[#1f241d]">
                {activePartLabel ?? activeSegmentHeading}
              </span>
              <span className="rounded-full bg-white px-2 py-0.5 font-mono text-[9.5px] text-[#6d7064]">
                {activeAudio.voice} · {activeAudio.provider}
                {activeAudio.cached ? ' · cached' : ''}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setShowTranscript((prev) => !prev)}
              className="cursor-pointer font-mono text-[10px] text-[#b85d38] underline"
            >
              {showTranscript ? 'Hide Spoken Script' : 'Spoken Script'}
            </button>
          </div>

          <div className="flex items-center gap-2.5">
            <span className="w-9 shrink-0 font-mono text-[10px] text-[#5c6155]">
              {formatClock(currentTimeSeconds)}
            </span>
            <input
              type="range"
              aria-label="Seek lecture audio"
              min={0}
              max={Math.max(1, Math.round(effectiveDuration * 10) / 10)}
              step={0.1}
              value={Math.min(currentTimeSeconds, Math.max(1, effectiveDuration))}
              onChange={(e) => onSeek(Number(e.target.value))}
              className="h-1.5 w-full cursor-pointer accent-[#b85d38]"
            />
            <span className="w-9 shrink-0 text-right font-mono text-[10px] text-[#5c6155]">
              {formatClock(effectiveDuration)}
            </span>
          </div>

          {showTranscript && (
            <div className="rounded-lg border border-[#e3ddd0] bg-white p-2.5 text-xs leading-relaxed text-[#3c4036]">
              <span className="mb-1 block font-mono text-[9.5px] text-[#787c70] uppercase">
                Normalized Spoken Narration Text
              </span>
              {activeAudio.narration_text}
            </div>
          )}

          {syncMode === 'synchronized' && activeCuePhrase && (
            <div
              aria-live="polite"
              className="rounded-lg border border-[#dce4dc] bg-[#f1f6f1] px-3 py-1.5 text-xs text-[#263827]"
            >
              <span className="font-mono text-[9.5px] font-semibold tracking-[0.06em] text-[#355c37] uppercase">
                Active Teaching Step:{' '}
              </span>
              <RichMathText text={activeCuePhrase} inlineOnly />
            </div>
          )}
        </div>
      )}

      {/* Voice Settings Drawer */}
      {settingsOpen && (
        <div className="grid grid-cols-1 gap-3 border-t border-[#e7e2d5] pt-3 sm:grid-cols-3">
          <label className="block text-xs">
            <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
              Teacher Voice
            </span>
            <select
              aria-label="Teacher voice"
              value={voicePrefs.voice}
              onChange={(e) => onUpdateVoicePrefs({ voice: e.target.value })}
              className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
            >
              {(capabilities?.voices ?? []).map((v) => (
                <option key={v.voice_id} value={v.voice_id}>
                  {v.label} ({v.language})
                </option>
              ))}
            </select>
          </label>

          <label className="block text-xs">
            <span className="mb-1 block font-mono text-[10px] font-semibold text-[#6d7064] uppercase">
              Speaking Style
            </span>
            <select
              aria-label="Speaking style"
              value={voicePrefs.style}
              onChange={(e) =>
                onUpdateVoicePrefs({ style: e.target.value as NarrationStyle })
              }
              className="w-full rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
            >
              {STYLE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <div className="flex flex-col justify-between gap-2 text-xs">
            <label className="inline-flex cursor-pointer items-center gap-2 text-[#2d3129]">
              <input
                type="checkbox"
                checked={voicePrefs.autoAdvanceOnAudioEnd}
                onChange={(e) =>
                  onUpdateVoicePrefs({ autoAdvanceOnAudioEnd: e.target.checked })
                }
                className="accent-[#2d3b31]"
              />
              <span>Continue to next step when audio ends</span>
            </label>

            {readyMainCount > 0 && (
              <button
                type="button"
                onClick={onClearLectureAudio}
                className="inline-flex w-fit cursor-pointer items-center gap-1 font-mono text-[10px] text-[#8f2e24] hover:underline"
              >
                <Trash2 className="h-3 w-3" />
                <span>Clear cached lecture audio</span>
              </button>
            )}
          </div>
        </div>
      )}

      {/* Batch Job Partial/Failure Feedback or Segment Audio Error */}
      {(audioError || batchJob?.status === 'partially_completed' || batchJob?.status === 'failed') && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#e6c4be] bg-[#fbefed] px-3 py-2 text-xs text-[#8f2e24]"
        >
          <div className="flex items-center gap-1.5">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>
              {audioError ||
                (batchJob?.status === 'partially_completed'
                  ? `Generated audio for ${batchJob.completed_segments} of ${batchJob.total_segments} segments (${batchJob.failed_segments} failed). You can still listen to completed steps.`
                  : batchJob?.error_message || 'Audio synthesis failed.')}
            </span>
          </div>
          {audioError && (
            <button
              type="button"
              onClick={onDismissError}
              className="cursor-pointer font-mono text-[10px] underline"
            >
              Dismiss
            </button>
          )}
        </div>
      )}
    </section>
  )
}
