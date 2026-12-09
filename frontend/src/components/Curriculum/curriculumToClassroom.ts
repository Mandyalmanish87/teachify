import type { DocumentDetail } from '../../types/document'
import type { Curriculum, CurriculumLesson } from '../../types/curriculum'
import type { DocumentKnowledgeResponse, KnowledgeTopic } from '../../types/knowledge'
import type {
  LessonDocumentType,
  LessonPlan,
  LessonTopic,
  SourceReference,
} from '../../types/lesson'

const VALID_DOC_TYPES = new Set<LessonDocumentType>([
  'textbook',
  'research_paper',
  'programming_guide',
  'presentation',
  'manual',
  'lecture_notes',
  'other',
])

function resolveDocType(raw?: string): LessonDocumentType {
  if (!raw) return 'textbook'
  const norm = raw.toLowerCase().replace(/\s+/g, '_') as LessonDocumentType
  return VALID_DOC_TYPES.has(norm) ? norm : 'textbook'
}

function toSourceRefs(
  documentId: string,
  pages: number[],
  fallbackPages: number[],
): SourceReference[] {
  const list = pages.length > 0 ? pages : fallbackPages
  const unique = Array.from(new Set(list)).sort((a, b) => a - b)
  return unique.map((pageNumber) => ({
    document_id: documentId,
    page_number: pageNumber,
    section_id: null,
    quote_snippet: '',
  }))
}

/**
 * Adapt a Day 7 CurriculumLesson + Day 6 DocumentKnowledgeResponse into a
 * rich Classroom LessonPlan so TeachingWhiteboard, TutorPanel, and PDF citation
 * jumps operate seamlessly on structured curriculum lessons.
 */
export function curriculumLessonToClassroomPlan(
  curriculum: Curriculum,
  curriculumLesson: CurriculumLesson,
  document: DocumentDetail,
  knowledge: DocumentKnowledgeResponse | null,
): LessonPlan {
  const topicMap = new Map<string, KnowledgeTopic>()
  if (knowledge) {
    for (const ch of knowledge.chapters) {
      for (const topic of ch.topics) {
        topicMap.set(topic.id, topic)
      }
    }
  }

  const resolvedTopics = curriculumLesson.topic_ids
    .map((id) => topicMap.get(id))
    .filter((t): t is KnowledgeTopic => Boolean(t))

  const fallbackPages = curriculumLesson.source_pages.length
    ? curriculumLesson.source_pages
    : [1]

  const whiteboardTopics: LessonTopic[] = resolvedTopics.length
    ? resolvedTopics.map((kTopic, idx) => {
        const topicCheckpoints = curriculumLesson.checkpoints.filter((cp) =>
          cp.topic_ids.includes(kTopic.id),
        )
        const checkpointsToUse =
          topicCheckpoints.length > 0
            ? topicCheckpoints
            : idx === resolvedTopics.length - 1
              ? curriculumLesson.checkpoints
              : []

        return {
          id: `${curriculumLesson.id}:topic:${kTopic.id}`,
          order_index: idx,
          title: kTopic.title,
          summary: kTopic.description,
          supplementary_guidance: curriculumLesson.detailed_description,
          subtopics: kTopic.key_concepts.map((c) => c.name),
          prerequisites: curriculumLesson.prerequisites.map((edge) => {
            const pTopic = topicMap.get(edge.prerequisite_topic_id)
            return pTopic ? pTopic.title : edge.prerequisite_topic_id
          }),
          estimated_minutes: Math.max(
            5,
            Math.round(curriculumLesson.estimated_minutes / resolvedTopics.length),
          ),
          teaching_strategy: {
            approach: curriculumLesson.teaching_strategy.approach,
            rationale: curriculumLesson.teaching_strategy.rationale,
            pacing_minutes: curriculumLesson.estimated_minutes,
            adaptation_notes: `Curriculum Lesson ${curriculumLesson.order_index + 1} (${curriculumLesson.difficulty})`,
          },
          learning_objectives: (kTopic.learning_objectives.length
            ? kTopic.learning_objectives
            : curriculumLesson.learning_objectives
          ).map((obj, oIdx) => ({
            id: `${curriculumLesson.id}:obj:${idx}:${oIdx}`,
            description: obj,
            bloom_level: 'understand',
            source_refs: toSourceRefs(
              document.document_id,
              kTopic.source_pages,
              fallbackPages,
            ),
          })),
          key_concepts: kTopic.key_concepts.map((c) => ({
            term: c.name,
            source_definition: c.definition,
            teacher_explanation: c.explanation,
            source_refs: toSourceRefs(document.document_id, c.source_pages, fallbackPages),
          })),
          equations: kTopic.equations.map((eq) => ({
            label: eq.name,
            latex: eq.latex,
            meaning:
              eq.variables.length > 0
                ? `${eq.description} (${eq.variables.map((v) => `${v.symbol}: ${v.name}${v.unit ? ` [${v.unit}]` : ''}`).join('; ')})`
                : eq.description,
            source_refs: toSourceRefs(document.document_id, eq.source_pages, fallbackPages),
          })),
          visual_suggestions: [],
          examples: kTopic.worked_examples.map((ex, eIdx) => ({
            title: `Worked Example ${eIdx + 1}`,
            walkthrough: ex,
            is_supplementary_ai_example: false,
            source_refs: toSourceRefs(
              document.document_id,
              kTopic.source_pages,
              fallbackPages,
            ),
          })),
          quiz_questions: (checkpointsToUse.length > 0
            ? checkpointsToUse
            : curriculumLesson.checkpoints
          ).map((cp) => ({
            id: cp.id,
            question_type: 'conceptual',
            prompt: cp.question,
            options: [],
            expected_answer: cp.expected_learning_outcome,
            hint: `Review ${kTopic.title} (p. ${kTopic.source_pages.join(', ')})`,
            explanation: cp.expected_learning_outcome,
            source_refs: toSourceRefs(
              document.document_id,
              kTopic.source_pages,
              fallbackPages,
            ),
          })),
          source_refs: toSourceRefs(
            document.document_id,
            kTopic.source_pages,
            fallbackPages,
          ),
        }
      })
    : [
        {
          id: `${curriculumLesson.id}:topic:0`,
          order_index: 0,
          title: curriculumLesson.title,
          summary: curriculumLesson.short_description,
          supplementary_guidance: curriculumLesson.detailed_description,
          subtopics: [],
          prerequisites: [],
          estimated_minutes: curriculumLesson.estimated_minutes,
          teaching_strategy: {
            approach: curriculumLesson.teaching_strategy.approach,
            rationale: curriculumLesson.teaching_strategy.rationale,
            pacing_minutes: curriculumLesson.estimated_minutes,
            adaptation_notes: '',
          },
          learning_objectives: curriculumLesson.learning_objectives.map((obj, oIdx) => ({
            id: `${curriculumLesson.id}:obj:${oIdx}`,
            description: obj,
            bloom_level: 'understand',
            source_refs: toSourceRefs(document.document_id, fallbackPages, [1]),
          })),
          key_concepts: [],
          equations: [],
          visual_suggestions: [],
          examples: [],
          quiz_questions: curriculumLesson.checkpoints.map((cp) => ({
            id: cp.id,
            question_type: 'conceptual',
            prompt: cp.question,
            options: [],
            expected_answer: cp.expected_learning_outcome,
            hint: `Inspect p. ${fallbackPages.join(', ')}`,
            explanation: cp.expected_learning_outcome,
            source_refs: toSourceRefs(document.document_id, fallbackPages, [1]),
          })),
          source_refs: toSourceRefs(document.document_id, fallbackPages, [1]),
        },
      ]

  return {
    lesson_id: curriculumLesson.id,
    document_id: document.document_id,
    document_title: document.metadata.title || document.filename,
    document_type: resolveDocType(knowledge?.overview.document_type),
    subject: `${curriculum.title} · ${curriculumLesson.title}`,
    overview: curriculumLesson.detailed_description,
    teaching_sequence_rationale: curriculum.sequence_rationale,
    topics: whiteboardTopics,
    source_refs: toSourceRefs(document.document_id, fallbackPages, [1]),
    generation_metadata: {
      provider: curriculum.provider || 'curriculum',
      model: curriculum.model || 'planner-v1',
      latency_ms: 0,
      context_strategy: 'full_document',
      pages_used: fallbackPages,
      context_truncated: false,
      selected_section_id: null,
      input_tokens: null,
      output_tokens: null,
      reused_cached: curriculum.reused_cached,
      fallback_used: false,
      staged_generation: true,
    },
    created_at: curriculum.created_at,
  }
}
