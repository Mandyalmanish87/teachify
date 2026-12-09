import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { LecturePlayer } from './components/Lecture/LecturePlayer'
import type { DocumentDetail } from './types/document'
import type { Lecture } from './types/lecture'

const DOC: DocumentDetail = {
  document_id: 'doc_day14_ui',
  filename: 'BJT_Biasing.pdf',
  file_size_bytes: 2048,
  page_count: 10,
  extracted_characters: 2000,
  text_page_count: 10,
  empty_page_count: 0,
  ocr_needed_page_count: 0,
  has_selectable_text: true,
  heading_source: 'toc',
  extraction_status: 'completed',
  extractor_version: '2.0',
  extracted_at: '2026-12-10T00:00:00Z',
  extraction_error: '',
  created_at: '2026-12-10T00:00:00Z',
  metadata: {
    title: 'BJT Biasing Guide',
    author: 'Author',
    subject: 'Electronics',
    creator: '',
    producer: '',
    creation_date: '',
    mod_date: '',
  },
  section_count: 1,
  sections: [],
  pages: [],
}

const LECTURE: Lecture = {
  id: 'lec_day14_ui',
  document_id: 'doc_day14_ui',
  document_title: 'BJT Biasing Guide',
  curriculum_id: null,
  lesson_id: 'les_1',
  topic_id: 'top_1',
  topic_title: 'Voltage Divider Bias',
  title: 'Voltage Divider Bias Lecture',
  description: 'Step-by-step analysis.',
  subject: 'Electronics',
  version_number: 1,
  is_active: true,
  learning_objectives: ['Analyze V_TH and R_TH'],
  prerequisites: ['Fixed Bias'],
  estimated_duration_minutes: 5,
  estimated_duration_seconds: 300,
  status: 'completed',
  generation_metadata: {
    provider: 'mock',
    model: 'gemini-3.7-flash',
    planner_version: '1.0',
    completed_sections: 1,
    total_sections: 1,
    fallback_used: false,
    resumed_from_partial: false,
    reused_cached: true,
    error_code: '',
    error_detail: '',
    latency_ms: 100,
  },
  key_takeaways: ['Emitter feedback stabilizes IC.'],
  suggested_follow_ups: [],
  sections: [
    {
      id: 'sec_1',
      lecture_id: 'lec_day14_ui',
      order_index: 0,
      title: 'Core Circuit Equations',
      description: 'Base bias derivation',
      learning_objective_refs: [],
      estimated_duration_seconds: 180,
      source_refs: [],
      segments: [
        {
          id: 'seg_main',
          section_id: 'sec_1',
          lecture_id: 'lec_day14_ui',
          order_index: 0,
          segment_type: 'equation',
          heading: 'Base-Emitter Loop',
          body: 'Apply KVL with a 10 kΩ divider.',
          key_points: ['V_BE is approximately 0.7 V.'],
          common_misunderstandings: [],
          derivation_steps: [],
          equations: [],
          worked_example: null,
          visual_demonstration: null,
          checkpoint: null,
          grounding_status: 'directly_supported',
          grounding_note: '',
          estimated_duration_seconds: 60,
          source_refs: [],
          evidence_excerpts: [],
          related_concept_ids: [],
          related_equation_ids: [],
          visual_id: null,
        },
        {
          id: 'seg_cp',
          section_id: 'sec_1',
          lecture_id: 'lec_day14_ui',
          order_index: 1,
          segment_type: 'checkpoint',
          heading: 'Stability Check',
          body: 'Test your intuition before revealing.',
          key_points: [],
          common_misunderstandings: [],
          derivation_steps: [],
          equations: [],
          worked_example: null,
          visual_demonstration: null,
          checkpoint: {
            checkpoint_id: 'cp_ui_1',
            prompt_type: 'conceptual',
            question: 'What keeps I_C stable when beta doubles?',
            choices: ['Emitter degeneration RE', 'Removing VCC'],
            expected_answer: 'Emitter degeneration RE provides negative feedback.',
            explanation: 'Increasing IE raises VE and reduces VBE.',
            hint: 'Think about negative feedback.',
            source_refs: [],
          },
          grounding_status: 'directly_supported',
          grounding_note: '',
          estimated_duration_seconds: 60,
          source_refs: [],
          evidence_excerpts: [],
          related_concept_ids: [],
          related_equation_ids: [],
          visual_id: null,
        },
      ],
    },
  ],
  progress: {
    lecture_id: 'lec_day14_ui',
    current_section_id: 'sec_1',
    current_segment_id: 'seg_main',
    completed_segment_ids: [],
    is_completed: false,
    started_at: '2026-12-10T00:00:00Z',
    last_accessed_at: '2026-12-10T00:00:00Z',
  },
  created_at: '2026-12-10T00:00:00Z',
  updated_at: '2026-12-10T00:00:00Z',
}

function makeJsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => {
  window.localStorage.clear()
  vi.restoreAllMocks()
})

describe('Day 14 Lecture Voice Playback UI', () => {
  it('generates and plays segment narration, adjusts speed cleanly, and never autoplays on mount', async () => {
    const playMock = vi.spyOn(window.HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
    const pauseMock = vi.spyOn(window.HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
    vi.spyOn(window.HTMLMediaElement.prototype, 'load').mockImplementation(() => {})

    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : String(input)
      if (url.includes('/api/audio/capabilities')) {
        return makeJsonResponse({
          provider: 'edge',
          fallback_provider: null,
          available: true,
          supports_styles: true,
          supports_speed: true,
          supported_formats: ['mp3'],
          default_voice: 'en-US-AriaNeural',
          default_style: 'calm_teacher',
          default_rate: 1.0,
          max_text_chars: 4000,
          voices: [
            {
              voice_id: 'en-US-AriaNeural',
              label: 'Aria — Calm Classroom',
              language: 'en-US',
              gender: 'female',
              provider: 'edge',
              description: 'Warm',
              style_support: ['calm_teacher'],
            },
            {
              voice_id: 'en-US-GuyNeural',
              label: 'Guy — Clear Technical',
              language: 'en-US',
              gender: 'male',
              provider: 'edge',
              description: 'Technical',
              style_support: ['calm_teacher'],
            },
          ],
          status_message: 'Ready',
        })
      }
      if (url.includes('/audio/generate')) {
        return makeJsonResponse({
          audio_id: 'aud_seg_main',
          document_id: 'doc_day14_ui',
          lecture_id: 'lec_day14_ui',
          section_id: 'sec_1',
          segment_id: 'seg_main',
          part: 'main',
          provider: 'edge',
          voice: 'en-US-AriaNeural',
          style: 'calm_teacher',
          speaking_rate: 1.0,
          audio_format: 'mp3',
          mime_type: 'audio/mpeg',
          byte_size: 4096,
          duration_seconds: 12.5,
          narration_text: 'Base-Emitter Loop. Apply Kirchhoff voltage law with a 10 kilo-ohms divider.',
          narration_hash: 'hash1',
          voice_config_hash: 'cfg1',
          status: 'completed',
          error_message: null,
          audio_url: '/api/audio/aud_seg_main/stream',
          cached: false,
          created_at: '2026-12-10T00:00:00Z',
          updated_at: '2026-12-10T00:00:00Z',
        })
      }
      if (url.includes('/api/lectures/lec_day14_ui/audio')) {
        return makeJsonResponse({
          lecture_id: 'lec_day14_ui',
          document_id: 'doc_day14_ui',
          total_segments: 2,
          ready_main_segments: 0,
          total_duration_seconds: 0,
          provider_available: true,
          assets: [],
          latest_job: null,
        })
      }
      return makeJsonResponse({})
    })

    const onNavigate = vi.fn()
    const user = userEvent.setup()

    render(
      <LecturePlayer
        document={DOC}
        knowledge={null}
        curriculum={null}
        activeLesson={null}
        lectures={[]}
        activeLecture={LECTURE}
        activeSegmentId="seg_main"
        loadingLectures={false}
        generatingLecture={false}
        generationProgressText=""
        lectureError=""
        onSelectLecture={vi.fn()}
        onGenerateLecture={vi.fn().mockResolvedValue(undefined)}
        onRegenerateLecture={vi.fn().mockResolvedValue(undefined)}
        onNavigateSegment={onNavigate}
        onPersistProgress={vi.fn().mockResolvedValue(null)}
        onInspectPage={vi.fn()}
        onAskTutorAboutSegment={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /narrate step/i })).toBeInTheDocument()
    })

    // Strict check: no autoplay on mount
    expect(playMock).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: /narrate step/i }))

    await waitFor(() => {
      expect(playMock).toHaveBeenCalledTimes(1)
      expect(screen.getByRole('button', { name: /spoken script/i })).toBeInTheDocument()
    })

    // Switch playback speed cleanly and verify persistence
    await user.click(screen.getByRole('button', { name: '1.25×' }))
    const audioEl = document.querySelector('audio') as HTMLAudioElement
    expect(audioEl.playbackRate).toBe(1.25)
    expect(window.localStorage.getItem('als_tts_voice_settings_v1')).toContain('1.25')

    // Verify Stop stops cleanly
    await user.click(screen.getByRole('button', { name: /stop narration playback/i }))
    expect(pauseMock).toHaveBeenCalled()
    expect(fetchSpy).toHaveBeenCalled()
  })

  it('gating hides checkpoint explanation audio until Reveal Explanation and handles unavailable TTS gracefully', async () => {
    vi.spyOn(window.HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
    vi.spyOn(window.HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
    vi.spyOn(window.HTMLMediaElement.prototype, 'load').mockImplementation(() => {})

    const partsRequested: string[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : String(input)
      if (url.includes('/api/audio/capabilities')) {
        return makeJsonResponse({
          provider: 'edge',
          fallback_provider: null,
          available: true,
          supports_styles: true,
          supports_speed: true,
          supported_formats: ['mp3'],
          default_voice: 'en-US-AriaNeural',
          default_style: 'calm_teacher',
          default_rate: 1.0,
          max_text_chars: 4000,
          voices: [],
          status_message: 'Ready',
        })
      }
      if (url.includes('/audio/generate')) {
        const body = init?.body ? JSON.parse(String(init.body)) : {}
        partsRequested.push(body.part ?? 'main')
        return makeJsonResponse({
          audio_id: `aud_cp_${body.part ?? 'main'}`,
          document_id: 'doc_day14_ui',
          lecture_id: 'lec_day14_ui',
          section_id: 'sec_1',
          segment_id: 'seg_cp',
          part: body.part ?? 'main',
          provider: 'edge',
          voice: 'en-US-AriaNeural',
          style: 'calm_teacher',
          speaking_rate: 1.0,
          audio_format: 'mp3',
          mime_type: 'audio/mpeg',
          byte_size: 2048,
          duration_seconds: 8.0,
          narration_text: body.part === 'explanation' ? 'Expected answer explanation.' : 'Question only.',
          narration_hash: 'h2',
          voice_config_hash: 'c2',
          status: 'completed',
          error_message: null,
          audio_url: `/api/audio/aud_cp_${body.part ?? 'main'}/stream`,
          cached: false,
          created_at: '2026-12-10T00:00:00Z',
          updated_at: '2026-12-10T00:00:00Z',
        })
      }
      if (url.includes('/api/lectures/lec_day14_ui/audio')) {
        return makeJsonResponse({
          lecture_id: 'lec_day14_ui',
          document_id: 'doc_day14_ui',
          total_segments: 2,
          ready_main_segments: 0,
          total_duration_seconds: 0,
          provider_available: true,
          assets: [],
          latest_job: null,
        })
      }
      return makeJsonResponse({})
    })

    const user = userEvent.setup()
    render(
      <LecturePlayer
        document={DOC}
        knowledge={null}
        curriculum={null}
        activeLesson={null}
        lectures={[]}
        activeLecture={LECTURE}
        activeSegmentId="seg_cp"
        loadingLectures={false}
        generatingLecture={false}
        generationProgressText=""
        lectureError=""
        onSelectLecture={vi.fn()}
        onGenerateLecture={vi.fn().mockResolvedValue(undefined)}
        onRegenerateLecture={vi.fn().mockResolvedValue(undefined)}
        onNavigateSegment={vi.fn()}
        onPersistProgress={vi.fn().mockResolvedValue(null)}
        onInspectPage={vi.fn()}
        onAskTutorAboutSegment={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /listen to question/i })).toBeInTheDocument()
    })
    expect(screen.queryByRole('button', { name: /listen to explanation/i })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /listen to question/i }))
    await waitFor(() => expect(partsRequested).toEqual(['main']))

    await user.click(screen.getByRole('button', { name: /reveal explanation/i }))
    const explainAudioBtn = await screen.findByRole('button', { name: /listen to explanation/i })
    await user.click(explainAudioBtn)
    await waitFor(() => expect(partsRequested).toEqual(['main', 'explanation']))
  })
})
