import { useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  BookOpenText,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  GitBranch,
  Layers,
  Loader2,
  RefreshCw,
  Sigma,
  Sparkles,
} from 'lucide-react'
import type { DocumentDetail } from '../../types/document'
import type {
  DocumentKnowledgeResponse,
  KnowledgeTopic,
  StructuralSourceType,
  UnderstandingJobStatus,
} from '../../types/knowledge'
import { MathRenderer } from '../Math/MathRenderer'
import { RichMathText } from '../Math/RichMathText'
import { VisualComponentRenderer } from '../Visuals/VisualComponentRenderer'
import type { VisualComponentSpec } from '../../types/visuals'

interface KnowledgeExplorerProps {
  document: DocumentDetail
  knowledge: DocumentKnowledgeResponse | null
  status: UnderstandingJobStatus | null
  busy: boolean
  error: string
  onAnalyze: (options?: { force?: boolean; resume?: boolean }) => Promise<void>
  onRetry: () => Promise<void>
  onInspectPage: (pageNumber: number) => void
}

function sourceBadgeLabel(source: StructuralSourceType): string {
  switch (source) {
    case 'toc':
      return 'Embedded TOC'
    case 'typography':
      return 'Extracted Headings'
    case 'ai_inferred':
      return 'AI-Inferred'
    default:
      return 'Combined Structure'
  }
}

function sourceBadgeClasses(source: StructuralSourceType): string {
  switch (source) {
    case 'toc':
      return 'bg-[#e8f1e7] text-[#355c37] border-[#cde0cb]'
    case 'typography':
      return 'bg-[#eef0f7] text-[#36496b] border-[#d3d9eb]'
    case 'ai_inferred':
      return 'bg-[#f8efe7] text-[#8d4b26] border-[#e7cfc0]'
    default:
      return 'bg-[#f2efe6] text-[#55594f] border-[#dfd9ca]'
  }
}

function PageLinks({
  pages,
  onInspectPage,
}: {
  pages: number[]
  onInspectPage: (pageNumber: number) => void
}) {
  const unique = Array.from(new Set(pages)).sort((a, b) => a - b)
  return (
    <div className="flex flex-wrap gap-1.5">
      {unique.map((page) => (
        <button
          key={page}
          type="button"
          onClick={() => onInspectPage(page)}
          className="cursor-pointer rounded-md border border-[#ded8ca] bg-[#f8f6f0] px-2 py-0.5 font-mono text-[10px] font-medium text-[#5e422f] transition-colors hover:border-[#b85d38] hover:bg-[#f6ece3] hover:text-[#b85d38]"
          title={`Inspect PDF Page ${page}`}
        >
          p. {page}
        </button>
      ))}
    </div>
  )
}

export function KnowledgeExplorer({
  document,
  knowledge,
  status,
  busy,
  error,
  onAnalyze,
  onRetry,
  onInspectPage,
}: KnowledgeExplorerProps) {
  const [expandedChapterIds, setExpandedChapterIds] = useState<Set<string>>(new Set())
  const [selectedTopicId, setSelectedTopicId] = useState<string | null>(null)
  const [showConceptMap, setShowConceptMap] = useState(false)

  const topicMap = useMemo(() => {
    const map = new Map<string, { chapterTitle: string; topic: KnowledgeTopic }>()
    if (!knowledge) return map
    for (const ch of knowledge.chapters) {
      for (const topic of ch.topics) {
        map.set(topic.id, { chapterTitle: ch.title, topic })
      }
    }
    return map
  }, [knowledge])

  useEffect(() => {
    if (!knowledge || knowledge.chapters.length === 0) {
      setExpandedChapterIds(new Set())
      setSelectedTopicId(null)
      return
    }
    setExpandedChapterIds(new Set([knowledge.chapters[0].id]))
    const firstTopic = knowledge.chapters[0].topics[0] ?? null
    setSelectedTopicId((prev) => (prev && topicMap.has(prev) ? prev : firstTopic?.id ?? null))
  }, [knowledge, topicMap])

  const selectedEntry = selectedTopicId ? topicMap.get(selectedTopicId) ?? null : null
  const activeTopic = selectedEntry?.topic ?? null

  const dependentEdges = useMemo(() => {
    if (!knowledge || !activeTopic) return []
    return knowledge.prerequisites.filter(
      (edge) => edge.prerequisite_topic_id === activeTopic.id,
    )
  }, [knowledge, activeTopic])

  const conceptMapSpec: VisualComponentSpec | null = useMemo(() => {
    if (!knowledge) return null
    const allTopics = knowledge.chapters.flatMap((ch) =>
      ch.topics.map((t) => ({ chapterTitle: ch.title, chapterId: ch.id, topic: t })),
    )
    if (allTopics.length < 2) return null

    // Prioritize selected topic + its neighborhood or top prerequisite-connected topics (<= 14 nodes)
    const connectedIds = new Set<string>()
    if (selectedTopicId) connectedIds.add(selectedTopicId)
    for (const e of knowledge.prerequisites) {
      if (!selectedTopicId || e.source_topic_id === selectedTopicId || e.prerequisite_topic_id === selectedTopicId) {
        connectedIds.add(e.source_topic_id)
        connectedIds.add(e.prerequisite_topic_id)
      }
    }
    for (const item of allTopics) {
      if (connectedIds.size >= 10) break
      connectedIds.add(item.topic.id)
    }

    const picked = allTopics.filter((item) => connectedIds.has(item.topic.id)).slice(0, 12)
    const pickedIds = new Set(picked.map((p) => p.topic.id))
    const edges = knowledge.prerequisites
      .filter((e) => pickedIds.has(e.prerequisite_topic_id) && pickedIds.has(e.source_topic_id))
      .slice(0, 18)
      .map((e, idx) => ({
        id: `kg_edge_${idx}`,
        from_id: e.prerequisite_topic_id,
        to_id: e.source_topic_id,
        label: e.relationship_reason.slice(0, 36),
        directed: true,
      }))

    const fallbackEdges =
      edges.length > 0
        ? edges
        : picked.slice(1).map((item, idx) => ({
            id: `kg_seq_${idx}`,
            from_id: picked[idx].topic.id,
            to_id: item.topic.id,
            label: 'Document sequence',
            directed: true,
          }))

    const pages = Array.from(new Set(picked.flatMap((p) => p.topic.source_pages))).slice(0, 8)
    return {
      id: `kg_map_${knowledge.overview.document_id.slice(0, 8)}`,
      visual_type: 'concept_map',
      title: `${knowledge.overview.subject || 'Document'} Knowledge Concept Map`,
      description: 'Interactive prerequisite & concept graph derived directly from extracted PDF topics. Click any node to inspect equations and source pages.',
      grounding_mode: 'source_derived',
      accessible_description: `Interactive concept map showing ${picked.length} topics from ${knowledge.overview.title}.`,
      source_refs: pages.map((p) => ({
        document_id: knowledge.overview.document_id,
        page_number: p,
        section_id: null,
        quote_snippet: '',
      })),
      payload: {
        kind: 'concept_map',
        layout: 'hierarchical',
        nodes: picked.map((item) => ({
          id: item.topic.id,
          label: item.topic.title.slice(0, 96),
          group: item.chapterTitle.slice(0, 56),
          topic_id: item.topic.id,
          source_pages: item.topic.source_pages.slice(0, 6),
          equation_latex: item.topic.equations[0]?.latex.slice(0, 220) ?? '',
          highlighted: item.topic.id === selectedTopicId,
        })),
        edges: fallbackEdges,
      },
    }
  }, [knowledge, selectedTopicId])

  function toggleChapter(chapterId: string) {
    setExpandedChapterIds((prev) => {
      const next = new Set(prev)
      if (next.has(chapterId)) {
        next.delete(chapterId)
      } else {
        next.add(chapterId)
      }
      return next
    })
  }

  function handleSelectTopic(chapterId: string, topic: KnowledgeTopic) {
    setSelectedTopicId(topic.id)
    setExpandedChapterIds((prev) => {
      if (prev.has(chapterId)) return prev
      const next = new Set(prev)
      next.add(chapterId)
      return next
    })
  }

  const effectiveStatus = busy
    ? 'processing'
    : status?.status ?? knowledge?.overview.understanding_status ?? 'not_started'
  const canResume =
    status?.status === 'partially_completed' &&
    status.completed_batches > 0 &&
    status.total_batches > status.completed_batches

  return (
    <div className="space-y-5">
      {/* Status & Trigger Control Bar */}
      <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_14px_38px_rgba(45,42,33,0.05)]">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              {effectiveStatus === 'processing' ? (
                <Loader2 className="h-4 w-4 animate-spin text-[#b85d38]" />
              ) : effectiveStatus === 'failed' ? (
                <AlertCircle className="h-4 w-4 text-[#9c3227]" />
              ) : effectiveStatus === 'completed' ? (
                <CheckCircle2 className="h-4 w-4 text-[#436b4f]" />
              ) : (
                <Layers className="h-4 w-4 text-[#787c70]" />
              )}
              <span className="font-mono text-[10px] tracking-[0.14em] text-[#6d7064] uppercase">
                {effectiveStatus === 'processing'
                  ? status && status.total_batches > 0
                    ? `Processing · Batch ${status.completed_batches}/${status.total_batches}`
                    : 'Analyzing Knowledge Structure…'
                  : effectiveStatus === 'partially_completed'
                    ? `Paused · ${status?.completed_batches ?? 0}/${status?.total_batches ?? 0} batches saved`
                    : effectiveStatus === 'failed'
                      ? 'Understanding Failed'
                      : effectiveStatus === 'completed' && knowledge
                        ? `Knowledge Extracted · v${knowledge.overview.understanding_version}`
                        : 'Knowledge Explorer Ready'}
              </span>
              {knowledge && (
                <span
                  className={`rounded-full border px-2 py-0.5 font-mono text-[10px] ${sourceBadgeClasses(knowledge.overview.structural_authority)}`}
                >
                  {sourceBadgeLabel(knowledge.overview.structural_authority)}
                </span>
              )}
            </div>

            <h2 className="mt-1.5 mb-1 font-serif text-xl font-medium text-[#1f241d]">
              {knowledge?.overview.title || document.metadata.title || document.filename}
            </h2>

            <p className="m-0 text-xs leading-relaxed text-[#5c6155]">
              {busy && status?.message
                ? status.message
                : knowledge?.overview.short_description ||
                  `Extract chapters, topics, core concepts, equations with variables, and prerequisite dependencies grounded across ${document.page_count} page(s).`}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {!document.has_selectable_text ? (
              <span className="rounded-xl border border-[#e7d6be] bg-[#faf2e4] px-3 py-1.5 font-mono text-[11px] text-[#7b4f27]">
                Image-only PDF · OCR needed
              </span>
            ) : (
              <>
                {canResume && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void onRetry()}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#b85d38] px-3.5 py-2 text-xs font-medium text-white transition-colors hover:bg-[#9c4c2b] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    <span>Resume Batches</span>
                  </button>
                )}

                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onAnalyze({ force: Boolean(knowledge), resume: false })}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-4 py-2 text-xs font-medium text-[#fcfbf7] transition-colors hover:bg-[#212b24] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {busy ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5 text-[#f2a679]" />
                  )}
                  <span>
                    {busy
                      ? 'Analyzing…'
                      : knowledge
                        ? 'Re-analyze Structure'
                        : 'Analyze Knowledge'}
                  </span>
                </button>
              </>
            )}
          </div>
        </div>

        {(error || effectiveStatus === 'failed' || effectiveStatus === 'partially_completed') && (
          <div
            role="alert"
            className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e3c3be] bg-[#fbefed] px-4 py-3 text-xs text-[#8f2e24]"
          >
            <div className="flex items-start gap-2">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                {error ||
                  status?.error_detail ||
                  status?.message ||
                  'Knowledge extraction stopped before completing.'}
              </span>
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={() => void onRetry()}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-white px-3 py-1 font-medium text-[#7c231a] hover:bg-[#f7dedb] disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Retry / Resume</span>
            </button>
          </div>
        )}

        {knowledge && (
          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-[#ece7dc] pt-4 sm:grid-cols-5">
            <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
              <span className="block font-mono text-[10px] text-[#787c70]">SUBJECT</span>
              <strong className="mt-0.5 block truncate text-sm font-semibold text-[#1f241d]">
                {knowledge.overview.subject}
              </strong>
              <span className="font-mono text-[10px] text-[#787c70]">
                {knowledge.overview.document_type}
              </span>
            </div>
            <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
              <span className="block font-mono text-[10px] text-[#787c70]">CHAPTERS</span>
              <strong className="mt-0.5 block text-lg font-semibold text-[#1f241d]">
                {knowledge.overview.chapter_count}
              </strong>
            </div>
            <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
              <span className="block font-mono text-[10px] text-[#787c70]">TOPICS</span>
              <strong className="mt-0.5 block text-lg font-semibold text-[#1f241d]">
                {knowledge.overview.topic_count}
              </strong>
            </div>
            <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
              <span className="block font-mono text-[10px] text-[#787c70]">CONCEPTS / EQ</span>
              <strong className="mt-0.5 block text-lg font-semibold text-[#1f241d]">
                {knowledge.overview.concept_count} / {knowledge.overview.equation_count}
              </strong>
            </div>
            <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3">
              <span className="block font-mono text-[10px] text-[#787c70]">DAG EDGES</span>
              <strong className="mt-0.5 block text-lg font-semibold text-[#1f241d]">
                {knowledge.overview.dependency_count}
              </strong>
              {knowledge.overview.learning_level && (
                <span className="block truncate font-mono text-[10px] text-[#787c70]">
                  {knowledge.overview.learning_level}
                </span>
              )}
            </div>
          </div>
        )}

        {conceptMapSpec && (
          <div className="mt-4 border-t border-[#ece7dc] pt-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 font-mono text-[10px] font-semibold tracking-[0.08em] text-[#436b4f] uppercase">
                <GitBranch className="h-3.5 w-3.5" />
                <span>Interactive Concept & Prerequisite Graph</span>
              </span>
              <button
                type="button"
                aria-expanded={showConceptMap}
                onClick={() => setShowConceptMap((prev) => !prev)}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d3dfd3] bg-[#eef5ed] px-3 py-1 font-mono text-[11px] text-[#2e5231] hover:bg-[#e1ede0]"
              >
                {showConceptMap ? 'Hide Concept Map' : 'Explore Concept Map'}
              </button>
            </div>
            {showConceptMap && (
              <div className="mt-3">
                <VisualComponentRenderer
                  spec={conceptMapSpec}
                  selectedTopicId={selectedTopicId}
                  onInspectPage={onInspectPage}
                  onSelectTopic={(tid) => {
                    const found = topicMap.get(tid)
                    if (found) handleSelectTopic(found.topic.chapter_id, found.topic)
                  }}
                />
              </div>
            )}
          </div>
        )}
      </section>

      {!knowledge ? (
        <div className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7] p-10 text-center">
          <BookOpenText className="mx-auto h-7 w-7 text-[#9c998d]" />
          <p className="mt-2.5 mb-1 text-sm font-medium text-[#2d3129]">
            No knowledge structure saved for this PDF yet
          </p>
          <p className="m-0 text-xs text-[#696d61]">
            Run Document Understanding above to map chapters, topics, concepts, equations, and
            prerequisite dependencies while preserving exact PDF page numbers.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[360px_minmax(0,1fr)]">
          {/* Left Panel: Expandable Chapter & Topic Hierarchy */}
          <aside
            aria-label="Chapter and Topic Hierarchy"
            className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-4 shadow-[0_14px_38px_rgba(45,42,33,0.05)]"
          >
            <div className="mb-3 flex items-center justify-between border-b border-[#ece7dc] pb-2.5">
              <h3 className="m-0 font-serif text-base font-medium text-[#1f241d]">
                Chapters & Topics
              </h3>
              <span className="font-mono text-[10px] text-[#787c70]">
                {knowledge.chapters.length} chapters
              </span>
            </div>

            <ul className="m-0 max-h-[680px] list-none space-y-2 overflow-y-auto p-0 pr-1">
              {knowledge.chapters.map((chapter) => {
                const isExpanded = expandedChapterIds.has(chapter.id)
                return (
                  <li
                    key={chapter.id}
                    className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0]/70 p-2.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        onClick={() => toggleChapter(chapter.id)}
                        className="flex min-w-0 flex-1 cursor-pointer items-start gap-1.5 text-left"
                      >
                        {isExpanded ? (
                          <ChevronDown className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#b85d38]" />
                        ) : (
                          <ChevronRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#787c70]" />
                        )}
                        <span className="min-w-0 text-xs font-semibold leading-snug text-[#1f241d]">
                          {chapter.title}
                        </span>
                      </button>

                      <button
                        type="button"
                        onClick={() => onInspectPage(chapter.start_page)}
                        className="shrink-0 cursor-pointer rounded bg-[#eae5d8] px-1.5 py-0.5 font-mono text-[10px] text-[#5e5f55] hover:bg-[#f6ece3] hover:text-[#b85d38]"
                      >
                        p. {chapter.start_page}–{chapter.end_page}
                      </button>
                    </div>

                    <div className="mt-1.5 flex items-center gap-2 pl-5">
                      <span
                        className={`rounded-full border px-1.5 py-0.2 font-mono text-[9px] ${sourceBadgeClasses(chapter.source_type)}`}
                      >
                        {sourceBadgeLabel(chapter.source_type)}
                      </span>
                      <span className="font-mono text-[10px] text-[#787c70]">
                        {chapter.topics.length} {chapter.topics.length === 1 ? 'topic' : 'topics'}
                      </span>
                    </div>

                    {isExpanded && (
                      <ul className="mt-2.5 m-0 list-none space-y-1 pl-4">
                        {chapter.topics.map((topic) => {
                          const isSelected = topic.id === selectedTopicId
                          return (
                            <li key={topic.id}>
                              <button
                                type="button"
                                onClick={() => handleSelectTopic(chapter.id, topic)}
                                className={`flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-left text-xs transition-colors ${
                                  isSelected
                                    ? 'border-[#b85d38] bg-[#f6ece3] font-medium text-[#1f241d]'
                                    : 'border-transparent bg-white/80 text-[#3c4036] hover:border-[#ded8ca] hover:bg-white'
                                }`}
                              >
                                <span className="min-w-0 truncate">{topic.title}</span>
                                <span className="shrink-0 font-mono text-[10px] text-[#787c70]">
                                  p.{topic.start_page}
                                </span>
                              </button>
                            </li>
                          )
                        })}
                      </ul>
                    )}
                  </li>
                )
              })}
            </ul>
          </aside>

          {/* Right Panel: Selected Topic Knowledge, Equations, Concepts & Prerequisites */}
          <section
            aria-label="Selected Topic Knowledge Detail"
            className="min-w-0 space-y-4 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-6 shadow-[0_14px_38px_rgba(45,42,33,0.05)]"
          >
            {!activeTopic || !selectedEntry ? (
              <p className="m-0 text-sm text-[#696d61]">
                Select a topic on the left to inspect extracted definitions, equations, variables,
                prerequisite links, and exact PDF page references.
              </p>
            ) : (
              <>
                <div className="border-b border-[#ece7dc] pb-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[10px] tracking-[0.12em] text-[#b85d38] uppercase">
                      {selectedEntry.chapterTitle}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 font-mono text-[10px] ${sourceBadgeClasses(activeTopic.source_type)}`}
                    >
                      {sourceBadgeLabel(activeTopic.source_type)}
                    </span>
                  </div>

                  <div className="mt-1.5 flex flex-wrap items-start justify-between gap-3">
                    <h3 className="m-0 font-serif text-2xl font-medium text-[#1f241d]">
                      {activeTopic.title}
                    </h3>
                    <button
                      type="button"
                      onClick={() => onInspectPage(activeTopic.start_page)}
                      className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-xl border border-[#d6c2b4] bg-[#f8efe7] px-3 py-1.5 text-xs font-medium text-[#8a4320] hover:bg-[#f2e2d4]"
                    >
                      <BookOpenText className="h-3.5 w-3.5" />
                      <span>Open Source Page {activeTopic.start_page}</span>
                    </button>
                  </div>

                  <p className="mt-2 mb-3 text-sm leading-relaxed text-[#383d33]">
                    {activeTopic.description}
                  </p>

                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[10px] text-[#787c70]">SOURCE PAGES:</span>
                    <PageLinks
                      pages={activeTopic.source_pages}
                      onInspectPage={onInspectPage}
                    />
                  </div>
                </div>

                {/* Prerequisites & Dependents */}
                {(activeTopic.prerequisites.length > 0 || dependentEdges.length > 0) && (
                  <div className="rounded-xl border border-[#e6e0d2] bg-[#f8f6f0] p-4">
                    <div className="mb-2.5 flex items-center gap-2">
                      <GitBranch className="h-4 w-4 text-[#436b4f]" />
                      <h4 className="m-0 font-mono text-[11px] font-semibold tracking-[0.08em] text-[#2d3b31] uppercase">
                        Prerequisite Knowledge Graph Links
                      </h4>
                    </div>

                    {activeTopic.prerequisites.length > 0 && (
                      <div className="space-y-2">
                        <span className="block font-mono text-[10px] text-[#6d7064]">
                          REQUIRES UNDERSTANDING OF:
                        </span>
                        <div className="space-y-1.5">
                          {activeTopic.prerequisites.map((edge) => {
                            const target = topicMap.get(edge.prerequisite_topic_id)
                            return (
                              <div
                                key={`${edge.source_topic_id}:${edge.prerequisite_topic_id}`}
                                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#e2ddd1] bg-white px-3 py-2 text-xs"
                              >
                                <div className="min-w-0 flex-1">
                                  <button
                                    type="button"
                                    onClick={() => {
                                      if (target) {
                                        handleSelectTopic(target.topic.chapter_id, target.topic)
                                      }
                                    }}
                                    className="cursor-pointer font-semibold text-[#2d3b31] underline-offset-2 hover:text-[#b85d38] hover:underline"
                                  >
                                    {target?.topic.title ?? edge.prerequisite_topic_id}
                                  </button>
                                  <p className="mt-0.5 mb-0 text-[11px] text-[#5c6155]">
                                    {edge.relationship_reason}
                                  </p>
                                </div>
                                <span className="rounded-full bg-[#e8f1e7] px-2 py-0.5 font-mono text-[10px] text-[#355c37]">
                                  {Math.round(edge.confidence * 100)}% match
                                </span>
                              </div>
                            )
                          })}
                        </div>
                      </div>
                    )}

                    {dependentEdges.length > 0 && (
                      <div className="mt-3 space-y-1.5">
                        <span className="block font-mono text-[10px] text-[#6d7064]">
                          UNLOCKS NEXT TOPICS:
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {dependentEdges.map((edge) => {
                            const dep = topicMap.get(edge.source_topic_id)
                            return (
                              <button
                                key={edge.source_topic_id}
                                type="button"
                                onClick={() => {
                                  if (dep) {
                                    handleSelectTopic(dep.topic.chapter_id, dep.topic)
                                  }
                                }}
                                className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#d6d0c2] bg-white px-2.5 py-1 text-xs font-medium text-[#2d3b31] hover:border-[#b85d38] hover:text-[#b85d38]"
                              >
                                <span>{dep?.topic.title ?? edge.source_topic_id}</span>
                                <ArrowRight className="h-3 w-3" />
                              </button>
                            )
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* Key Concepts */}
                {activeTopic.key_concepts.length > 0 && (
                  <div className="space-y-2.5">
                    <h4 className="m-0 font-mono text-[11px] font-semibold tracking-[0.08em] text-[#6d7064] uppercase">
                      Important Concepts ({activeTopic.key_concepts.length})
                    </h4>
                    <div className="space-y-2.5">
                      {activeTopic.key_concepts.map((concept) => (
                        <article
                          key={concept.id}
                          className="rounded-xl border border-[#e6e0d2] bg-white p-4"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <strong className="text-sm font-semibold text-[#1f241d]">
                                {concept.name}
                              </strong>
                              <span className="rounded-full bg-[#efece3] px-2 py-0.5 font-mono text-[9px] text-[#5e6257] uppercase">
                                {concept.importance}
                              </span>
                            </div>
                            <PageLinks
                              pages={concept.source_pages}
                              onInspectPage={onInspectPage}
                            />
                          </div>
                          <p className="mt-1.5 mb-0 text-xs leading-relaxed text-[#2d3129]">
                            <RichMathText text={concept.definition} />
                          </p>
                          {concept.explanation && (
                            <p className="mt-1 mb-0 text-xs leading-relaxed text-[#626659]">
                              <RichMathText text={concept.explanation} />
                            </p>
                          )}
                        </article>
                      ))}
                    </div>
                  </div>
                )}

                {/* Equations & Variables */}
                {activeTopic.equations.length > 0 && (
                  <div className="space-y-2.5">
                    <h4 className="m-0 flex items-center gap-1.5 font-mono text-[11px] font-semibold tracking-[0.08em] text-[#6d7064] uppercase">
                      <Sigma className="h-3.5 w-3.5 text-[#b85d38]" />
                      <span>Extracted Equations & Variables ({activeTopic.equations.length})</span>
                    </h4>
                    <div className="space-y-3">
                      {activeTopic.equations.map((eq) => (
                        <div
                          key={eq.id}
                          className="rounded-xl border border-[#e6e0d2] bg-white p-4"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <strong className="text-sm font-semibold text-[#1f241d]">
                              {eq.name}
                            </strong>
                            <PageLinks pages={eq.source_pages} onInspectPage={onInspectPage} />
                          </div>
                          <MathRenderer latex={eq.latex} displayMode compact className="mt-2" />
                          <p className="mt-2 mb-0 text-xs text-[#55594f]">
                            <RichMathText text={eq.description} />
                          </p>

                          {eq.variables.length > 0 && (
                            <div className="mt-3 overflow-x-auto rounded-lg border border-[#ece7dc]">
                              <table className="w-full border-collapse text-left text-[11px]">
                                <thead className="bg-[#f8f6f0] font-mono text-[10px] text-[#6d7064] uppercase">
                                  <tr>
                                    <th className="px-2.5 py-1.5">Symbol</th>
                                    <th className="px-2.5 py-1.5">Quantity</th>
                                    <th className="px-2.5 py-1.5">Meaning</th>
                                    <th className="px-2.5 py-1.5">Unit</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {eq.variables.map((v, vIdx) => (
                                    <tr key={`${v.symbol}:${vIdx}`} className="border-t border-[#ece7dc]">
                                      <td className="px-2.5 py-1.5 font-semibold text-[#b85d38]">
                                        <MathRenderer latex={v.symbol} displayMode={false} visualOnly />
                                        <span className="sr-only">{v.symbol}</span>
                                      </td>
                                      <td className="px-2.5 py-1.5 font-medium text-[#1f241d]">
                                        {v.name}
                                      </td>
                                      <td className="px-2.5 py-1.5 text-[#55594f]">{v.meaning}</td>
                                      <td className="px-2.5 py-1.5 font-mono text-[#787c70]">
                                        {v.unit || '—'}
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Learning Objectives & Worked Examples */}
                {(activeTopic.learning_objectives.length > 0 ||
                  activeTopic.worked_examples.length > 0) && (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    {activeTopic.learning_objectives.length > 0 && (
                      <div className="rounded-xl border border-[#e6e0d2] bg-[#f8f6f0] p-3.5">
                        <span className="block font-mono text-[10px] font-semibold text-[#436b4f] uppercase">
                          Learning Objectives
                        </span>
                        <ul className="mt-2 mb-0 space-y-1 pl-4 text-xs text-[#2d3129]">
                          {activeTopic.learning_objectives.map((obj, idx) => (
                            <li key={idx}>
                              <RichMathText text={obj} />
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {activeTopic.worked_examples.length > 0 && (
                      <div className="rounded-xl border border-[#e6e0d2] bg-[#f8f6f0] p-3.5">
                        <span className="block font-mono text-[10px] font-semibold text-[#b85d38] uppercase">
                          Document Examples
                        </span>
                        <ul className="mt-2 mb-0 space-y-1 pl-4 text-xs text-[#2d3129]">
                          {activeTopic.worked_examples.map((ex, idx) => (
                            <li key={idx}>
                              <RichMathText text={ex} />
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      )}
    </div>
  )
}
