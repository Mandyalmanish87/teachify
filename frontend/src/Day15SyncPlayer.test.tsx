import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { LecturePlayer } from './components/Lecture/LecturePlayer'
import { projectTimelineState } from './components/Lecture/timelineSyncReducer'
import type { DocumentDetail } from './types/document'
import type { Lecture, LectureSegment } from './types/lecture'
import type { TeachingTimeline } from './types/timeline'

const DOC: DocumentDetail = {
  document_id: 'doc_day15_ui',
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
    title: 'BJT Divider Guide',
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

const SEG_MAIN: LectureSegment = {
  id: 'seg_15_main',
  section_id: 'sec_15',
  lecture_id: 'lec_15',
  order_index: 0,
  segment_type: 'derivation',
  heading: 'Thévenin Circuit & Equation',
  body: 'Inspect the divider topology first.',
  key_points: ['Emitter resistor stabilizes Q-point'],
  common_misunderstandings: [],
  derivation_steps: [
    {
      step_number: 1,
      title: 'Compute VTH',
      latex: 'V_{TH} = V_{CC} \\frac{R_2}{R_1 + R_2}',
      explanation: 'Open-circuit divider output.',
      transformation_or_assumption: 'Open base',
      source_refs: [],
    },
  ],
  equations: [
    {
      equation_id: 'eq_15_vth',
      number: '1',
      label: 'Thévenin Base Voltage',
      latex: 'V_{TH} = V_{CC} \\frac{R_2}{R_1 + R_2}',
      assumptions: [],
      variables: [],
      interpretation: 'Base bias source',
      source_refs: [],
    },
  ],
  worked_example: null,
  visual_demonstration: {
    visual_id: 'vis_15_circ',
    visual_type: 'circuit_diagram',
    title: 'Divider Schematic',
    what_to_observe: 'Focus on R1 and Q1',
    key_points: ['R1 divides VCC down to base node'],
    whiteboard_scene_id: null,
    visual_spec: {
      id: 'vis_15_circ',
      visual_type: 'circuit_diagram',
      title: 'Divider Schematic',
      description: 'Schematic',
      grounding_mode: 'source_derived',
      accessible_description: 'Schematic',
      source_refs: [],
      payload: {
        kind: 'circuit_diagram',
        nodes: [
          { id: 'n1', x: 160, y: 60, label: 'VCC' },
          { id: 'n2', x: 260, y: 200, label: 'B' },
          { id: 'n3', x: 360, y: 300, label: 'E' },
        ],
        components: [
          {
            id: 'c_r1',
            component_type: 'resistor',
            label: 'R1',
            value: '39k',
            from_node_id: 'n1',
            to_node_id: 'n2',
            orientation: 'vertical',
          },
          {
            id: 'c_q1',
            component_type: 'npn_bjt',
            label: 'Q1',
            value: '',
            from_node_id: 'n1',
            to_node_id: 'n3',
            control_node_id: 'n2',
            orientation: 'vertical',
          },
        ],
        wires: [],
        voltage_markers: [],
        is_conceptual_schematic: true,
      },
    },
    source_refs: [],
  },
  checkpoint: null,
  grounding_status: 'directly_supported',
  grounding_note: '',
  estimated_duration_seconds: 30,
  source_refs: [],
  evidence_excerpts: [],
  related_concept_ids: [],
  related_equation_ids: ['eq_15_vth'],
  visual_id: 'vis_15_circ',
}

const SEG_CP: LectureSegment = {
  id: 'seg_15_cp',
  section_id: 'sec_15',
  lecture_id: 'lec_15',
  order_index: 1,
  segment_type: 'checkpoint',
  heading: 'Bias Stability Checkpoint',
  body: 'Pause and reflect on the circuit.',
  key_points: [],
  common_misunderstandings: [],
  derivation_steps: [],
  equations: [],
  worked_example: null,
  visual_demonstration: null,
  checkpoint: {
    checkpoint_id: 'cp_15',
    prompt_type: 'conceptual',
    question: 'What happens to IC when RE rises?',
    choices: ['IC decreases', 'IC explodes'],
    expected_answer: 'IC stabilizes and decreases gently.',
    explanation: 'Higher RE raises emitter voltage drop.',
    hint: 'Check VBE.',
    source_refs: [],
  },
  grounding_status: 'directly_supported',
  grounding_note: '',
  estimated_duration_seconds: 20,
  source_refs: [],
  evidence_excerpts: [],
  related_concept_ids: [],
  related_equation_ids: [],
  visual_id: null,
}

const LECTURE: Lecture = {
  id: 'lec_15',
  document_id: 'doc_day15_ui',
  document_title: 'BJT Divider Guide',
  curriculum_id: null,
  lesson_id: 'les_1',
  topic_id: 'top_1',
  topic_title: 'Divider Bias',
  title: 'Synchronized BJT Lecture',
  description: 'Audio + Board sync test',
  subject: 'Electronics',
  version_number: 1,
  is_active: true,
  learning_objectives: [],
  prerequisites: [],
  estimated_duration_minutes: 3,
  estimated_duration_seconds: 180,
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
    latency_ms: 80,
  },
  key_takeaways: [],
  suggested_follow_ups: [],
  sections: [
    {
      id: 'sec_15',
      lecture_id: 'lec_15',
      order_index: 0,
      title: 'Divider Fundamentals',
      description: 'Core analysis',
      learning_objective_refs: [],
      estimated_duration_seconds: 180,
      source_refs: [],
      segments: [SEG_MAIN, SEG_CP],
    },
  ],
  progress: null,
  created_at: '2026-12-10T00:00:00Z',
  updated_at: '2026-12-10T00:00:00Z',
}

const TL_MAIN: TeachingTimeline = {
  timeline_id: 'tl_15_main',
  lecture_id: 'lec_15',
  segment_id: 'seg_15_main',
  audio_asset_id: 'aud_15_main',
  duration_ms: 10000,
  timeline_version: '1.0',
  synchronization_status: 'synced',
  alignment_method: 'provider_sentence_boundary',
  alignment_confidence: 'high',
  alignment_note: 'Sentence boundary synced',
  source_signature: 'sig123456',
  cached: true,
  created_at: '2026-12-10T00:00:00Z',
  updated_at: '2026-12-10T00:00:00Z',
  ordered_cues: [
    {
      cue_id: 'cue_0',
      segment_id: 'seg_15_main',
      sequence_number: 0,
      start_ms: 0,
      end_ms: 2500,
      cue_type: 'narration',
      content_ref: { target_kind: 'paragraph', target_index: 0, component_ids: [] },
      narration_text: 'Inspect the divider topology first.',
    },
    {
      cue_id: 'cue_1',
      segment_id: 'seg_15_main',
      sequence_number: 1,
      start_ms: 2500,
      end_ms: 5500,
      cue_type: 'show_equation',
      content_ref: {
        target_kind: 'equation',
        target_id: 'eq_15_vth',
        target_index: 0,
        component_ids: [],
      },
      narration_text: 'Thévenin Base Voltage equation revealed.',
    },
    {
      cue_id: 'cue_2',
      segment_id: 'seg_15_main',
      sequence_number: 2,
      start_ms: 3000,
      end_ms: 5500,
      cue_type: 'highlight_equation',
      content_ref: {
        target_kind: 'equation',
        target_id: 'eq_15_vth',
        target_index: 0,
        component_ids: [],
      },
    },
    {
      cue_id: 'cue_3',
      segment_id: 'seg_15_main',
      sequence_number: 3,
      start_ms: 5500,
      end_ms: 10000,
      cue_type: 'show_visual',
      content_ref: {
        target_kind: 'visual',
        target_id: 'vis_15_circ',
        visual_id: 'vis_15_circ',
        component_ids: [],
      },
      narration_text: 'Inspect R1 and Q1 on the board.',
    },
    {
      cue_id: 'cue_4',
      segment_id: 'seg_15_main',
      sequence_number: 4,
      start_ms: 6000,
      end_ms: 9000,
      cue_type: 'focus_component',
      content_ref: {
        target_kind: 'visual_component',
        target_id: 'c_r1',
        visual_id: 'vis_15_circ',
        component_ids: ['c_r1'],
        annotation_text: 'Focus on resistor R1',
      },
    },
  ],
}

const TL_CP: TeachingTimeline = {
  timeline_id: 'tl_15_cp',
  lecture_id: 'lec_15',
  segment_id: 'seg_15_cp',
  audio_asset_id: 'aud_15_cp',
  duration_ms: 5000,
  timeline_version: '1.0',
  synchronization_status: 'synced',
  alignment_method: 'provider_sentence_boundary',
  alignment_confidence: 'high',
  alignment_note: 'Checkpoint pause sync',
  source_signature: 'sigcp123',
  cached: true,
  created_at: '2026-12-10T00:00:00Z',
  updated_at: '2026-12-10T00:00:00Z',
  ordered_cues: [
    {
      cue_id: 'cp_cue_0',
      segment_id: 'seg_15_cp',
      sequence_number: 0,
      start_ms: 0,
      end_ms: 4200,
      cue_type: 'narration',
      content_ref: { target_kind: 'checkpoint', target_id: 'cp_15', component_ids: [] },
      narration_text: 'What happens to IC when RE rises?',
    },
    {
      cue_id: 'cp_cue_1',
      segment_id: 'seg_15_cp',
      sequence_number: 1,
      start_ms: 4200,
      end_ms: 5000,
      cue_type: 'checkpoint_pause',
      content_ref: { target_kind: 'checkpoint', target_id: 'cp_15', component_ids: [] },
    },
  ],
}

function jsonResp(data: unknown): Response {
  return new Response(JSON.stringify(data), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => {
  window.localStorage.clear()
  vi.restoreAllMocks()
})

describe('Day 15 Audio & Whiteboard Synchronization', () => {
  it('reconstructs deterministic state across forward/backward seeks and switches cleanly with Manual mode', () => {
    const atStart = projectTimelineState(TL_MAIN, SEG_MAIN, 200, 'synchronized')
    expect(atStart.revealedEquationIndices.size).toBe(0)
    expect(atStart.visualRevealed).toBe(false)

    const atMid = projectTimelineState(TL_MAIN, SEG_MAIN, 3500, 'synchronized')
    expect(atMid.revealedEquationIndices.has(0)).toBe(true)
    expect(atMid.highlightedEquationIndices.has(0)).toBe(true)
    expect(atMid.visualRevealed).toBe(false)

    const atVisual = projectTimelineState(TL_MAIN, SEG_MAIN, 7000, 'synchronized')
    expect(atVisual.visualRevealed).toBe(true)
    expect(atVisual.highlightedComponentIds).toEqual(['c_r1'])
    expect(atVisual.revealedEquationIndices.has(0)).toBe(true)

    // Seeking backward cleanly restores initial state
    const rewound = projectTimelineState(TL_MAIN, SEG_MAIN, 100, 'synchronized')
    expect(rewound.visualRevealed).toBe(false)
    expect(rewound.highlightedComponentIds).toEqual([])

    // Manual mode makes all elements immediately visible
    const manual = projectTimelineState(TL_MAIN, SEG_MAIN, 100, 'manual')
    expect(manual.isSynchronized).toBe(false)
    expect(manual.visualRevealed).toBe(true)
    expect(manual.revealedEquationIndices.has(0)).toBe(true)
  })

  it('drives LecturePlayer highlights from <audio> playback clock, supports mode toggle, and pauses at checkpoint_pause', async () => {
    vi.spyOn(window.HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
    const pauseSpy = vi.spyOn(window.HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
    vi.spyOn(window.HTMLMediaElement.prototype, 'load').mockImplementation(() => {})

    const patchPayloads: Array<Record<string, unknown>> = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : String(input)
      if (url.includes('/api/audio/capabilities')) {
        return jsonResp({
          provider: 'edge',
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
      if (url.includes('/api/lectures/lec_15/audio')) {
        return jsonResp({
          lecture_id: 'lec_15',
          document_id: 'doc_day15_ui',
          total_segments: 2,
          ready_main_segments: 2,
          total_duration_seconds: 15,
          provider_available: true,
          assets: [
            {
              audio_id: 'aud_15_main',
              document_id: 'doc_day15_ui',
              lecture_id: 'lec_15',
              section_id: 'sec_15',
              segment_id: 'seg_15_main',
              part: 'main',
              provider: 'edge',
              voice: 'en-US-AriaNeural',
              style: 'calm_teacher',
              speaking_rate: 1.0,
              audio_format: 'mp3',
              mime_type: 'audio/mpeg',
              byte_size: 4096,
              duration_seconds: 10,
              narration_text: 'Main narration',
              narration_hash: 'h1',
              voice_config_hash: 'v1',
              status: 'completed',
              audio_url: '/api/audio/aud_15_main/stream',
              cached: true,
              boundaries: [],
              created_at: '',
              updated_at: '',
            },
          ],
          latest_job: null,
        })
      }
      if (url.includes('/api/lectures/lec_15/timeline')) {
        return jsonResp({
          lecture_id: 'lec_15',
          document_id: 'doc_day15_ui',
          timelines: [TL_MAIN, TL_CP],
          sync_progress: {
            lecture_id: 'lec_15',
            current_segment_id: 'seg_15_main',
            playback_position_ms: 0,
            active_cue_id: null,
            completed_segment_ids: [],
            sync_mode: 'synchronized',
            updated_at: '',
          },
        })
      }
      if (url.includes('/sync-progress')) {
        const body = init?.body ? JSON.parse(String(init.body)) : {}
        patchPayloads.push(body)
        return jsonResp({
          lecture_id: 'lec_15',
          current_segment_id: body.current_segment_id ?? 'seg_15_main',
          playback_position_ms: body.playback_position_ms ?? 0,
          active_cue_id: body.active_cue_id ?? null,
          completed_segment_ids: [],
          sync_mode: body.sync_mode ?? 'synchronized',
          updated_at: '',
        })
      }
      return jsonResp({})
    })

    const user = userEvent.setup()
    let activeSeg = 'seg_15_main'
    const { rerender } = render(
      <LecturePlayer
        document={DOC}
        knowledge={null}
        curriculum={null}
        activeLesson={null}
        lectures={[]}
        activeLecture={LECTURE}
        activeSegmentId={activeSeg}
        loadingLectures={false}
        generatingLecture={false}
        generationProgressText=""
        lectureError=""
        onSelectLecture={vi.fn()}
        onGenerateLecture={vi.fn().mockResolvedValue(undefined)}
        onRegenerateLecture={vi.fn().mockResolvedValue(undefined)}
        onNavigateSegment={(_s, seg) => {
          activeSeg = seg
        }}
        onPersistProgress={vi.fn().mockResolvedValue(null)}
        onInspectPage={vi.fn()}
        onAskTutorAboutSegment={vi.fn()}
      />,
    )

    // Initially at t=0 in Synchronized mode: equation/visual hidden until cue time arrives
    await waitFor(() => {
      expect(screen.getByText(/Provider Boundary Sync/i)).toBeInTheDocument()
    })
    expect(screen.queryByText(/Divider Schematic/i)).not.toBeInTheDocument()

    // Drive audio element currentTime = 7.0s -> equation & visual component c_r1 revealed!
    const audioEl = document.querySelector('audio') as HTMLAudioElement
    Object.defineProperty(audioEl, 'duration', { value: 10, configurable: true })
    Object.defineProperty(audioEl, 'currentTime', { value: 7.0, writable: true, configurable: true })
    fireEvent.timeUpdate(audioEl)

    await waitFor(() => {
      expect(screen.getByText(/Divider Schematic/i)).toBeInTheDocument()
      expect(document.querySelector('[data-circuit-component="c_r1"]')).toBeInTheDocument()
    })

    // Seek backwards to 0.2s -> restores initial hidden state cleanly
    audioEl.currentTime = 0.2
    fireEvent.seeked(audioEl)
    await waitFor(() => {
      expect(screen.queryByText(/Divider Schematic/i)).not.toBeInTheDocument()
    })

    // Switch to Manual Classroom -> persists mode & reveals all immediately
    await user.click(screen.getByRole('button', { name: /Manual Classroom/i }))
    await waitFor(() => {
      expect(screen.getByText(/Divider Schematic/i)).toBeInTheDocument()
    })
    expect(patchPayloads.some((p) => p.sync_mode === 'manual')).toBe(true)

    // Switch back to Synchronized and open Checkpoint segment -> pause marker triggers safely without revealing answer
    await user.click(screen.getByRole('button', { name: /Synchronized Classroom/i }))
    rerender(
      <LecturePlayer
        document={DOC}
        knowledge={null}
        curriculum={null}
        activeLesson={null}
        lectures={[]}
        activeLecture={LECTURE}
        activeSegmentId="seg_15_cp"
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
    // Start checkpoint narration (part='main'), then advance playback time into checkpoint_pause cue -> triggers audio pause safely without revealing answer
    const narrateCpBtn = await screen.findByRole('button', { name: /Narrate Question/i })
    await user.click(narrateCpBtn)
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Pause Voice/i })).toBeInTheDocument()
    })
    Object.defineProperty(audioEl, 'currentTime', { value: 4.5, writable: true, configurable: true })
    fireEvent.timeUpdate(audioEl)
    await waitFor(() => {
      expect(screen.getByText(/Paused at Checkpoint:/i)).toBeInTheDocument()
      expect(pauseSpy).toHaveBeenCalled()
    })
    expect(screen.queryByText(/Expected Answer & Key Reasoning/i)).not.toBeInTheDocument()
  })
})
