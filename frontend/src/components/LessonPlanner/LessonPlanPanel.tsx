import { useEffect, useState } from 'react'
import { Compass, Layers } from 'lucide-react'
import type { DocumentSection } from '../../types/document'
import type { LessonPlan } from '../../types/lesson'
import { SourceRefList } from './SourceRefList'
import { TopicAccordionItem } from './TopicAccordionItem'

interface LessonPlanPanelProps {
  lesson: LessonPlan
  sections: DocumentSection[]
  selectedTopicId: string | null
  onSelectTopic: (topicId: string) => void
  onInspectPage: (pageNumber: number) => void
}

export function LessonPlanPanel({
  lesson,
  sections,
  selectedTopicId,
  onSelectTopic,
  onInspectPage,
}: LessonPlanPanelProps) {
  const [expandedTopics, setExpandedTopics] = useState<Record<string, boolean>>({})

  useEffect(() => {
    const firstTopicId = lesson.topics[0]?.id
    setExpandedTopics(firstTopicId ? { [firstTopicId]: true } : {})
  }, [lesson.lesson_id])

  const selectedTopic =
    lesson.topics.find((topic) => topic.id === selectedTopicId) ?? null

  return (
    <div className="space-y-5">
      <section className="rounded-[13px] border border-[#e4e0d6] bg-[#fbfaf6] p-6 shadow-[0_12px_35px_rgba(80,69,42,0.04)]">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#ece8de] pb-4">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-[#f3e8dd] px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.08em] text-[#8d4c2f]">
                {lesson.document_type.replace(/_/g, ' ')}
              </span>
              <span className="font-mono text-[10px] text-[#77786e]">
                {lesson.generation_metadata.provider} · {lesson.generation_metadata.model}
              </span>
              {lesson.generation_metadata.fallback_used && (
                <span className="rounded bg-[#f5ecd9] px-2 py-0.5 font-mono text-[10px] text-[#7c5625]">
                  Fallback model
                </span>
              )}
              {lesson.generation_metadata.reused_cached && (
                <span className="rounded bg-[#e6efe5] px-2 py-0.5 font-mono text-[10px] text-[#3d643d]">
                  Loaded from SQLite
                </span>
              )}
            </div>
            <h3 className="mt-2 mb-1 font-serif text-2xl font-medium text-[#262923]">
              {lesson.subject}
            </h3>
            <p className="m-0 text-xs leading-relaxed text-[#5c5d53]">{lesson.overview}</p>
          </div>

          <SourceRefList
            refs={lesson.source_refs}
            sections={sections}
            onInspectPage={onInspectPage}
          />
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-[8px] border border-[#eae6dc] bg-[#f7f5ef] p-3">
            <span className="flex items-center gap-1.5 font-mono text-[10px] text-[#77786e]">
              <Compass className="h-3.5 w-3.5 text-[#a45d40]" />
              TEACHING SEQUENCE RATIONALE
            </span>
            <p className="mt-1 mb-0 text-xs leading-relaxed text-[#45473f]">
              {lesson.teaching_sequence_rationale}
            </p>
          </div>

          <div className="rounded-[8px] border border-[#eae6dc] bg-[#f7f5ef] p-3">
            <span className="flex items-center gap-1.5 font-mono text-[10px] text-[#77786e]">
              <Layers className="h-3.5 w-3.5 text-[#a45d40]" />
              SOURCE GROUNDING
            </span>
            <p className="mt-1 mb-0 font-mono text-[11px] leading-relaxed text-[#4e5047]">
              Strategy: {lesson.generation_metadata.context_strategy.replace(/_/g, ' ')} · Pages
              analyzed: {lesson.generation_metadata.pages_used.join(', ')}
              {lesson.generation_metadata.context_truncated ? ' (bounded window)' : ''}
            </p>
          </div>
        </div>

        <div className="mt-5 space-y-3">
          {lesson.topics.map((topic) => (
            <TopicAccordionItem
              key={topic.id}
              topic={topic}
              sections={sections}
              expanded={Boolean(expandedTopics[topic.id])}
              isSelectedForStudio={selectedTopicId === topic.id}
              onToggleExpand={() =>
                setExpandedTopics((prev) => ({
                  ...prev,
                  [topic.id]: !prev[topic.id],
                }))
              }
              onSelectForStudio={() => onSelectTopic(topic.id)}
              onInspectPage={onInspectPage}
            />
          ))}
        </div>
      </section>

      {selectedTopic && (
        <section className="rounded-[13px] border border-[#303c32]/30 bg-[#eae9df] p-5">
          <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#a35e40]">
            PREPARED TOPIC FOR UPCOMING LEARNING STUDIO
          </p>
          <h4 className="mt-1.5 mb-1 font-serif text-xl font-medium text-[#262923]">
            {selectedTopic.title}
          </h4>
          <p className="m-0 text-xs leading-relaxed text-[#4f5248]">
            Topic selected and anchored to pages{' '}
            {Array.from(
              new Set(selectedTopic.source_refs.map((ref) => ref.page_number)),
            ).join(', ')}
            . The following studio modules are planned in upcoming phases and intentionally not
            simulated yet:
          </p>
          <ul className="mt-3 mb-0 grid grid-cols-1 gap-2 pl-0 list-none sm:grid-cols-3">
            <li className="rounded-[8px] border border-[#d6d3c8] bg-[#f7f5ef] p-3 text-xs text-[#4b4e44]">
              <strong className="block text-[#262923]">Interactive Teacher</strong>
              <span className="font-mono text-[10px] text-[#8a6a4d]">Upcoming · Phase 3</span>
            </li>
            <li className="rounded-[8px] border border-[#d6d3c8] bg-[#f7f5ef] p-3 text-xs text-[#4b4e44]">
              <strong className="block text-[#262923]">Interactive Whiteboard</strong>
              <span className="font-mono text-[10px] text-[#8a6a4d]">
                Upcoming · Phase 4 (tldraw + KaTeX + Plotly)
              </span>
            </li>
            <li className="rounded-[8px] border border-[#d6d3c8] bg-[#f7f5ef] p-3 text-xs text-[#4b4e44]">
              <strong className="block text-[#262923]">Narrated Lecture Mode</strong>
              <span className="font-mono text-[10px] text-[#8a6a4d]">Upcoming · Phase 5 (TTS)</span>
            </li>
          </ul>
        </section>
      )}
    </div>
  )
}
