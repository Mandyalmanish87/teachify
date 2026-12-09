import type {
  Equation,
  Example,
  KeyConcept,
  LessonTopic,
  QuizQuestion,
  SourceReference,
  VisualSuggestion,
} from '../../types/lesson'
import type { WhiteboardEvent, WhiteboardFrameScene, WhiteboardSceneSequence } from '../../types/whiteboard'

export type BoardFrame =
  | {
      id: string
      kind: 'overview'
      stepLabel: string
      title: string
      topic: LessonTopic
      sourceRefs: SourceReference[]
      sceneFrame?: WhiteboardFrameScene
    }
  | {
      id: string
      kind: 'concept'
      stepLabel: string
      title: string
      concept: KeyConcept
      sourceRefs: SourceReference[]
      sceneFrame?: WhiteboardFrameScene
    }
  | {
      id: string
      kind: 'equation'
      stepLabel: string
      title: string
      equation: Equation
      sourceRefs: SourceReference[]
      sceneFrame?: WhiteboardFrameScene
    }
  | {
      id: string
      kind: 'example'
      stepLabel: string
      title: string
      example: Example
      sourceRefs: SourceReference[]
      sceneFrame?: WhiteboardFrameScene
    }
  | {
      id: string
      kind: 'visual'
      stepLabel: string
      title: string
      visual: VisualSuggestion
      sourceRefs: SourceReference[]
      sceneFrame?: WhiteboardFrameScene
    }
  | {
      id: string
      kind: 'checkpoint'
      stepLabel: string
      title: string
      question: QuizQuestion
      sourceRefs: SourceReference[]
      sceneFrame?: WhiteboardFrameScene
    }
  | {
      id: string
      kind: 'scene'
      stepLabel: string
      title: string
      explanation: string
      sourceRefs: SourceReference[]
      sceneFrame: WhiteboardFrameScene
    }

function cleanObjId(prefix: string, idx: number): string {
  return `${prefix}_${idx + 1}`
}

/**
 * Derive clean fallback visual SVG scene frames directly from any LessonTopic
 * when backend progressive schematic scenes are absent (e.g. legacy tests or initial render).
 */
export function buildTopicVisualFrames(topic: LessonTopic): WhiteboardFrameScene[] {
  const frames: WhiteboardFrameScene[] = [
    {
      id: 'local_wb_1',
      step_number: 1,
      title: topic.title,
      explanation: topic.summary,
      duration_ms: 3500,
      equation_refs: [],
      evidence_refs: topic.source_refs,
      checkpoint: null,
      events: [
        {
          event_type: 'show_label',
          object: {
            id: 'local_hdr',
            type: 'text',
            x: 40,
            y: 44,
            width: 680,
            text: `Visual Overview · ${topic.title}`.slice(0, 120),
            font_size: 16,
            color: 'ink',
            z_index: 5,
          },
        },
        {
          event_type: 'add_object',
          object: {
            id: 'local_root_box',
            type: 'rect',
            x: 40,
            y: 72,
            width: 300,
            height: 92,
            rx: 8,
            fill: 'sage',
            stroke: 'pine',
            label: topic.summary.slice(0, 110) || topic.title,
            z_index: 3,
          },
        },
      ],
    },
  ]

  let step = 2
  topic.key_concepts.forEach((c, idx) => {
    const cid = cleanObjId('local_c', idx)
    const aid = cleanObjId('local_arr_c', idx)
    const yPos = 72 + (idx % 3) * 112
    const events: WhiteboardEvent[] = [
      {
        event_type: 'add_object',
        object: {
          id: cid,
          type: 'rect',
          x: 420,
          y: yPos,
          width: 330,
          height: 88,
          rx: 8,
          fill: 'paper',
          stroke: 'terracotta',
          label: `Key Idea · ${c.term}`.slice(0, 115),
          z_index: 4,
        },
      },
      {
        event_type: 'draw_connection',
        object: {
          id: aid,
          type: 'arrow',
          x1: 340,
          y1: 118,
          x2: 420,
          y2: yPos + 44,
          stroke: 'terracotta',
          label: 'concept',
          z_index: 6,
        },
      },
    ]
    frames.push({
      id: `local_wb_${step}`,
      step_number: step,
      title: c.term,
      explanation: c.source_definition,
      duration_ms: 4000,
      equation_refs: [],
      evidence_refs: c.source_refs,
      checkpoint: null,
      events,
    })
    step += 1
  })

  topic.equations.forEach((eq, idx) => {
    const eqId = cleanObjId('local_eq', idx)
    const yPos = 190 + (idx % 3) * 76
    frames.push({
      id: `local_wb_${step}`,
      step_number: step,
      title: eq.label,
      explanation: eq.meaning,
      duration_ms: 4500,
      equation_refs: [eqId],
      evidence_refs: eq.source_refs,
      checkpoint: null,
      events: [
        {
          event_type: 'reveal_equation',
          object: {
            id: eqId,
            type: 'equation',
            x: 40,
            y: yPos,
            width: 340,
            height: 66,
            label: `Formula · ${eq.label}`.slice(0, 100),
            latex: eq.latex.slice(0, 320),
            description: eq.meaning.slice(0, 200),
            color: 'pine',
            z_index: 6,
          },
        },
      ],
    })
    step += 1
  })

  topic.visual_suggestions.forEach((v, idx) => {
    const annId = cleanObjId('local_vis', idx)
    frames.push({
      id: `local_wb_${step}`,
      step_number: step,
      title: v.title,
      explanation: v.description,
      duration_ms: 4000,
      equation_refs: [],
      evidence_refs: v.source_refs,
      checkpoint: null,
      events: [
        {
          event_type: 'show_label',
          object: {
            id: annId,
            type: 'annotation',
            x: 420,
            y: 350,
            text: `${v.title}: ${v.description}`.slice(0, 220),
            z_index: 7,
          },
        },
      ],
    })
    step += 1
  })

  topic.examples.forEach((ex, idx) => {
    const exId = cleanObjId('local_ex', idx)
    frames.push({
      id: `local_wb_${step}`,
      step_number: step,
      title: ex.title,
      explanation: ex.walkthrough,
      duration_ms: 4200,
      equation_refs: [],
      evidence_refs: ex.source_refs,
      checkpoint: null,
      events: [
        {
          event_type: 'show_label',
          object: {
            id: exId,
            type: 'label',
            x: 200,
            y: 416,
            text: `Example: ${ex.title}`.slice(0, 100),
            tone: 'amber',
            z_index: 7,
          },
        },
      ],
    })
    step += 1
  })

  topic.quiz_questions.forEach((q, idx) => {
    const hlId = cleanObjId('local_hl', idx)
    frames.push({
      id: `local_wb_${step}`,
      step_number: step,
      title: `Checkpoint ${idx + 1}`,
      explanation: q.prompt,
      duration_ms: 4500,
      equation_refs: [],
      evidence_refs: q.source_refs,
      checkpoint: {
        id: cleanObjId('local_cp', idx),
        prompt: q.prompt.slice(0, 300),
        expected_answer: q.expected_answer.slice(0, 300),
        hint: q.hint.slice(0, 220),
      },
      events: [
        {
          event_type: 'highlight_object',
          target_id: 'local_root_box',
          object: {
            id: hlId,
            type: 'highlight',
            target_id: 'local_root_box',
            x: 32,
            y: 64,
            width: 316,
            height: 108,
            tone: 'amber',
            pulse: true,
            z_index: 8,
          },
        },
      ],
    })
    step += 1
  })

  return frames
}

export function buildBoardFrames(
  topic: LessonTopic,
  backendScene?: WhiteboardSceneSequence | null,
): BoardFrame[] {
  if (backendScene && backendScene.frames.length > 0) {
    return backendScene.frames.map((sf) => ({
      id: sf.id,
      kind: 'scene',
      stepLabel: `Visual Step ${sf.step_number}`,
      title: sf.title,
      explanation: sf.explanation,
      sourceRefs: sf.evidence_refs,
      sceneFrame: sf,
    }))
  }

  const localSceneFrames = buildTopicVisualFrames(topic)
  let sceneCursor = 0

  const frames: BoardFrame[] = [
    {
      id: `${topic.id}:overview`,
      kind: 'overview',
      stepLabel: 'Topic Foundation',
      title: topic.title,
      topic,
      sourceRefs: topic.source_refs,
      sceneFrame: localSceneFrames[sceneCursor++],
    },
  ]

  topic.key_concepts.forEach((concept, idx) => {
    frames.push({
      id: `${topic.id}:concept:${idx}`,
      kind: 'concept',
      stepLabel: 'Core Concept',
      title: concept.term,
      concept,
      sourceRefs: concept.source_refs,
      sceneFrame: localSceneFrames[sceneCursor++],
    })
  })

  topic.equations.forEach((equation, idx) => {
    frames.push({
      id: `${topic.id}:eq:${idx}`,
      kind: 'equation',
      stepLabel: 'Equation & Relationship',
      title: equation.label,
      equation,
      sourceRefs: equation.source_refs,
      sceneFrame: localSceneFrames[sceneCursor++],
    })
  })

  topic.visual_suggestions.forEach((visual, idx) => {
    frames.push({
      id: `${topic.id}:visual:${idx}`,
      kind: 'visual',
      stepLabel: `${visual.visual_type.replace(/_/g, ' ')} blueprint`,
      title: visual.title,
      visual,
      sourceRefs: visual.source_refs,
      sceneFrame: localSceneFrames[sceneCursor++],
    })
  })

  topic.examples.forEach((example, idx) => {
    frames.push({
      id: `${topic.id}:example:${idx}`,
      kind: 'example',
      stepLabel: example.is_supplementary_ai_example
        ? 'Illustrative Example (AI)'
        : 'Worked Example (PDF)',
      title: example.title,
      example,
      sourceRefs: example.source_refs,
      sceneFrame: localSceneFrames[sceneCursor++],
    })
  })

  topic.quiz_questions.forEach((question, idx) => {
    frames.push({
      id: `${topic.id}:checkpoint:${idx}`,
      kind: 'checkpoint',
      stepLabel: 'Check Understanding',
      title: `Checkpoint ${idx + 1}`,
      question,
      sourceRefs: question.source_refs,
      sceneFrame: localSceneFrames[sceneCursor++],
    })
  })

  return frames
}
