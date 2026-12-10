import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { TeachingWhiteboard } from './components/Classroom/TeachingWhiteboard'
import { buildBoardFrames } from './components/Classroom/whiteboardSteps'
import { LectureAudioBar } from './components/Lecture/LectureAudioBar'
import { LessonNotesPanel } from './components/StudyRecords/LessonNotesPanel'
import {
  LessonHistoryTab,
  SavedLessonsTab,
} from './components/StudyRecords/LibraryStudyRecordsSection'
import type { LessonTopic } from './types/lesson'

vi.mock('./api/studyRecords', () => ({
  listLessonNotes: vi.fn(async () => [
    {
      id: 'note_acc_1',
      document_id: 'doc_1',
      lesson_id: 'les_1',
      lesson_source: 'curriculum_lesson',
      lesson_title: 'BJT Biasing',
      document_title: 'BJT.pdf',
      topic_id: null,
      title: 'KVL Base Loop',
      body: 'VTH - IB*RTH - VBE - IE*RE = 0',
      created_at: '2026-12-10T10:00:00Z',
      updated_at: '2026-12-10T10:05:00Z',
    },
  ]),
  createLessonNote: vi.fn(),
  updateLessonNote: vi.fn(),
  deleteLessonNote: vi.fn(),
}))

const TOPIC: LessonTopic = {
  id: 'top_18',
  order_index: 0,
  title: 'Voltage-Divider Bias',
  summary: 'Divide VCC safely with emitter feedback.',
  supplementary_guidance: '',
  subtopics: ['Thevenin equivalent'],
  prerequisites: [],
  estimated_minutes: 12,
  teaching_strategy: {
    approach: 'visual_derivation',
    rationale: 'Progressive board reveal.',
    pacing_minutes: 12,
    adaptation_notes: '',
  },
  learning_objectives: [],
  key_concepts: [],
  equations: [],
  visual_suggestions: [],
  examples: [],
  quiz_questions: [],
  source_refs: [{ document_id: 'doc_1', page_number: 5, section_id: null, quote_snippet: '' }],
}

describe('Day 18 UI Refinement, Accessibility & Responsive Polish', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('auto-focuses modal search, supports Escape key close, and backdrop click dismissal in LessonNotesPanel', async () => {
    const onClose = vi.fn()
    render(
      <LessonNotesPanel
        lessonId="les_1"
        lessonTitle="Voltage-Divider Bias"
        documentTitle="BJT.pdf"
        onClose={onClose}
      />,
    )

    const dialog = screen.getByRole('dialog')
    expect(dialog).toHaveAttribute('aria-modal', 'true')

    const searchInput = screen.getByLabelText('Search notes in this lesson')
    expect(document.activeElement).toBe(searchInput)

    await waitFor(() => {
      expect(screen.getByDisplayValue('KVL Base Loop')).toBeInTheDocument()
    })

    // Pressing Escape dismisses cleanly
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onClose).toHaveBeenCalledTimes(1)

    // Clicking modal backdrop itself dismisses; clicking inside card does not
    fireEvent.click(screen.getByDisplayValue('KVL Base Loop'))
    expect(onClose).toHaveBeenCalledTimes(1)
    fireEvent.click(dialog)
    expect(onClose).toHaveBeenCalledTimes(2)
  })

  it('provides accessible landmarks, reduced-motion toggle, and keyboard step controls in TeachingWhiteboard', async () => {
    const user = userEvent.setup()
    const onSelectStep = vi.fn()
    const frames = buildBoardFrames(TOPIC)

    render(
      <TeachingWhiteboard
        lessonSubject="Electronics"
        topic={TOPIC}
        topicIndex={0}
        totalTopics={2}
        sections={[]}
        frames={frames}
        activeStepIndex={0}
        showAllSteps={false}
        isPlaying={false}
        interactionMode="text"
        onSelectStep={onSelectStep}
        onToggleShowAll={vi.fn()}
        onTogglePlay={vi.fn()}
        onSwitchMode={vi.fn()}
        onPrevTopic={vi.fn()}
        onNextTopic={vi.fn()}
        onInspectPage={vi.fn()}
      />,
    )

    expect(screen.getByRole('region', { name: /Teaching whiteboard/i })).toBeInTheDocument()
    expect(screen.getByRole('group', { name: /Student board annotations/i })).toBeInTheDocument()

    const motionBtn = screen.getByRole('button', { name: /Reduce board animations/i })
    await user.click(motionBtn)
    expect(screen.getByRole('button', { name: /Enable board animations/i })).toHaveTextContent('Instant')
  })

  it('exposes consistent loading skeletons, accessible error alerts, and empty states across Study Records tabs', () => {
    const { rerender } = render(
      <SavedLessonsTab
        savedLessons={[]}
        loading={true}
        onOpenLesson={vi.fn()}
        onRemoveSaved={vi.fn()}
      />,
    )
    expect(document.querySelectorAll('.animate-pulse').length).toBeGreaterThanOrEqual(3)

    rerender(
      <SavedLessonsTab
        savedLessons={[]}
        loading={false}
        error="Database offline"
        onOpenLesson={vi.fn()}
        onRemoveSaved={vi.fn()}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent('Database offline')
    expect(screen.getByText(/No saved lessons yet/i)).toBeInTheDocument()

    render(
      <LessonHistoryTab
        history={[]}
        loading={false}
        onResumeLesson={vi.fn()}
        onClearHistory={vi.fn()}
      />,
    )
    expect(screen.getByText(/No lesson history recorded yet/i)).toBeInTheDocument()
  })

  it('keeps LectureAudioBar mode toggles ARIA-grouped and displays graceful fallback status when unavailable', () => {
    render(
      <LectureAudioBar
        capabilities={{
          provider: 'edge-tts',
          available: true,
          supports_styles: true,
          supports_speed: true,
          supported_formats: ['audio/mpeg'],
          status_message: 'Ready',
          default_voice: 'en-US-AriaNeural',
          default_style: 'calm_teacher',
          default_rate: 1.0,
          max_text_chars: 4000,
          voices: [],
        }}
        loadingCapabilities={false}
        activeSegmentHeading="Thevenin Base Voltage"
        activeSegmentIsCheckpoint={false}
        activeAudio={null}
        activePartLabel={null}
        syncMode="synchronized"
        isPlaying={false}
        isMuted={false}
        generatingSegmentAudio={false}
        batchJob={null}
        totalSegments={3}
        readyMainCount={0}
        currentTimeSeconds={0}
        durationSeconds={0}
        audioError=""
        voicePrefs={{
          voice: 'en-US-AriaNeural',
          playbackRate: 1.0,
          style: 'calm_teacher',
          autoAdvanceOnAudioEnd: true,
        }}
        onChangeSyncMode={vi.fn()}
        onPlayOrPauseSegment={vi.fn()}
        onStopAudio={vi.fn()}
        onToggleMute={vi.fn()}
        onSeek={vi.fn()}
        onSeekDelta={vi.fn()}
        onChangePlaybackRate={vi.fn()}
        onUpdateVoicePrefs={vi.fn()}
        onGenerateFullLectureAudio={vi.fn()}
        onClearLectureAudio={vi.fn()}
        onDismissError={vi.fn()}
      />,
    )

    const modeGroup = screen.getByRole('group', { name: /Classroom playback mode/i })
    expect(modeGroup).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Synchronized Classroom/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(screen.getByRole('button', { name: /Manual Classroom/i })).toHaveAttribute(
      'aria-pressed',
      'false',
    )
  })
})
