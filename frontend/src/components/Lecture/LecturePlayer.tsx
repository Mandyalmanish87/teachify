import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock,
  Layers,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Timer,
  Volume2,
} from 'lucide-react'
import {
  deleteLectureAudio,
  fetchAudioCapabilities,
  fetchAudioJobStatus,
  fetchLectureAudioManifest,
  generateSegmentAudio,
  resolveAudioStreamUrl,
  startLectureAudioGeneration,
} from '../../api/audio'
import {
  fetchLectureTimelineBundle,
  fetchSegmentTimeline,
  patchSyncProgress,
} from '../../api/timelines'
import type {
  AudioCapabilitiesResponse,
  AudioGenerationJobStatus,
  AudioSegmentPart,
  AudioVoicePreferences,
  SegmentAudioMetadata,
} from '../../types/audio'
import type {
  SyncClassroomMode,
  SyncProgressState,
  TeachingTimeline,
} from '../../types/timeline'
import type { Curriculum, CurriculumLesson } from '../../types/curriculum'
import type { DocumentDetail } from '../../types/document'
import type { DocumentKnowledgeResponse } from '../../types/knowledge'
import type {
  Lecture,
  LectureProgress,
  LectureSection,
  LectureSegment,
  LectureSummary,
} from '../../types/lecture'
import type { LessonPlan } from '../../types/lesson'
import type { CitationInspectionTarget } from '../../types/qa'
import { RichMathText } from '../Math/RichMathText'
import { LectureAudioBar } from './LectureAudioBar'
import { LectureSegmentView } from './LectureSegmentView'
import { projectTimelineState } from './timelineSyncReducer'

const VOICE_PREFS_STORAGE_KEY = 'als_tts_voice_settings_v1'

const DEFAULT_VOICE_PREFS: AudioVoicePreferences = {
  voice: 'en-US-AriaNeural',
  style: 'calm_teacher',
  playbackRate: 1.0,
  autoAdvanceOnAudioEnd: false,
}

function loadSavedVoicePrefs(): AudioVoicePreferences {
  try {
    const raw = window.localStorage.getItem(VOICE_PREFS_STORAGE_KEY)
    if (!raw) return DEFAULT_VOICE_PREFS
    const parsed = JSON.parse(raw) as Partial<AudioVoicePreferences>
    return {
      voice: typeof parsed.voice === 'string' && parsed.voice ? parsed.voice : DEFAULT_VOICE_PREFS.voice,
      style:
        parsed.style === 'calm_teacher' ||
        parsed.style === 'clear_slow' ||
        parsed.style === 'focused_review'
          ? parsed.style
          : DEFAULT_VOICE_PREFS.style,
      playbackRate:
        typeof parsed.playbackRate === 'number' && parsed.playbackRate >= 0.5 && parsed.playbackRate <= 2.0
          ? parsed.playbackRate
          : 1.0,
      autoAdvanceOnAudioEnd: Boolean(parsed.autoAdvanceOnAudioEnd),
    }
  } catch {
    return DEFAULT_VOICE_PREFS
  }
}

interface TopicOption {
  key: string
  topicId: string | null
  lessonId: string | null
  curriculumId: string | null
  label: string
  meta: string
}

interface FlattenedSegmentEntry {
  section: LectureSection
  segment: LectureSegment
  flatIndex: number
}

interface LecturePlayerProps {
  document: DocumentDetail
  knowledge: DocumentKnowledgeResponse | null
  curriculum: Curriculum | null
  activeLesson: LessonPlan | null
  lectures: LectureSummary[]
  activeLecture: Lecture | null
  activeSegmentId: string | null
  loadingLectures: boolean
  generatingLecture: boolean
  generationProgressText: string
  lectureError: string
  onSelectLecture: (lectureId: string) => void
  onGenerateLecture: (params: {
    curriculumId: string | null
    lessonId: string | null
    topicId: string | null
    topicTitle: string
    focusPrompt: string
    forceRegenerate?: boolean
    resume?: boolean
  }) => Promise<void>
  onRegenerateLecture: (lectureId: string, focusPrompt?: string) => Promise<void>
  onNavigateSegment: (sectionId: string, segmentId: string) => void
  onPersistProgress: (
    lectureId: string,
    update: {
      current_section_id?: string
      current_segment_id?: string
      completed_segment_id?: string
      mark_segment_complete?: boolean
      is_completed?: boolean
    },
  ) => Promise<LectureProgress | null>
  onInspectPage: (pageNumber: number, target?: CitationInspectionTarget) => void
  onOpenVisualInWhiteboard?: (visualId: string, returnSegmentId: string) => void
  onAskTutorAboutSegment: (prompt: string) => void
}

function formatTotalDuration(totalSeconds: number): string {
  const mins = Math.max(1, Math.round(totalSeconds / 60))
  return `${mins} min`
}

export function LecturePlayer({
  document,
  knowledge,
  curriculum,
  activeLesson,
  lectures,
  activeLecture,
  activeSegmentId,
  loadingLectures,
  generatingLecture,
  generationProgressText,
  lectureError,
  onSelectLecture,
  onGenerateLecture,
  onRegenerateLecture,
  onNavigateSegment,
  onPersistProgress,
  onInspectPage,
  onOpenVisualInWhiteboard,
  onAskTutorAboutSegment,
}: LecturePlayerProps) {
  const [selectedTopicKey, setSelectedTopicKey] = useState<string>('')
  const [focusPrompt, setFocusPrompt] = useState<string>('')
  const [expandedSections, setExpandedSections] = useState<Record<string, boolean>>({})
  const [showObjectives, setShowObjectives] = useState(false)
  const [autoAdvanceEnabled, setAutoAdvanceEnabled] = useState(false)
  const [isPaused, setIsPaused] = useState(false)
  const [countdownSeconds, setCountdownSeconds] = useState<number>(0)
  const [dismissedResumeForLectureId, setDismissedResumeForLectureId] = useState<string | null>(null)
  const [outlineOpenMobile, setOutlineOpenMobile] = useState<boolean>(true)

  // Day 14 Voice Generation & Playback State
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const [audioCapabilities, setAudioCapabilities] = useState<AudioCapabilitiesResponse | null>(null)
  const [loadingAudioCaps, setLoadingAudioCaps] = useState<boolean>(true)
  const [voicePrefs, setVoicePrefs] = useState<AudioVoicePreferences>(() => loadSavedVoicePrefs())
  const [lectureAssets, setLectureAssets] = useState<SegmentAudioMetadata[]>([])
  const [activeAudio, setActiveAudio] = useState<SegmentAudioMetadata | null>(null)
  const [playingPart, setPlayingPart] = useState<AudioSegmentPart | null>(null)
  const [audioIsPlaying, setAudioIsPlaying] = useState<boolean>(false)
  const [audioMuted, setAudioMuted] = useState<boolean>(false)
  const [audioTimeSeconds, setAudioTimeSeconds] = useState<number>(0)
  const [audioDurationSeconds, setAudioDurationSeconds] = useState<number>(0)
  const [generatingSegmentAudio, setGeneratingSegmentAudio] = useState<boolean>(false)
  const [batchAudioJob, setBatchAudioJob] = useState<AudioGenerationJobStatus | null>(null)
  const [audioError, setAudioError] = useState<string>('')

  // Day 15 Audio & Whiteboard Synchronization State
  const [syncMode, setSyncMode] = useState<SyncClassroomMode>('synchronized')
  const [timelinesBySegmentId, setTimelinesBySegmentId] = useState<Record<string, TeachingTimeline>>({})
  const [syncProgress, setSyncProgress] = useState<SyncProgressState | null>(null)
  const [acknowledgedCheckpointIds, setAcknowledgedCheckpointIds] = useState<Set<string>>(() => new Set())
  const pendingResumeSeekSecondsRef = useRef<number | null>(null)
  const lastSyncPersistAtRef = useRef<number>(0)
  const attemptedTimelineFetchRef = useRef<Set<string>>(new Set())
  const bundleLoadedLectureIdRef = useRef<string | null>(null)

  const topicOptions: TopicOption[] = useMemo(() => {
    const opts: TopicOption[] = []
    if (curriculum && knowledge) {
      const kTopicMap = new Map(
        knowledge.chapters.flatMap((c) => c.topics.map((t) => [t.id, t] as const)),
      )
      curriculum.lessons.forEach((les: CurriculumLesson) => {
        les.topic_ids.forEach((tid) => {
          const kt = kTopicMap.get(tid)
          if (kt) {
            opts.push({
              key: `cur:${les.id}:${kt.id}`,
              topicId: kt.id,
              lessonId: les.id,
              curriculumId: curriculum.id,
              label: kt.title,
              meta: `Lesson ${les.order_index + 1} · pp. ${kt.start_page}-${kt.end_page}`,
            })
          }
        })
      })
    } else if (knowledge && knowledge.chapters.length > 0) {
      knowledge.chapters.forEach((ch) => {
        ch.topics.forEach((t) => {
          opts.push({
            key: `kg:${t.id}`,
            topicId: t.id,
            lessonId: activeLesson?.lesson_id ?? null,
            curriculumId: null,
            label: t.title,
            meta: `${ch.title} · pp. ${t.start_page}-${t.end_page}`,
          })
        })
      })
    } else if (activeLesson) {
      activeLesson.topics.forEach((t) => {
        opts.push({
          key: `les:${activeLesson.lesson_id}:${t.id}`,
          topicId: t.id,
          lessonId: activeLesson.lesson_id,
          curriculumId: null,
          label: t.title,
          meta: `${t.estimated_minutes} min`,
        })
      })
    }

    if (opts.length === 0) {
      opts.push({
        key: `doc:${document.document_id}`,
        topicId: null,
        lessonId: activeLesson?.lesson_id ?? null,
        curriculumId: curriculum?.id ?? null,
        label: document.metadata.title || document.filename,
        meta: `${document.page_count} pages`,
      })
    }
    return opts
  }, [curriculum, knowledge, activeLesson, document])

  useEffect(() => {
    if (!topicOptions.some((o) => o.key === selectedTopicKey)) {
      const preferred =
        topicOptions.find((o) => /voltage[- ]divider/i.test(o.label)) ?? topicOptions[0]
      if (preferred) setSelectedTopicKey(preferred.key)
    }
  }, [topicOptions, selectedTopicKey])

  const selectedTopicOpt =
    topicOptions.find((o) => o.key === selectedTopicKey) ?? topicOptions[0]

  const flatSegments: FlattenedSegmentEntry[] = useMemo(() => {
    if (!activeLecture) return []
    const list: FlattenedSegmentEntry[] = []
    let counter = 0
    for (const sec of activeLecture.sections) {
      for (const seg of sec.segments) {
        list.push({ section: sec, segment: seg, flatIndex: counter++ })
      }
    }
    return list
  }, [activeLecture])

  const activeEntry = useMemo(() => {
    if (flatSegments.length === 0) return null
    if (activeSegmentId) {
      const found = flatSegments.find((e) => e.segment.id === activeSegmentId)
      if (found) return found
    }
    return flatSegments[0]
  }, [flatSegments, activeSegmentId])

  const assetMap = useMemo(() => {
    const map = new Map<string, SegmentAudioMetadata>()
    for (const item of lectureAssets) {
      map.set(`${item.segment_id}:${item.part}`, item)
    }
    return map
  }, [lectureAssets])

  const readyMainCount = useMemo(() => {
    const ids = new Set<string>()
    for (const item of lectureAssets) {
      if (item.part === 'main') ids.add(item.segment_id)
    }
    return ids.size
  }, [lectureAssets])

  const stopAudioPlayback = useCallback(() => {
    const el = audioRef.current
    if (el) {
      if (el.hasAttribute('src')) {
        try {
          el.pause()
          el.currentTime = 0
        } catch {
          // Ignore seek/pause errors before metadata loaded or in test shims
        }
        el.removeAttribute('src')
        try {
          el.load()
        } catch {
          // Ignore load errors in test shims
        }
      }
    }
    setAudioIsPlaying(false)
    setAudioTimeSeconds(0)
    setAudioDurationSeconds(0)
    setPlayingPart(null)
  }, [])

  const updateVoicePrefs = useCallback((patch: Partial<AudioVoicePreferences>) => {
    setVoicePrefs((prev) => {
      const next = { ...prev, ...patch }
      try {
        window.localStorage.setItem(VOICE_PREFS_STORAGE_KEY, JSON.stringify(next))
      } catch {
        // Ignore storage quota errors
      }
      return next
    })
  }, [])

  const refreshManifest = useCallback(async () => {
    if (!activeLecture) {
      setLectureAssets([])
      setBatchAudioJob(null)
      return
    }
    try {
      const manifest = await fetchLectureAudioManifest(activeLecture.id, {
        voice: voicePrefs.voice,
        style: voicePrefs.style,
        speaking_rate: 1.0,
      })
      setLectureAssets(Array.isArray(manifest?.assets) ? manifest.assets : [])
      if (manifest?.latest_job) {
        setBatchAudioJob(manifest.latest_job)
      } else {
        setBatchAudioJob(null)
      }
    } catch {
      // Keep reading experience smooth even if audio manifest query fails
    }
  }, [activeLecture?.id, voicePrefs.voice, voicePrefs.style])

  // Load TTS capabilities once cleanly
  useEffect(() => {
    let cancelled = false
    setLoadingAudioCaps(true)
    fetchAudioCapabilities()
      .then((caps) => {
        if (cancelled) return
        setAudioCapabilities(caps)
        if (caps.voices.length > 0) {
          setVoicePrefs((prev) => {
            const exists = caps.voices.some((v) => v.voice_id === prev.voice)
            if (exists) return prev
            return { ...prev, voice: caps.default_voice }
          })
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAudioCapabilities({
            provider: 'edge',
            fallback_provider: null,
            available: false,
            supports_styles: true,
            supports_speed: true,
            supported_formats: ['mp3'],
            default_voice: 'en-US-AriaNeural',
            default_style: 'calm_teacher',
            default_rate: 1.0,
            max_text_chars: 4000,
            voices: [],
            status_message: 'Voice service endpoint could not be reached.',
          })
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingAudioCaps(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  // Stop any playing audio on component unmount
  useEffect(() => {
    return () => {
      stopAudioPlayback()
    }
  }, [stopAudioPlayback])

  // Fetch cached lecture audio manifest when active lecture or voice/style changes
  useEffect(() => {
    stopAudioPlayback()
    setActiveAudio(null)
    setAudioError('')
    void refreshManifest()
  }, [activeLecture?.id, voicePrefs.voice, voicePrefs.style, refreshManifest, stopAudioPlayback])

  // Load Day 15 timelines + persistent sync progress for active lecture (never autoplays)
  useEffect(() => {
    attemptedTimelineFetchRef.current.clear()
    bundleLoadedLectureIdRef.current = null
    if (!activeLecture?.id) {
      setTimelinesBySegmentId({})
      setSyncProgress(null)
      return
    }
    const targetLecId = activeLecture.id
    let cancelled = false
    fetchLectureTimelineBundle(targetLecId)
      .then((bundle) => {
        if (cancelled) return
        bundleLoadedLectureIdRef.current = targetLecId
        const bySeg: Record<string, TeachingTimeline> = {}
        for (const tl of bundle?.timelines ?? []) {
          if (tl && typeof tl.segment_id === 'string' && Array.isArray(tl.ordered_cues)) {
            bySeg[tl.segment_id] = tl
            attemptedTimelineFetchRef.current.add(`${targetLecId}:${tl.segment_id}`)
          }
        }
        setTimelinesBySegmentId(bySeg)
        if (bundle?.sync_progress) {
          setSyncProgress(bundle.sync_progress)
          if (
            bundle.sync_progress.sync_mode === 'synchronized' ||
            bundle.sync_progress.sync_mode === 'manual'
          ) {
            setSyncMode(bundle.sync_progress.sync_mode)
          }
          if (
            bundle.sync_progress.current_segment_id &&
            bundle.sync_progress.playback_position_ms > 500
          ) {
            pendingResumeSeekSecondsRef.current =
              bundle.sync_progress.playback_position_ms / 1000
          }
        }
      })
      .catch(() => {
        if (!cancelled) {
          bundleLoadedLectureIdRef.current = targetLecId
          setTimelinesBySegmentId({})
        }
      })
    return () => {
      cancelled = true
    }
  }, [activeLecture?.id])

  // Ensure active segment timeline is fetched lazily at most once per (lecture, segment)
  useEffect(() => {
    if (!activeLecture?.id || !activeEntry?.segment.id) return
    if (bundleLoadedLectureIdRef.current !== activeLecture.id) return
    if (timelinesBySegmentId[activeEntry.segment.id]) return
    const fetchKey = `${activeLecture.id}:${activeEntry.segment.id}`
    if (attemptedTimelineFetchRef.current.has(fetchKey)) return
    attemptedTimelineFetchRef.current.add(fetchKey)

    let cancelled = false
    fetchSegmentTimeline(activeLecture.id, activeEntry.segment.id)
      .then((tl) => {
        if (cancelled) return
        if (tl && typeof tl.segment_id === 'string' && Array.isArray(tl.ordered_cues)) {
          setTimelinesBySegmentId((prev) => ({ ...prev, [tl.segment_id]: tl }))
        }
      })
      .catch(() => {
        // Fallback gracefully to Manual view when timeline is unavailable
      })
    return () => {
      cancelled = true
    }
  }, [activeLecture?.id, activeEntry?.segment.id, timelinesBySegmentId])

  // Keep activeAudio synchronized cleanly with the selected segment (without autoplaying)
  useEffect(() => {
    if (!activeEntry) {
      setActiveAudio(null)
      return
    }
    const segMain = assetMap.get(`${activeEntry.segment.id}:main`) ?? null
    setActiveAudio((prev) => {
      if (prev && prev.segment_id === activeEntry.segment.id) {
        const refreshed = assetMap.get(`${prev.segment_id}:${prev.part}`)
        return refreshed ?? prev
      }
      return segMain
    })
  }, [activeEntry?.segment.id, assetMap])

  // Poll batch lecture audio job when active
  useEffect(() => {
    if (!batchAudioJob || (batchAudioJob.status !== 'running' && batchAudioJob.status !== 'pending')) {
      return
    }
    const timer = window.setInterval(() => {
      void fetchAudioJobStatus(batchAudioJob.job_id)
        .then((updated) => {
          setBatchAudioJob(updated)
          void refreshManifest()
          if (updated.status !== 'running' && updated.status !== 'pending') {
            window.clearInterval(timer)
          }
        })
        .catch(() => {
          window.clearInterval(timer)
        })
    }, 900)
    return () => window.clearInterval(timer)
  }, [batchAudioJob?.job_id, batchAudioJob?.status, refreshManifest])

  // Apply live playbackRate and muted properties directly to single <audio> instance
  useEffect(() => {
    const el = audioRef.current
    if (!el) return
    el.playbackRate = voicePrefs.playbackRate
    el.muted = audioMuted
  }, [voicePrefs.playbackRate, audioMuted])

  useEffect(() => {
    if (!activeLecture) return
    const nextExpanded: Record<string, boolean> = {}
    activeLecture.sections.forEach((sec, idx) => {
      nextExpanded[sec.id] =
        activeEntry ? sec.id === activeEntry.section.id : idx === 0
    })
    setExpandedSections(nextExpanded)
    setAutoAdvanceEnabled(false)
    setIsPaused(false)
  }, [activeLecture?.id])

  useEffect(() => {
    if (activeEntry) {
      setExpandedSections((prev) => ({
        ...prev,
        [activeEntry.section.id]: true,
      }))
    }
  }, [activeEntry?.section.id])

  const completedSet = useMemo(
    () => new Set(activeLecture?.progress?.completed_segment_ids ?? []),
    [activeLecture?.progress?.completed_segment_ids],
  )

  const progressPercent = useMemo(() => {
    if (flatSegments.length === 0) return 0
    return Math.round((completedSet.size / flatSegments.length) * 100)
  }, [completedSet.size, flatSegments.length])

  const savedBookmarkSegment = useMemo(() => {
    if (!activeLecture?.progress?.current_segment_id) return null
    const idx = flatSegments.findIndex(
      (e) => e.segment.id === activeLecture.progress?.current_segment_id,
    )
    if (idx <= 0 && completedSet.size === 0) return null
    return flatSegments[idx] ?? null
  }, [activeLecture?.progress?.current_segment_id, flatSegments, completedSet.size])

  const showResumeOffer = Boolean(
    activeLecture &&
      savedBookmarkSegment &&
      dismissedResumeForLectureId !== activeLecture.id &&
      activeEntry?.segment.id !== savedBookmarkSegment.segment.id,
  )

  const goToFlatIndex = useCallback(
    (targetIdx: number, opts?: { preserveAudio?: boolean }) => {
      if (!activeLecture || flatSegments.length === 0) return
      const clamped = Math.max(0, Math.min(flatSegments.length - 1, targetIdx))
      const entry = flatSegments[clamped]
      if (!opts?.preserveAudio) {
        stopAudioPlayback()
        pendingResumeSeekSecondsRef.current = null
        setAcknowledgedCheckpointIds(new Set())
      }
      setDismissedResumeForLectureId(activeLecture.id)
      onNavigateSegment(entry.section.id, entry.segment.id)
      void onPersistProgress(activeLecture.id, {
        current_section_id: entry.section.id,
        current_segment_id: entry.segment.id,
      })
      void patchSyncProgress(activeLecture.id, {
        current_segment_id: entry.segment.id,
        playback_position_ms: 0,
      }).catch(() => {})
    },
    [activeLecture, flatSegments, onNavigateSegment, onPersistProgress, stopAudioPlayback],
  )

  const activeTimeline = activeEntry
    ? timelinesBySegmentId[activeEntry.segment.id] ?? null
    : null

  const syncProjection = useMemo(
    () =>
      projectTimelineState(
        activeTimeline,
        activeEntry?.segment ?? null,
        audioTimeSeconds * 1000,
        playingPart === 'explanation' ? 'manual' : syncMode,
        acknowledgedCheckpointIds,
      ),
    [
      activeTimeline,
      activeEntry?.segment,
      audioTimeSeconds,
      playingPart,
      syncMode,
      acknowledgedCheckpointIds,
    ],
  )

  // Pause audio automatically at intentional `checkpoint_pause` cues until student continues
  useEffect(() => {
    if (
      syncMode === 'synchronized' &&
      audioIsPlaying &&
      playingPart === 'main' &&
      syncProjection.checkpointPauseCue &&
      audioRef.current
    ) {
      audioRef.current.pause()
      setAudioIsPlaying(false)
    }
  }, [syncMode, audioIsPlaying, playingPart, syncProjection.checkpointPauseCue])

  const persistCurrentSyncPosition = useCallback(
    (positionSeconds: number, cueId?: string | null) => {
      if (!activeLecture || !activeEntry) return
      void patchSyncProgress(activeLecture.id, {
        current_segment_id: activeEntry.segment.id,
        playback_position_ms: Math.max(0, Math.round(positionSeconds * 1000)),
        active_cue_id: cueId ?? syncProjection.activePrimaryCue?.cue_id ?? null,
        sync_mode: syncMode,
      })
        .then((saved) => setSyncProgress(saved))
        .catch(() => {})
    },
    [activeLecture, activeEntry, syncMode, syncProjection.activePrimaryCue?.cue_id],
  )

  const handleChangeSyncMode = useCallback(
    (nextMode: SyncClassroomMode) => {
      setSyncMode(nextMode)
      if (activeLecture) {
        void patchSyncProgress(activeLecture.id, { sync_mode: nextMode })
          .then((saved) => setSyncProgress(saved))
          .catch(() => {})
      }
    },
    [activeLecture],
  )

  const handleSeekToSeconds = useCallback(
    (nextSeconds: number) => {
      const el = audioRef.current
      const maxDur =
        el && Number.isFinite(el.duration) && el.duration > 0
          ? el.duration
          : activeAudio?.duration_seconds ?? 0
      const clamped = Math.max(0, maxDur > 0 ? Math.min(maxDur, nextSeconds) : nextSeconds)
      if (el && Number.isFinite(clamped)) {
        try {
          el.currentTime = clamped
        } catch {
          // Ignore seek errors before metadata finishes loading
        }
      }
      setAudioTimeSeconds(clamped)
      persistCurrentSyncPosition(clamped)
    },
    [activeAudio?.duration_seconds, persistCurrentSyncPosition],
  )

  const handleSeekDelta = useCallback(
    (deltaSeconds: number) => {
      const baseSec = audioRef.current ? audioRef.current.currentTime : audioTimeSeconds
      handleSeekToSeconds(baseSec + deltaSeconds)
    },
    [audioTimeSeconds, handleSeekToSeconds],
  )

  const handleContinueAfterCheckpoint = useCallback(() => {
    if (!activeEntry) return
    const cpKey =
      syncProjection.checkpointPauseCue?.content_ref.target_id || activeEntry.segment.id
    setAcknowledgedCheckpointIds((prev) => {
      const next = new Set(prev)
      next.add(cpKey)
      return next
    })
    if (activeLecture) {
      void onPersistProgress(activeLecture.id, {
        completed_segment_id: activeEntry.segment.id,
        mark_segment_complete: true,
      })
    }
    if (activeEntry.flatIndex + 1 < flatSegments.length) {
      goToFlatIndex(activeEntry.flatIndex + 1)
    }
  }, [
    activeEntry,
    activeLecture,
    flatSegments.length,
    goToFlatIndex,
    onPersistProgress,
    syncProjection.checkpointPauseCue?.content_ref.target_id,
  ])

  const playSegmentPartAudio = useCallback(
    async (
      targetLecture: Lecture,
      targetSegment: LectureSegment,
      part: AudioSegmentPart,
    ) => {
      const el = audioRef.current
      if (!el) return

      // Toggle pause/resume if clicking the exact same track already loaded
      if (
        activeAudio &&
        activeAudio.segment_id === targetSegment.id &&
        activeAudio.part === part &&
        el.src
      ) {
        if (!el.paused) {
          el.pause()
          setAudioIsPlaying(false)
          return
        }
        try {
          el.playbackRate = voicePrefs.playbackRate
          el.muted = audioMuted
          await el.play()
          setAudioIsPlaying(true)
          setPlayingPart(part)
          return
        } catch {
          // Fall through to reload src cleanly
        }
      }

      setAudioError('')
      el.pause()
      setAudioIsPlaying(false)

      let metadata = assetMap.get(`${targetSegment.id}:${part}`) ?? null
      if (!metadata) {
        setGeneratingSegmentAudio(true)
        try {
          metadata = await generateSegmentAudio(targetLecture.id, targetSegment.id, {
            part,
            voice: voicePrefs.voice,
            style: voicePrefs.style,
            speaking_rate: 1.0,
          })
          setLectureAssets((prev) => {
            const filtered = prev.filter(
              (a) => !(a.segment_id === metadata!.segment_id && a.part === metadata!.part),
            )
            return [metadata!, ...filtered]
          })
        } catch (err) {
          const msg = err instanceof Error ? err.message : 'Unable to generate segment audio.'
          setAudioError(msg)
          setGeneratingSegmentAudio(false)
          return
        }
        setGeneratingSegmentAudio(false)
      }

      setActiveAudio(metadata)
      setPlayingPart(part)
      setAudioTimeSeconds(0)
      setAudioDurationSeconds(metadata.duration_seconds)

      const streamUrl = resolveAudioStreamUrl(metadata.audio_url)
      el.src = streamUrl
      el.playbackRate = voicePrefs.playbackRate
      el.muted = audioMuted
      el.load()
      try {
        await el.play()
        setAudioIsPlaying(true)
      } catch (err) {
        setAudioIsPlaying(false)
        setAudioError(
          err instanceof Error
            ? `Audio ready, press Play to start narration (${err.message}).`
            : 'Audio ready, press Play to start narration.',
        )
      }
    },
    [activeAudio, assetMap, audioMuted, voicePrefs.playbackRate, voicePrefs.style, voicePrefs.voice],
  )

  const handlePlayOrPauseActiveSegment = useCallback(() => {
    if (!activeLecture || !activeEntry) return
    const targetPart: AudioSegmentPart =
      activeAudio && activeAudio.segment_id === activeEntry.segment.id
        ? activeAudio.part
        : 'main'
    void playSegmentPartAudio(activeLecture, activeEntry.segment, targetPart)
  }, [activeAudio, activeEntry, activeLecture, playSegmentPartAudio])

  const handleAudioEnded = useCallback(() => {
    setAudioIsPlaying(false)
    if (!activeLecture || !activeEntry) return
    if (playingPart === 'main') {
      void onPersistProgress(activeLecture.id, {
        completed_segment_id: activeEntry.segment.id,
        mark_segment_complete: true,
      })
    }
    const canContinue =
      voicePrefs.autoAdvanceOnAudioEnd &&
      playingPart === 'main' &&
      activeEntry.flatIndex + 1 < flatSegments.length
    if (canContinue) {
      const nextEntry = flatSegments[activeEntry.flatIndex + 1]
      goToFlatIndex(activeEntry.flatIndex + 1, { preserveAudio: true })
      void playSegmentPartAudio(activeLecture, nextEntry.segment, 'main')
    } else {
      setPlayingPart(null)
    }
  }, [
    activeEntry,
    activeLecture,
    flatSegments,
    goToFlatIndex,
    onPersistProgress,
    playSegmentPartAudio,
    playingPart,
    voicePrefs.autoAdvanceOnAudioEnd,
  ])

  const handleGenerateFullLectureAudio = useCallback(async () => {
    if (!activeLecture) return
    setAudioError('')
    try {
      const job = await startLectureAudioGeneration(activeLecture.id, {
        voice: voicePrefs.voice,
        style: voicePrefs.style,
        speaking_rate: 1.0,
      })
      setBatchAudioJob(job)
      await refreshManifest()
    } catch (err) {
      setAudioError(
        err instanceof Error ? err.message : 'Unable to start lecture audio synthesis.',
      )
    }
  }, [activeLecture, refreshManifest, voicePrefs.style, voicePrefs.voice])

  const handleClearLectureAudio = useCallback(async () => {
    if (!activeLecture) return
    stopAudioPlayback()
    setActiveAudio(null)
    setAudioError('')
    try {
      await deleteLectureAudio(activeLecture.id)
      setLectureAssets([])
      setBatchAudioJob(null)
    } catch (err) {
      setAudioError(err instanceof Error ? err.message : 'Unable to delete cached audio.')
    }
  }, [activeLecture, stopAudioPlayback])

  // Optional, non-coercive self-paced timed progression (no audio claims)
  useEffect(() => {
    if (!autoAdvanceEnabled || isPaused || !activeLecture || !activeEntry) {
      setCountdownSeconds(0)
      return
    }
    if (activeEntry.flatIndex >= flatSegments.length - 1) {
      setAutoAdvanceEnabled(false)
      setCountdownSeconds(0)
      return
    }

    const paceSecs = Math.max(6, Math.min(45, Math.round(activeEntry.segment.estimated_duration_seconds / 4)))
    setCountdownSeconds(paceSecs)

    const interval = window.setInterval(() => {
      setCountdownSeconds((prev) => {
        if (prev <= 1) {
          window.clearInterval(interval)
          void onPersistProgress(activeLecture.id, {
            completed_segment_id: activeEntry.segment.id,
            mark_segment_complete: true,
          })
          goToFlatIndex(activeEntry.flatIndex + 1)
          return 0
        }
        return prev - 1
      })
    }, 1000)

    return () => window.clearInterval(interval)
  }, [
    autoAdvanceEnabled,
    isPaused,
    activeLecture?.id,
    activeEntry?.segment.id,
    activeEntry?.flatIndex,
    flatSegments.length,
    goToFlatIndex,
    onPersistProgress,
  ])

  function handleStartOrTogglePlayback() {
    if (!activeLecture || !activeEntry) return
    setDismissedResumeForLectureId(activeLecture.id)
    if (!autoAdvanceEnabled) {
      setIsPaused(false)
      setAutoAdvanceEnabled(true)
      return
    }
    setIsPaused((prev) => !prev)
  }

  function handleRestartLecture() {
    if (!activeLecture || flatSegments.length === 0) return
    setAutoAdvanceEnabled(false)
    setIsPaused(false)
    goToFlatIndex(0)
  }

  function handleToggleSegmentComplete(seg: LectureSegment) {
    if (!activeLecture) return
    const alreadyDone = completedSet.has(seg.id)
    void onPersistProgress(activeLecture.id, {
      completed_segment_id: seg.id,
      mark_segment_complete: !alreadyDone,
      is_completed:
        !alreadyDone && completedSet.size + 1 >= flatSegments.length ? true : false,
    })
  }

  const partialSummaryForSelected = useMemo(
    () =>
      lectures.find(
        (l) =>
          (selectedTopicOpt?.topicId
            ? l.topic_id === selectedTopicOpt.topicId
            : true) &&
          (l.status === 'partially_completed' || l.status === 'failed'),
      ) ?? null,
    [lectures, selectedTopicOpt],
  )

  return (
    <div aria-label="AI Lecture Mode" className="space-y-5">
      {/* Top Lecture Selector & Topic Generator Card */}
      <section className="rounded-2xl border border-[#dcd6c7] bg-[#fcfbf8] p-5 shadow-[0_14px_38px_rgba(45,42,33,0.05)]">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#b85d38] uppercase">
              LECTURE STUDIO · STRUCTURED READING & VISUALS
            </p>
            <h2 className="mt-1 mb-1 font-serif text-xl font-medium text-[#1f241d] sm:text-2xl">
              {activeLecture ? activeLecture.title : 'Prepare a Source-Grounded Lecture'}
            </h2>
            <p className="m-0 text-xs leading-relaxed text-[#5c6155]">
              {activeLecture
                ? activeLecture.description
                : 'Select a PDF topic below to generate a structured lecture with mathematical derivations, worked examples, visuals, and checkpoints.'}
            </p>
          </div>

          {lectures.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Switch saved lecture"
                value={activeLecture?.id ?? ''}
                disabled={loadingLectures || generatingLecture}
                onChange={(e) => {
                  if (e.target.value) onSelectLecture(e.target.value)
                }}
                className="max-w-[270px] rounded-full border border-[#ded8ca] bg-[#f6f3eb] px-3 py-1.5 text-xs text-[#262923]"
              >
                {lectures.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.title} (v{item.version_number}
                    {item.status !== 'completed' ? ` · ${item.status}` : ''})
                  </option>
                ))}
              </select>

              {activeLecture && (
                <button
                  type="button"
                  disabled={generatingLecture}
                  onClick={() => void onRegenerateLecture(activeLecture.id, focusPrompt)}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#2d3b31] hover:border-[#b85d38] disabled:opacity-50"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${generatingLecture ? 'animate-spin' : ''}`} />
                  <span>New Version</span>
                </button>
              )}
            </div>
          )}
        </div>

        {/* Topic & Focus Strip for New Generation */}
        <div className="mt-4 grid grid-cols-1 gap-3 border-t border-[#ece7dc] pt-4 md:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_auto] md:items-end">
          <div>
            <label
              htmlFor="lecture-topic-select"
              className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#787c70] uppercase"
            >
              Topic to Teach
            </label>
            <select
              id="lecture-topic-select"
              value={selectedTopicOpt?.key ?? ''}
              disabled={generatingLecture}
              onChange={(e) => setSelectedTopicKey(e.target.value)}
              className="w-full rounded-xl border border-[#ded8ca] bg-[#f8f6f0] px-3 py-2 text-xs text-[#1f241d]"
            >
              {topicOptions.map((opt) => (
                <option key={opt.key} value={opt.key}>
                  {opt.label} ({opt.meta})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="lecture-focus-input"
              className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#787c70] uppercase"
            >
              Optional Teaching Emphasis
            </label>
            <input
              id="lecture-focus-input"
              type="text"
              value={focusPrompt}
              disabled={generatingLecture}
              onChange={(e) => setFocusPrompt(e.target.value)}
              placeholder="e.g. Derive Thévenin base loop slowly and verify β stability"
              className="w-full rounded-xl border border-[#ded8ca] bg-[#f8f6f0] px-3 py-2 text-xs text-[#1f241d] placeholder:text-[#8d9084] focus:border-[#b85d38] focus:bg-white focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {partialSummaryForSelected && !generatingLecture && (
              <button
                type="button"
                onClick={() =>
                  void onGenerateLecture({
                    curriculumId: selectedTopicOpt.curriculumId,
                    lessonId: selectedTopicOpt.lessonId,
                    topicId: selectedTopicOpt.topicId,
                    topicTitle: selectedTopicOpt.label,
                    focusPrompt,
                    resume: true,
                  })
                }
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#b85d38] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#9c4c2b]"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                <span>Resume Build ({partialSummaryForSelected.completed_sections}/{partialSummaryForSelected.total_sections})</span>
              </button>
            )}

            <button
              type="button"
              disabled={generatingLecture || !selectedTopicOpt}
              onClick={() =>
                void onGenerateLecture({
                  curriculumId: selectedTopicOpt.curriculumId,
                  lessonId: selectedTopicOpt.lessonId,
                  topicId: selectedTopicOpt.topicId,
                  topicTitle: selectedTopicOpt.label,
                  focusPrompt,
                  forceRegenerate: false,
                  resume: true,
                })
              }
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-4 py-2 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] disabled:opacity-50"
            >
              {generatingLecture ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-[#f2a679]" />
                  <span>Preparing Lecture…</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-3.5 w-3.5 text-[#f2a679]" />
                  <span>Generate Lecture</span>
                </>
              )}
            </button>
          </div>
        </div>

        {/* Live Section-by-Section Progress Indicator */}
        {generatingLecture && (
          <div
            role="status"
            className="mt-4 flex items-center gap-2.5 rounded-xl border border-[#dfd8c8] bg-[#f8f5ec] px-4 py-2.5 text-xs text-[#2d3b31]"
          >
            <Loader2 className="h-4 w-4 shrink-0 animate-spin text-[#b85d38]" />
            <span>
              {generationProgressText ||
                'Planning lecture outline and verifying section evidence against SQLite PDF units…'}
            </span>
          </div>
        )}

        {/* Recoverable Generation Error Banner */}
        {lectureError && (
          <div
            role="alert"
            className="mt-4 flex flex-wrap items-start justify-between gap-3 rounded-xl border border-[#e3c3be] bg-[#fbefed] px-4 py-3 text-xs text-[#8f2e24]"
          >
            <div className="flex items-start gap-2">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <p className="m-0 leading-relaxed">{lectureError}</p>
            </div>
            {selectedTopicOpt && !generatingLecture && (
              <button
                type="button"
                onClick={() =>
                  void onGenerateLecture({
                    curriculumId: selectedTopicOpt.curriculumId,
                    lessonId: selectedTopicOpt.lessonId,
                    topicId: selectedTopicOpt.topicId,
                    topicTitle: selectedTopicOpt.label,
                    focusPrompt,
                    resume: true,
                  })
                }
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-white px-3 py-1 text-[11px] font-medium text-[#7c231a] hover:bg-[#f7dedb]"
              >
                <RefreshCw className="h-3 w-3" />
                <span>Retry / Resume</span>
              </button>
            )}
          </div>
        )}
      </section>

      {/* Active Lecture Playback Workspace */}
      {loadingLectures && !activeLecture && (
        <div className="flex min-h-[240px] items-center justify-center rounded-2xl border border-[#dcd6c7] bg-[#fcfbf8] p-8 text-sm text-[#5c6155]">
          <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#b85d38]" />
          Loading lecture sections and saved progress…
        </div>
      )}

      {!loadingLectures && !activeLecture && !generatingLecture && (
        <div className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7] p-10 text-center">
          <BookOpen className="mx-auto h-8 w-8 text-[#b85d38]" />
          <h3 className="mt-3 mb-1.5 font-serif text-xl font-medium text-[#1f241d]">
            No lecture open for this document yet
          </h3>
          <p className="mx-auto max-w-[540px] text-xs leading-relaxed text-[#5c6155]">
            Choose a topic above and click <strong>Generate Lecture</strong> to build a guided multi-section session with equations, visual demonstrations, and checkpoints.
          </p>
        </div>
      )}

      {activeLecture && (
        <>
          {/* Resume from saved position offer */}
          {showResumeOffer && savedBookmarkSegment && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#c9dac7] bg-[#eef5ed] px-5 py-3 text-xs text-[#213a23]">
              <span>
                Saved reading position: <strong>{savedBookmarkSegment.section.title}</strong> ·{' '}
                {savedBookmarkSegment.segment.heading}
              </span>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => goToFlatIndex(savedBookmarkSegment.flatIndex)}
                  className="cursor-pointer rounded-xl bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
                >
                  Resume Saved Position
                </button>
                <button
                  type="button"
                  onClick={() => handleRestartLecture()}
                  className="cursor-pointer rounded-xl border border-[#c3d5c0] bg-white px-3 py-1.5 text-xs font-medium text-[#2d3b31]"
                >
                  Start from Beginning
                </button>
              </div>
            </div>
          )}

          {/* Header Telemetry, Progress Bar & Controls */}
          <section className="space-y-4 rounded-2xl border border-[#dcd6c7] bg-[#fcfbf8] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] text-[#5c6155]">
                <span className="rounded-full bg-[#2d3b31] px-2.5 py-0.5 font-medium text-[#fcfbf7]">
                  {activeLecture.subject}
                </span>
                <span className="rounded-full bg-[#f4f1e8] px-2.5 py-0.5 text-[#5c5345]">
                  Topic: {activeLecture.topic_title}
                </span>
                <span className="inline-flex items-center gap-1 rounded-full bg-[#f4f1e8] px-2.5 py-0.5">
                  <Clock className="h-3 w-3 text-[#b85d38]" />
                  {formatTotalDuration(activeLecture.estimated_duration_seconds)}
                </span>
                <span className="rounded-full border border-[#ded8ca] bg-white px-2.5 py-0.5">
                  {completedSet.size}/{flatSegments.length} segments ({progressPercent}%)
                </span>
                {activeLecture.progress?.is_completed && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#eef5ed] px-2.5 py-0.5 text-[#2e5231]">
                    <CheckCircle2 className="h-3 w-3" />
                    Lecture Completed
                  </span>
                )}
              </div>

              {(activeLecture.learning_objectives.length > 0 ||
                activeLecture.prerequisites.length > 0) && (
                <button
                  type="button"
                  onClick={() => setShowObjectives((prev) => !prev)}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#ded8ca] bg-[#f8f6f0] px-3 py-1 font-mono text-[10px] text-[#4d5247] hover:border-[#2d3b31]"
                >
                  <span>
                    {showObjectives ? 'Hide Objectives & Prereqs' : 'Objectives & Prerequisites'}
                  </span>
                  <ChevronDown
                    className={`h-3 w-3 transition-transform ${showObjectives ? 'rotate-180' : ''}`}
                  />
                </button>
              )}
            </div>

            {/* Thin progress bar */}
            <div
              role="progressbar"
              aria-label="Lecture completion progress"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={progressPercent}
              className="h-1.5 w-full overflow-hidden rounded-full bg-[#ece7dc]"
            >
              <div
                className="h-full rounded-full bg-[#355c37] transition-all duration-300"
                style={{ width: `${progressPercent}%` }}
              />
            </div>

            {showObjectives && (
              <div className="grid grid-cols-1 gap-3 border-t border-[#ece7dc] pt-3 md:grid-cols-2">
                {activeLecture.learning_objectives.length > 0 && (
                  <div className="rounded-xl border border-[#e5dfd2] bg-[#f8f6f0] p-3 text-xs">
                    <span className="mb-1.5 block font-mono text-[10px] font-semibold text-[#355c37] uppercase">
                      Learning Objectives
                    </span>
                    <ul className="m-0 space-y-1 pl-4 text-[#2d3129]">
                      {activeLecture.learning_objectives.map((obj, idx) => (
                        <li key={idx}>
                          <RichMathText text={obj} inlineOnly />
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {activeLecture.prerequisites.length > 0 && (
                  <div className="rounded-xl border border-[#e5dfd2] bg-[#f8f6f0] p-3 text-xs">
                    <span className="mb-1.5 block font-mono text-[10px] font-semibold text-[#b85d38] uppercase">
                      Prerequisites Covered
                    </span>
                    <ul className="m-0 space-y-1 pl-4 text-[#2d3129]">
                      {activeLecture.prerequisites.map((pr, idx) => (
                        <li key={idx}>{pr}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}

            {/* Playback & Navigation Controls Bar */}
            {activeEntry && (
              <div className="space-y-3 border-t border-[#ece7dc] pt-3">
                {/* Single controlled audio element driving Day 15 synchronization timeline */}
                <audio
                  ref={audioRef}
                  preload="none"
                  onTimeUpdate={(e) => {
                    const t = e.currentTarget.currentTime
                    setAudioTimeSeconds(t)
                    const nowMs = Date.now()
                    if (nowMs - lastSyncPersistAtRef.current > 2500) {
                      lastSyncPersistAtRef.current = nowMs
                      persistCurrentSyncPosition(t)
                    }
                  }}
                  onSeeked={(e) => {
                    const t = e.currentTarget.currentTime
                    setAudioTimeSeconds(t)
                    persistCurrentSyncPosition(t)
                  }}
                  onLoadedMetadata={(e) => {
                    if (Number.isFinite(e.currentTarget.duration)) {
                      setAudioDurationSeconds(e.currentTarget.duration)
                    }
                    if (
                      pendingResumeSeekSecondsRef.current != null &&
                      syncProgress?.current_segment_id === activeEntry.segment.id
                    ) {
                      const resumeSec = Math.min(
                        e.currentTarget.duration || pendingResumeSeekSecondsRef.current,
                        pendingResumeSeekSecondsRef.current,
                      )
                      pendingResumeSeekSecondsRef.current = null
                      e.currentTarget.currentTime = resumeSec
                      setAudioTimeSeconds(resumeSec)
                    }
                  }}
                  onPlay={() => setAudioIsPlaying(true)}
                  onPause={(e) => {
                    setAudioIsPlaying(false)
                    persistCurrentSyncPosition(e.currentTarget.currentTime)
                  }}
                  onEnded={handleAudioEnded}
                  onError={() => {
                    setAudioIsPlaying(false)
                    setAudioError('Unable to stream audio for this segment. Try regenerating narration.')
                  }}
                />

                <LectureAudioBar
                  capabilities={audioCapabilities}
                  loadingCapabilities={loadingAudioCaps}
                  activeSegmentHeading={activeEntry.segment.heading}
                  activeSegmentIsCheckpoint={activeEntry.segment.segment_type === 'checkpoint'}
                  activeAudio={activeAudio}
                  activePartLabel={
                    activeAudio
                      ? activeAudio.part === 'explanation'
                        ? `${activeEntry.segment.heading} · Checkpoint Explanation`
                        : activeEntry.segment.heading
                      : null
                  }
                  activeTimeline={activeTimeline}
                  syncMode={syncMode}
                  activeCuePhrase={syncProjection.activePhraseText}
                  isPlaying={audioIsPlaying}
                  isMuted={audioMuted}
                  generatingSegmentAudio={generatingSegmentAudio}
                  batchJob={batchAudioJob}
                  totalSegments={flatSegments.length}
                  readyMainCount={readyMainCount}
                  currentTimeSeconds={audioTimeSeconds}
                  durationSeconds={audioDurationSeconds}
                  audioError={audioError}
                  voicePrefs={voicePrefs}
                  onChangeSyncMode={handleChangeSyncMode}
                  onPlayOrPauseSegment={handlePlayOrPauseActiveSegment}
                  onStopAudio={() => {
                    stopAudioPlayback()
                    persistCurrentSyncPosition(0, null)
                  }}
                  onToggleMute={() => setAudioMuted((prev) => !prev)}
                  onSeek={handleSeekToSeconds}
                  onSeekDelta={handleSeekDelta}
                  onChangePlaybackRate={(rate) => updateVoicePrefs({ playbackRate: rate })}
                  onUpdateVoicePrefs={updateVoicePrefs}
                  onGenerateFullLectureAudio={() => void handleGenerateFullLectureAudio()}
                  onClearLectureAudio={() => void handleClearLectureAudio()}
                  onDismissError={() => setAudioError('')}
                />

                <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={activeEntry.flatIndex === 0}
                    onClick={() => goToFlatIndex(activeEntry.flatIndex - 1)}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#2d3129] hover:border-[#2d3b31] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                    <span>Previous</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleStartOrTogglePlayback}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-3.5 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
                  >
                    {autoAdvanceEnabled && !isPaused ? (
                      <>
                        <Pause className="h-3.5 w-3.5 text-[#f2a679]" />
                        <span>Pause</span>
                      </>
                    ) : (
                      <>
                        <Play className="h-3.5 w-3.5 text-[#f2a679]" />
                        <span>
                          {autoAdvanceEnabled && isPaused
                            ? 'Continue'
                            : activeEntry.flatIndex === 0
                              ? 'Start Lecture'
                              : 'Auto-Advance'}
                        </span>
                      </>
                    )}
                  </button>

                  <button
                    type="button"
                    disabled={activeEntry.flatIndex >= flatSegments.length - 1}
                    onClick={() => {
                      void onPersistProgress(activeLecture.id, {
                        completed_segment_id: activeEntry.segment.id,
                        mark_segment_complete: true,
                      })
                      goToFlatIndex(activeEntry.flatIndex + 1)
                    }}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#2d3129] hover:border-[#2d3b31] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <span>Next Segment</span>
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>

                  <button
                    type="button"
                    onClick={handleRestartLecture}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-[#ded8ca] bg-[#f8f6f0] px-2.5 py-1.5 text-xs font-medium text-[#4d5247] hover:border-[#b85d38]"
                    title="Restart lecture from Section 1"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    <span>Restart</span>
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] text-[#6d7064]">
                  {autoAdvanceEnabled && countdownSeconds > 0 && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#eef5ed] px-2.5 py-1 text-[#2e5231]">
                      <Timer className="h-3 w-3" />
                      {isPaused ? 'Paused' : `Next in ${countdownSeconds}s`}
                    </span>
                  )}
                  <span>
                    Step {activeEntry.flatIndex + 1} of {flatSegments.length}
                  </span>
                </div>
                </div>
              </div>
            )}
          </section>

          {/* Responsive Two-Column Lecture Outline + Reading Area */}
          {activeEntry && (
            <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[270px_minmax(0,1fr)]">
              {/* Collapsible Section & Segment Outline */}
              <aside
                aria-label="Lecture section outline"
                className="rounded-2xl border border-[#dcd6c7] bg-[#fcfbf8] p-4"
              >
                <div className="mb-2.5 flex items-center justify-between gap-2">
                  <span className="font-mono text-[10px] font-semibold tracking-[0.1em] text-[#6d7064] uppercase">
                    Sections ({activeLecture.sections.length})
                  </span>
                  <button
                    type="button"
                    onClick={() => setOutlineOpenMobile((prev) => !prev)}
                    className="cursor-pointer rounded border border-[#ded8ca] bg-white px-2 py-0.5 font-mono text-[10px] text-[#4d5247] lg:hidden"
                  >
                    {outlineOpenMobile ? 'Collapse' : 'Show Outline'}
                  </button>
                </div>

                <div className={`space-y-2 ${outlineOpenMobile ? 'block' : 'hidden lg:block'}`}>
                  {activeLecture.sections.map((sec, sIdx) => {
                    const isOpen =
                      expandedSections[sec.id] ??
                      (activeEntry ? sec.id === activeEntry.section.id : sIdx === 0)
                    const secCompleted = sec.segments.filter((s) => completedSet.has(s.id)).length
                    const isCurrentSec = sec.id === activeEntry.section.id
                    return (
                      <div
                        key={sec.id}
                        className={`rounded-xl border transition-colors ${
                          isCurrentSec
                            ? 'border-[#2d3b31]/50 bg-[#f6f8f5]'
                            : 'border-[#e8e3d6] bg-white'
                        }`}
                      >
                        <button
                          type="button"
                          aria-expanded={isOpen}
                          onClick={() =>
                            setExpandedSections((prev) => ({
                              ...prev,
                              [sec.id]: !isOpen,
                            }))
                          }
                          className="flex w-full cursor-pointer items-start justify-between gap-2 p-2.5 text-left"
                        >
                          <div className="min-w-0 flex-1">
                            <span className="block font-mono text-[9.5px] text-[#7a7e72]">
                              Section {sIdx + 1} · {secCompleted}/{sec.segments.length} ·{' '}
                              {formatTotalDuration(sec.estimated_duration_seconds)}
                            </span>
                            <span className="mt-0.5 block text-xs font-medium text-[#1f241d]">
                              {sec.title}
                            </span>
                          </div>
                          <ChevronDown
                            className={`mt-1 h-3.5 w-3.5 shrink-0 text-[#787c70] transition-transform ${
                              isOpen ? 'rotate-180' : ''
                            }`}
                          />
                        </button>

                        {isOpen && (
                          <ul className="m-0 space-y-1 border-t border-[#ece7dc] p-2 list-none">
                            {sec.segments.map((seg) => {
                              const isCurrent = seg.id === activeEntry.segment.id
                              const done = completedSet.has(seg.id)
                              const entry = flatSegments.find((f) => f.segment.id === seg.id)
                              return (
                                <li key={seg.id}>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      if (entry) goToFlatIndex(entry.flatIndex)
                                    }}
                                    className={`flex w-full cursor-pointer items-start gap-2 rounded-lg px-2 py-1.5 text-left text-[11px] transition-colors ${
                                      isCurrent
                                        ? 'bg-[#2d3b31] font-medium text-[#fcfbf7]'
                                        : 'text-[#3c4036] hover:bg-[#efece3]'
                                    }`}
                                  >
                                    <span className="mt-0.5 shrink-0">
                                      {done ? (
                                        <CheckCircle2
                                          className={`h-3.5 w-3.5 ${
                                            isCurrent ? 'text-[#f2a679]' : 'text-[#355c37]'
                                          }`}
                                        />
                                      ) : (
                                        <span
                                          className={`inline-block h-2 w-2 rounded-full ${
                                            isCurrent ? 'bg-[#f2a679]' : 'bg-[#cfc8b6]'
                                          }`}
                                        />
                                      )}
                                    </span>
                                    <span className="min-w-0 flex-1 leading-snug">
                                      {seg.heading}
                                    </span>
                                    {assetMap.has(`${seg.id}:main`) && (
                                      <Volume2
                                        aria-label="Audio ready"
                                        className={`mt-0.5 h-3 w-3 shrink-0 ${
                                          isCurrent ? 'text-[#f2a679]' : 'text-[#355c37]'
                                        }`}
                                      />
                                    )}
                                  </button>
                                </li>
                              )
                            })}
                          </ul>
                        )}
                      </div>
                    )
                  })}
                </div>
              </aside>

              {/* Main Segment Content + Key Takeaways & Follow-Ups */}
              <div className="min-w-0 space-y-5">
                <LectureSegmentView
                  segment={activeEntry.segment}
                  sectionTitle={activeEntry.section.title}
                  sections={document.sections}
                  isCompleted={completedSet.has(activeEntry.segment.id)}
                  onToggleComplete={() => handleToggleSegmentComplete(activeEntry.segment)}
                  onInspectPage={onInspectPage}
                  onOpenVisualInWhiteboard={
                    onOpenVisualInWhiteboard
                      ? (visId) => onOpenVisualInWhiteboard(visId, activeEntry.segment.id)
                      : undefined
                  }
                  onAskTutorAboutSegment={onAskTutorAboutSegment}
                  hasAudioReady={assetMap.has(`${activeEntry.segment.id}:main`)}
                  audioAvailable={audioCapabilities ? audioCapabilities.available : true}
                  playingAudioPart={
                    audioIsPlaying && activeAudio?.segment_id === activeEntry.segment.id
                      ? playingPart
                      : null
                  }
                  generatingAudio={generatingSegmentAudio}
                  syncProjection={syncProjection}
                  onContinueCheckpointPause={handleContinueAfterCheckpoint}
                  onSwitchToManualMode={() => handleChangeSyncMode('manual')}
                  onPlayCheckpointQuestion={
                    activeEntry.segment.segment_type === 'checkpoint'
                      ? () =>
                          void playSegmentPartAudio(
                            activeLecture,
                            activeEntry.segment,
                            'main',
                          )
                      : undefined
                  }
                  onPlayCheckpointExplanation={
                    activeEntry.segment.segment_type === 'checkpoint'
                      ? () =>
                          void playSegmentPartAudio(
                            activeLecture,
                            activeEntry.segment,
                            'explanation',
                          )
                      : undefined
                  }
                />

                {/* Key Takeaways & Follow-Up Questions Footer */}
                {(activeLecture.key_takeaways.length > 0 ||
                  activeLecture.suggested_follow_ups.length > 0) && (
                  <section className="space-y-3 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5">
                    {activeLecture.key_takeaways.length > 0 && (
                      <div>
                        <span className="mb-1.5 flex items-center gap-1.5 font-mono text-[10px] font-semibold tracking-[0.08em] text-[#355c37] uppercase">
                          <Layers className="h-3.5 w-3.5" />
                          Lecture Key Takeaways
                        </span>
                        <ul className="m-0 space-y-1 pl-4 text-xs leading-relaxed text-[#2d3129]">
                          {activeLecture.key_takeaways.map((kt, idx) => (
                            <li key={idx}>
                              <RichMathText text={kt} inlineOnly />
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {activeLecture.suggested_follow_ups.length > 0 && (
                      <div className="border-t border-[#ece7dc] pt-3">
                        <span className="mb-1.5 block font-mono text-[10px] text-[#787c70] uppercase">
                          Ask the Tutor to Explore Further
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {activeLecture.suggested_follow_ups.map((q) => (
                            <button
                              key={q}
                              type="button"
                              onClick={() => onAskTutorAboutSegment(q)}
                              className="cursor-pointer rounded-full border border-[#ded8ca] bg-white px-3 py-1 text-[11px] text-[#2d3b31] hover:border-[#b85d38]"
                            >
                              {q}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </section>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
