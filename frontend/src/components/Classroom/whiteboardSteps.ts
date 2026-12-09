import type {
  Equation,
  Example,
  KeyConcept,
  LessonTopic,
  QuizQuestion,
  SourceReference,
  VisualSuggestion,
} from '../../types/lesson'

export type BoardFrame =
  | {
      id: string
      kind: 'overview'
      stepLabel: string
      title: string
      topic: LessonTopic
      sourceRefs: SourceReference[]
    }
  | {
      id: string
      kind: 'concept'
      stepLabel: string
      title: string
      concept: KeyConcept
      sourceRefs: SourceReference[]
    }
  | {
      id: string
      kind: 'equation'
      stepLabel: string
      title: string
      equation: Equation
      sourceRefs: SourceReference[]
    }
  | {
      id: string
      kind: 'example'
      stepLabel: string
      title: string
      example: Example
      sourceRefs: SourceReference[]
    }
  | {
      id: string
      kind: 'visual'
      stepLabel: string
      title: string
      visual: VisualSuggestion
      sourceRefs: SourceReference[]
    }
  | {
      id: string
      kind: 'checkpoint'
      stepLabel: string
      title: string
      question: QuizQuestion
      sourceRefs: SourceReference[]
    }

export function buildBoardFrames(topic: LessonTopic): BoardFrame[] {
  const frames: BoardFrame[] = [
    {
      id: `${topic.id}:overview`,
      kind: 'overview',
      stepLabel: 'Topic Foundation',
      title: topic.title,
      topic,
      sourceRefs: topic.source_refs,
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
    })
  })

  return frames
}
