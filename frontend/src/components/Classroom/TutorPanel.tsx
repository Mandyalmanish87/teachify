import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Clock,
  Compass,
  Lightbulb,
  Loader2,
  MessageSquarePlus,
  Pencil,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
  Square,
  Trash2,
  X,
} from 'lucide-react'
import { askDocumentQuestion } from '../../api/ai'
import {
  createConversation,
  deleteConversation,
  getConversation,
  listDocumentConversations,
  regenerateConversationResponse,
  sendConversationMessage,
  updateConversation,
} from '../../api/conversations'
import type {
  ConversationMessage,
  ConversationSummary,
  TutorStructuredMessage,
} from '../../types/conversation'
import type { DocumentDetail, DocumentSection } from '../../types/document'
import type { LessonPlan, LessonTopic, SourceReference } from '../../types/lesson'
import type {
  ConversationTurn,
  GroundedAnswerResponse,
  TeachingMode,
} from '../../types/qa'
import { SourceRefList } from '../LessonPlanner/SourceRefList'
import type { BoardFrame } from './whiteboardSteps'

interface TutorPanelProps {
  document: DocumentDetail
  curriculumId?: string | null
  lesson: LessonPlan
  activeTopic: LessonTopic
  sections: DocumentSection[]
  frames: BoardFrame[]
  activeStepIndex: number
  generating: boolean
  onSelectTopic: (topicId: string) => void
  onSelectStep: (index: number) => void
  onInspectPage: (pageNumber: number) => void
  onFocusRegenerate: (question: string) => Promise<void>
}

const TEACHING_MODES: Array<{ value: TeachingMode; label: string; hint: string }> = [
  { value: 'explain_simply', label: 'Explain simply', hint: 'Intuitive & plain terminology' },
  { value: 'step_by_step', label: 'Step by step', hint: 'Numbered logical stages' },
  { value: 'deep_dive', label: 'Deep dive', hint: 'Assumptions & full rigor' },
  { value: 'exam_prep', label: 'Exam prep', hint: 'Key formulas & checks' },
]

function modeLabel(mode: TeachingMode): string {
  return TEACHING_MODES.find((m) => m.value === mode)?.label ?? 'Step by step'
}

function makeClientRequestId(): string {
  return `req_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
}

interface TutorBubbleProps {
  structured: TutorStructuredMessage
  citations: SourceReference[]
  sections: DocumentSection[]
  isLatest: boolean
  askingAI: boolean
  onInspectPage: (pageNumber: number) => void
  onFollowUpClick: (suggestion: string) => void
  onRegenerate?: () => void
}

function TutorResponseCard({
  structured,
  citations,
  sections,
  isLatest,
  askingAI,
  onInspectPage,
  onFollowUpClick,
  onRegenerate,
}: TutorBubbleProps) {
  const retrievedPages = structured.retrieval?.pages_retrieved ?? []
  const resolvedMode = structured.teaching_mode ?? 'step_by_step'

  return (
    <div
      role={isLatest ? 'status' : undefined}
      aria-label={isLatest ? 'Grounded AI Tutor Answer' : undefined}
      className="space-y-2.5 rounded-xl border border-[#dcd6c7] bg-[#f8f6f0] p-3.5 text-xs text-[#262b23]"
    >
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <span
            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[10px] ${
              structured.grounding_status === 'grounded'
                ? 'bg-[#e6f0e6] text-[#2e5831]'
                : structured.grounding_status === 'partially_grounded'
                  ? 'bg-[#faf0df] text-[#84531d]'
                  : 'bg-[#f4ece4] text-[#7a4b2b]'
            }`}
          >
            <CheckCircle2 className="h-3 w-3" />
            {structured.grounding_status === 'grounded'
              ? 'Grounded in PDF'
              : structured.grounding_status === 'partially_grounded'
                ? 'Partially Grounded'
                : 'Not Found in PDF'}
          </span>

          <span className="rounded-full border border-[#dfd8c8] bg-white px-2 py-0.5 font-mono text-[10px] text-[#5c6155]">
            {modeLabel(resolvedMode)}
          </span>
        </div>

        <span className="font-mono text-[10px] text-[#787c70]">
          {retrievedPages.length > 0
            ? `Retrieved p. ${retrievedPages.join(', ')}`
            : '0 matching pages'}
        </span>
      </div>

      {structured.follow_up_resolution && (
        <p className="m-0 font-mono text-[10px] text-[#6d7064]">
          Context: {structured.follow_up_resolution}
        </p>
      )}

      <div className="space-y-1.5 leading-relaxed text-[#1f241d]">
        {structured.main_explanation
          .split(/\n{2,}/)
          .filter((p) => p.trim())
          .map((para, pIdx) => (
            <p key={pIdx} className="m-0">
              {para}
            </p>
          ))}
      </div>

      {structured.steps && structured.steps.length > 0 && (
        <ol className="m-0 list-decimal space-y-1 rounded-lg border border-[#e3ddd0] bg-white px-5 py-2.5 text-[11px] leading-relaxed text-[#262b23]">
          {structured.steps.map((step, sIdx) => (
            <li key={sIdx}>{step}</li>
          ))}
        </ol>
      )}

      {structured.equations && structured.equations.length > 0 && (
        <div className="space-y-1.5">
          {structured.equations.map((eq, idx) => (
            <div
              key={`${eq.label}-${idx}`}
              className="rounded-lg border border-[#e3ddd0] bg-white px-2.5 py-2"
            >
              <span className="block font-medium text-[11px] text-[#1f241d]">
                {eq.label}
              </span>
              <code className="mt-0.5 block overflow-x-auto font-mono text-[11px] text-[#2d3b31]">
                {eq.latex}
              </code>
            </div>
          ))}
        </div>
      )}

      {structured.examples && structured.examples.length > 0 && (
        <div className="space-y-1.5">
          {structured.examples.map((ex, idx) => (
            <div
              key={`${ex.title}-${idx}`}
              className="rounded-lg border border-[#e3ddd0] bg-white px-2.5 py-2 text-[11px]"
            >
              <div className="flex flex-wrap items-center justify-between gap-1">
                <strong className="text-[#1f241d]">{ex.title}</strong>
                <span className="rounded bg-[#efece3] px-1.5 py-0.2 font-mono text-[9px] text-[#5e6257]">
                  {ex.is_from_pdf ? 'PDF Example' : 'Practice Example'}
                </span>
              </div>
              <p className="mt-1 mb-0 leading-relaxed text-[#464940]">{ex.summary}</p>
            </div>
          ))}
        </div>
      )}

      {structured.supplementary_explanation && (
        <div className="rounded-lg border border-[#e7d8c2] bg-[#faf3e6] px-3 py-2 text-[11px] text-[#5a4229]">
          <span className="block font-mono text-[9px] text-[#9b5b2a] uppercase">
            Supplementary Intuition
          </span>
          <p className="mt-0.5 mb-0 leading-relaxed">
            {structured.supplementary_explanation}
          </p>
        </div>
      )}

      {structured.key_takeaways && structured.key_takeaways.length > 0 && (
        <div className="rounded-lg border border-[#e3ddd0] bg-white px-3 py-2 text-[11px]">
          <span className="block font-mono text-[9px] text-[#436b4f] uppercase">
            Key Takeaways
          </span>
          <ul className="mt-1 mb-0 list-disc space-y-0.5 pl-4 text-[#2d3129]">
            {structured.key_takeaways.map((kt, kIdx) => (
              <li key={kIdx}>{kt}</li>
            ))}
          </ul>
        </div>
      )}

      {structured.check_question && (
        <div className="rounded-lg border border-[#dcd6c7] bg-[#f4efe4] px-3 py-2 text-[11px] text-[#4f3d29]">
          <span className="block font-mono text-[9px] text-[#8d4b26] uppercase">
            Check Understanding
          </span>
          <p className="mt-0.5 mb-0 font-medium">{structured.check_question}</p>
        </div>
      )}

      {citations.length > 0 && (
        <div className="pt-0.5">
          <SourceRefList
            refs={citations}
            sections={sections}
            onInspectPage={onInspectPage}
          />
        </div>
      )}

      {isLatest && (
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          {structured.follow_up_suggestions.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {structured.follow_up_suggestions.slice(0, 3).map((sug) => (
                <button
                  key={sug}
                  type="button"
                  disabled={askingAI}
                  onClick={() => onFollowUpClick(sug)}
                  className="cursor-pointer rounded-full border border-[#ded8ca] bg-white px-2.5 py-0.5 text-[10px] text-[#4d5247] hover:border-[#b85d38] hover:text-[#1f241d] disabled:opacity-50"
                >
                  {sug}
                </button>
              ))}
            </div>
          ) : (
            <span />
          )}

          {onRegenerate && (
            <button
              type="button"
              disabled={askingAI}
              onClick={onRegenerate}
              className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-white px-2 py-0.5 font-mono text-[10px] text-[#5c6155] hover:border-[#b85d38] hover:text-[#1f241d] disabled:opacity-50"
              title="Regenerate response in current teaching mode"
            >
              <RotateCcw className="h-3 w-3" />
              <span>Regenerate</span>
            </button>
          )}
        </div>
      )}
    </div>
  )
}

export function TutorPanel({
  document,
  curriculumId = null,
  lesson,
  activeTopic,
  sections,
  frames,
  activeStepIndex,
  generating,
  onSelectTopic,
  onSelectStep,
  onInspectPage,
  onFocusRegenerate,
}: TutorPanelProps) {
  const [followUp, setFollowUp] = useState('')
  const [submittedQuery, setSubmittedQuery] = useState('')
  const [askingAI, setAskingAI] = useState(false)
  const [teachingMode, setTeachingMode] = useState<TeachingMode>('step_by_step')
  const [qaError, setQaError] = useState('')
  const [failedPromptDraft, setFailedPromptDraft] = useState<{
    content: string
    clientRequestId: string
  } | null>(null)

  // Persistent conversation state (falls back cleanly when Day 8 API not mocked in Day 5 tests)
  const [conversationsSupported, setConversationsSupported] = useState<boolean>(true)
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [loadingConversations, setLoadingConversations] = useState<boolean>(false)

  // Rename & delete inline UI states
  const [editingTitle, setEditingTitle] = useState(false)
  const [titleDraft, setTitleDraft] = useState('')
  const [confirmingDelete, setConfirmingDelete] = useState(false)

  // Fallback legacy state used only if `/conversations` returns 404 (e.g., isolated Day 5 test harness)
  const [legacyAnswer, setLegacyAnswer] = useState<GroundedAnswerResponse | null>(null)
  const [legacyHistory, setLegacyHistory] = useState<ConversationTurn[]>([])

  const abortRef = useRef<AbortController | null>(null)

  const refreshConversations = useCallback(
    async (selectId?: string | null) => {
      setLoadingConversations(true)
      const res = await listDocumentConversations(document.document_id)
      setConversationsSupported(res.supported)
      if (!res.supported) {
        setConversations([])
        setActiveConversationId(null)
        setMessages([])
        setLoadingConversations(false)
        return
      }
      setConversations(res.conversations)
      const chosenId =
        selectId !== undefined
          ? selectId
          : res.conversations[0]?.id ?? null

      if (chosenId) {
        try {
          const detail = await getConversation(chosenId)
          setActiveConversationId(detail.id)
          setMessages(detail.messages)
          setTeachingMode(detail.teaching_mode)
        } catch {
          setActiveConversationId(null)
          setMessages([])
        }
      } else {
        setActiveConversationId(null)
        setMessages([])
      }
      setLoadingConversations(false)
    },
    [document.document_id],
  )

  useEffect(() => {
    setQaError('')
    setFailedPromptDraft(null)
    setSubmittedQuery('')
    setLegacyAnswer(null)
    setLegacyHistory([])
    setEditingTitle(false)
    setConfirmingDelete(false)
    void refreshConversations()
  }, [document.document_id, refreshConversations])

  const activeConversation = useMemo(
    () => conversations.find((c) => c.id === activeConversationId) ?? null,
    [conversations, activeConversationId],
  )

  const lessonMismatch = Boolean(
    conversationsSupported &&
      activeConversation &&
      activeConversation.lesson_id &&
      activeConversation.lesson_id !== lesson.lesson_id,
  )

  const queryMatches = useMemo(() => {
    const q = submittedQuery.trim().toLowerCase()
    if (!q) return { matchingPages: [] as number[], matchingTopics: [] as LessonTopic[] }

    const matchingPages = document.pages
      .filter((page) => page.text.toLowerCase().includes(q))
      .map((page) => page.page_number)
      .slice(0, 6)

    const matchingTopics = lesson.topics.filter((topic) =>
      `${topic.title} ${topic.summary} ${topic.supplementary_guidance} ${topic.key_concepts
        .map((c) => `${c.term} ${c.source_definition} ${c.teacher_explanation}`)
        .join(' ')}`
        .toLowerCase()
        .includes(q),
    )

    return { matchingPages, matchingTopics }
  }, [submittedQuery, document.pages, lesson.topics])

  function handleLocalLookup() {
    if (!followUp.trim()) return
    setSubmittedQuery(followUp.trim())
  }

  async function handleSelectConversation(convId: string) {
    setEditingTitle(false)
    setConfirmingDelete(false)
    setQaError('')
    setFailedPromptDraft(null)
    try {
      const detail = await getConversation(convId)
      setActiveConversationId(detail.id)
      setMessages(detail.messages)
      setTeachingMode(detail.teaching_mode)
    } catch (err) {
      setQaError(err instanceof Error ? err.message : 'Failed to load conversation.')
    }
  }

  async function handleStartNewConversation(scopeToCurrentLesson = true) {
    setEditingTitle(false)
    setConfirmingDelete(false)
    setQaError('')
    setFailedPromptDraft(null)
    if (!conversationsSupported) return
    try {
      const created = await createConversation({
        document_id: document.document_id,
        curriculum_id: scopeToCurrentLesson ? curriculumId : null,
        lesson_id: scopeToCurrentLesson ? lesson.lesson_id : null,
        topic_id: scopeToCurrentLesson ? activeTopic.id : null,
        teaching_mode: teachingMode,
      })
      setConversations((prev) => [created, ...prev])
      setActiveConversationId(created.id)
      setMessages([])
    } catch (err) {
      setQaError(err instanceof Error ? err.message : 'Failed to create conversation.')
    }
  }

  async function handleSwitchTeachingMode(mode: TeachingMode) {
    setTeachingMode(mode)
    if (conversationsSupported && activeConversationId) {
      try {
        const updated = await updateConversation(activeConversationId, { teaching_mode: mode })
        setConversations((prev) =>
          prev.map((c) => (c.id === updated.id ? updated : c)),
        )
      } catch {
        // Mode still passes explicitly on next message turn
      }
    }
  }

  async function handleSaveRename() {
    if (!activeConversationId || !titleDraft.trim()) return
    try {
      const updated = await updateConversation(activeConversationId, {
        title: titleDraft.trim(),
      })
      setConversations((prev) => prev.map((c) => (c.id === updated.id ? updated : c)))
      setEditingTitle(false)
    } catch (err) {
      setQaError(err instanceof Error ? err.message : 'Failed to rename conversation.')
    }
  }

  async function handleConfirmDelete() {
    if (!activeConversationId) return
    try {
      const deletingId = activeConversationId
      await deleteConversation(deletingId)
      const remaining = conversations.filter((c) => c.id !== deletingId)
      setConversations(remaining)
      setConfirmingDelete(false)
      if (remaining[0]) {
        await handleSelectConversation(remaining[0].id)
      } else {
        setActiveConversationId(null)
        setMessages([])
      }
    } catch (err) {
      setQaError(err instanceof Error ? err.message : 'Failed to delete conversation.')
    }
  }

  function handleStopGeneration() {
    if (abortRef.current) {
      abortRef.current.abort()
      abortRef.current = null
    }
  }

  async function runGroundedAsk(
    overrideQuestion?: string,
    reuseClientRequestId?: string,
  ) {
    const q = (overrideQuestion ?? followUp).trim()
    if (!q || askingAI) return

    const reqId = reuseClientRequestId ?? makeClientRequestId()
    const controller = new AbortController()
    abortRef.current = controller

    setAskingAI(true)
    setQaError('')
    setFailedPromptDraft({ content: q, clientRequestId: reqId })

    try {
      if (!conversationsSupported) {
        const response = await askDocumentQuestion(
          {
            document_id: document.document_id,
            question: q,
            lesson_id: lesson.lesson_id,
            topic_id: activeTopic.id,
            teaching_mode: teachingMode,
            conversation_history: legacyHistory,
          },
          controller.signal,
        )
        setLegacyAnswer(response)
        setLegacyHistory((prev) =>
          [
            ...prev,
            { role: 'user' as const, content: q },
            { role: 'assistant' as const, content: response.main_explanation },
          ].slice(-6),
        )
        setFailedPromptDraft(null)
        return
      }

      let targetConvId = activeConversationId
      if (!targetConvId) {
        const created = await createConversation({
          document_id: document.document_id,
          curriculum_id: curriculumId,
          lesson_id: lesson.lesson_id,
          topic_id: activeTopic.id,
          teaching_mode: teachingMode,
        })
        targetConvId = created.id
        setActiveConversationId(created.id)
        setConversations((prev) => [created, ...prev])
      }

      const turn = await sendConversationMessage(
        targetConvId,
        {
          content: q,
          teaching_mode: teachingMode,
          lesson_id: lesson.lesson_id,
          topic_id: activeTopic.id,
          client_request_id: reqId,
        },
        controller.signal,
      )

      setMessages((prev) => [...prev, turn.user_message, turn.assistant_message])
      setConversations((prev) => {
        const filtered = prev.filter((c) => c.id !== turn.conversation.id)
        return [turn.conversation, ...filtered]
      })
      setFollowUp('')
      setFailedPromptDraft(null)
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setQaError('Generation stopped. You can edit your question or try again.')
      } else {
        setQaError(
          err instanceof Error
            ? err.message
            : 'Failed to retrieve a grounded explanation from the AI provider.',
        )
      }
    } finally {
      abortRef.current = null
      setAskingAI(false)
    }
  }

  async function handleRegenerateLast() {
    if (!activeConversationId || askingAI) return
    const controller = new AbortController()
    abortRef.current = controller
    setAskingAI(true)
    setQaError('')
    try {
      const turn = await regenerateConversationResponse(
        activeConversationId,
        teachingMode,
        controller.signal,
      )
      setMessages((prev) =>
        prev.map((m) =>
          m.id === turn.assistant_message.id ? turn.assistant_message : m,
        ),
      )
      setConversations((prev) => {
        const filtered = prev.filter((c) => c.id !== turn.conversation.id)
        return [turn.conversation, ...filtered]
      })
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setQaError('Regeneration stopped.')
      } else {
        setQaError(
          err instanceof Error ? err.message : 'Failed to regenerate response.',
        )
      }
    } finally {
      abortRef.current = null
      setAskingAI(false)
    }
  }

  function handleAskSubmit(event: FormEvent) {
    event.preventDefault()
    void runGroundedAsk()
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      if (followUp.trim() && !askingAI) {
        void runGroundedAsk()
      }
    }
  }

  const starterQuestions = useMemo(() => {
    const cleanTitle = activeTopic.title.replace(/^\d+\.\s*/, '')
    return [
      `Explain ${cleanTitle} in simple terms.`,
      `Why is ${cleanTitle} important in this PDF?`,
      `Show a key equation or example for ${cleanTitle}.`,
    ]
  }, [activeTopic.title])

  const lastAssistantId = useMemo(() => {
    const assts = messages.filter((m) => m.role === 'assistant')
    return assts[assts.length - 1]?.id ?? null
  }, [messages])

  const legacyStructured: TutorStructuredMessage | null = useMemo(() => {
    if (!legacyAnswer) return null
    return {
      grounding_status: legacyAnswer.grounding_status,
      teaching_mode: legacyAnswer.teaching_mode ?? teachingMode,
      main_explanation: legacyAnswer.main_explanation,
      steps: legacyAnswer.steps ?? [],
      supplementary_explanation: legacyAnswer.supplementary_explanation,
      document_evidence_summary: legacyAnswer.document_evidence_summary,
      key_concepts: legacyAnswer.key_concepts,
      equations: legacyAnswer.equations,
      examples: legacyAnswer.examples,
      key_takeaways: legacyAnswer.key_takeaways ?? [],
      check_question: legacyAnswer.check_question ?? '',
      follow_up_resolution: legacyAnswer.follow_up_resolution ?? '',
      follow_up_suggestions: legacyAnswer.follow_up_suggestions,
      retrieval: legacyAnswer.retrieval,
      provider: legacyAnswer.provider,
      model: legacyAnswer.model,
      latency_ms: legacyAnswer.latency_ms,
      fallback_used: legacyAnswer.fallback_used,
    }
  }, [legacyAnswer, teachingMode])

  return (
    <aside
      aria-label="AI Tutor and Lesson Navigation"
      className="flex flex-col gap-4"
    >
      {/* Active Tutor Explanation Card */}
      <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_14px_38px_rgba(45,42,33,0.05)]">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[#ece7dc] pb-3">
          <div>
            <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#b85d38] uppercase">
              AI TUTOR EXPLANATION
            </p>
            <h3 className="mt-1 mb-0 font-serif text-lg font-medium text-[#1f241d]">
              How we approach this concept
            </h3>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full bg-[#f4f1e8] px-2.5 py-1 font-mono text-[10px] text-[#5c6155]">
            <Clock className="h-3 w-3" />
            {activeTopic.estimated_minutes} min
          </span>
        </div>

        <div className="space-y-3 text-xs leading-relaxed text-[#3c4037]">
          <div className="rounded-xl border border-[#e9e4d7] bg-[#f8f6f0] p-3.5">
            <span className="flex items-center gap-1.5 font-mono text-[10px] text-[#436b4f] uppercase">
              <Compass className="h-3.5 w-3.5" />
              Pedagogical Strategy · {activeTopic.teaching_strategy.approach.replace(/_/g, ' ')}
            </span>
            <p className="mt-1.5 mb-0">{activeTopic.teaching_strategy.rationale}</p>
          </div>

          {activeTopic.supplementary_guidance && (
            <div className="rounded-xl border border-[#e7d8c2] bg-[#faf3e6] p-3.5 text-[#5a4229]">
              <span className="flex items-center gap-1.5 font-mono text-[10px] text-[#9b5b2a] uppercase">
                <Lightbulb className="h-3.5 w-3.5" />
                Teacher Note (Supplementary)
              </span>
              <p className="mt-1.5 mb-0">{activeTopic.supplementary_guidance}</p>
            </div>
          )}

          {activeTopic.source_refs.length > 0 && (
            <div className="pt-1">
              <span className="mb-1.5 block font-mono text-[10px] text-[#7a7e72] uppercase">
                Grounded PDF References
              </span>
              <SourceRefList
                refs={activeTopic.source_refs}
                sections={sections}
                onInspectPage={onInspectPage}
              />
            </div>
          )}
        </div>
      </section>

      {/* Interactive Persistent Conversation & Tutor Card */}
      <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_14px_38px_rgba(45,42,33,0.05)]">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#7a7e72] uppercase">
              ASK OR INTERRUPT · INTERACTIVE TUTOR
            </p>
            <h3 className="mt-1 mb-0 font-serif text-base font-medium text-[#1f241d]">
              Ask a follow-up question
            </h3>
          </div>

          {conversationsSupported && (
            <button
              type="button"
              disabled={askingAI}
              onClick={() => void handleStartNewConversation(true)}
              className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#ded8ca] bg-[#f6f3eb] px-2.5 py-1 text-[11px] font-medium text-[#2d3129] hover:border-[#b85d38] disabled:opacity-50"
            >
              <MessageSquarePlus className="h-3.5 w-3.5 text-[#b85d38]" />
              <span>New Chat</span>
            </button>
          )}
        </div>

        {/* Conversation Switcher, Rename & Confirmation Delete */}
        {conversationsSupported && conversations.length > 0 && (
          <div className="mt-3 space-y-2 rounded-xl border border-[#e8e3d6] bg-[#f8f6f0] p-2.5">
            {editingTitle ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <input
                  type="text"
                  aria-label="Rename conversation title"
                  value={titleDraft}
                  onChange={(e) => setTitleDraft(e.target.value)}
                  className="min-w-0 flex-1 rounded-lg border border-[#b85d38] bg-white px-2.5 py-1 text-xs text-[#1f241d] focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => void handleSaveRename()}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-[#2d3b31] px-2.5 py-1 text-[11px] font-medium text-white"
                >
                  <Check className="h-3 w-3" />
                  Save
                </button>
                <button
                  type="button"
                  onClick={() => setEditingTitle(false)}
                  className="inline-flex cursor-pointer items-center rounded-lg border border-[#ded8ca] bg-white px-2 py-1 text-[11px] text-[#5c6155]"
                >
                  Cancel
                </button>
              </div>
            ) : confirmingDelete ? (
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#8f2e24]">
                <span className="font-medium">Delete this conversation permanently?</span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => void handleConfirmDelete()}
                    className="cursor-pointer rounded-lg bg-[#9c3227] px-2.5 py-1 text-[11px] font-medium text-white"
                  >
                    Confirm Delete
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmingDelete(false)}
                    className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] text-[#4d5247]"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex items-center gap-1.5">
                <select
                  aria-label="Select conversation"
                  value={activeConversationId ?? ''}
                  disabled={loadingConversations || askingAI}
                  onChange={(e) => {
                    if (e.target.value) void handleSelectConversation(e.target.value)
                  }}
                  className="min-w-0 flex-1 rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-xs text-[#1f241d]"
                >
                  {conversations.map((conv) => (
                    <option key={conv.id} value={conv.id}>
                      {conv.title} ({conv.message_count})
                    </option>
                  ))}
                </select>

                {activeConversation && (
                  <>
                    <button
                      type="button"
                      aria-label="Rename conversation"
                      onClick={() => {
                        setTitleDraft(activeConversation.title)
                        setEditingTitle(true)
                      }}
                      className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white p-1.5 text-[#5c6155] hover:border-[#b85d38] hover:text-[#1f241d]"
                      title="Rename conversation"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      aria-label="Delete conversation"
                      onClick={() => setConfirmingDelete(true)}
                      className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white p-1.5 text-[#5c6155] hover:border-[#9c3227] hover:text-[#9c3227]"
                      title="Delete conversation"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </>
                )}
              </div>
            )}

            {lessonMismatch && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#e7d8c2] bg-[#faf3e6] px-2.5 py-1.5 text-[11px] text-[#5a4229]">
                <span>Switched lesson — keep this chat or start one for the new lesson.</span>
                <button
                  type="button"
                  onClick={() => void handleStartNewConversation(true)}
                  className="cursor-pointer rounded bg-[#b85d38] px-2 py-0.5 text-[10px] font-medium text-white hover:bg-[#9c4c2b]"
                >
                  Start for this lesson
                </button>
              </div>
            )}
          </div>
        )}

        {/* Selectable Teaching Mode Pills */}
        <div className="mt-3">
          <span className="mb-1.5 block font-mono text-[10px] text-[#787c70] uppercase">
            Teaching Mode
          </span>
          <div
            role="radiogroup"
            aria-label="Teaching mode"
            className="grid grid-cols-2 gap-1.5"
          >
            {TEACHING_MODES.map((m) => {
              const selected = teachingMode === m.value
              return (
                <button
                  key={m.value}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  disabled={askingAI}
                  onClick={() => void handleSwitchTeachingMode(m.value)}
                  className={`cursor-pointer rounded-lg border px-2.5 py-1.5 text-left transition-colors ${
                    selected
                      ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                      : 'border-[#ded8ca] bg-[#f8f6f0] text-[#3c4036] hover:border-[#b85d38]'
                  }`}
                  title={m.hint}
                >
                  <span className="block text-[11px] font-medium leading-tight">
                    {m.label}
                  </span>
                </button>
              )
            })}
          </div>
        </div>

        {/* Conversation Message Thread or Helpful Starter Empty State */}
        {conversationsSupported && messages.length > 0 && (
          <div
            aria-label="Tutor conversation messages"
            className="mt-3 max-h-[420px] space-y-2.5 overflow-y-auto pr-1"
          >
            {messages.map((msg) =>
              msg.role === 'user' ? (
                <div
                  key={msg.id}
                  className="ml-6 rounded-xl border border-[#cfd9cf] bg-[#edf2ed] px-3.5 py-2.5 text-xs text-[#1f241d]"
                >
                  <span className="block font-mono text-[9px] text-[#436b4f] uppercase">
                    You · {modeLabel(msg.teaching_mode)}
                  </span>
                  <p className="mt-0.5 mb-0 whitespace-pre-wrap leading-relaxed">
                    {msg.content}
                  </p>
                </div>
              ) : (
                <div key={msg.id} className="mr-2">
                  {msg.structured_response ? (
                    <TutorResponseCard
                      structured={msg.structured_response}
                      citations={msg.citations}
                      sections={sections}
                      isLatest={msg.id === lastAssistantId}
                      askingAI={askingAI}
                      onInspectPage={onInspectPage}
                      onFollowUpClick={(sug) => {
                        setFollowUp(sug)
                        void runGroundedAsk(sug)
                      }}
                      onRegenerate={() => void handleRegenerateLast()}
                    />
                  ) : (
                    <div className="rounded-xl border border-[#dcd6c7] bg-[#f8f6f0] p-3 text-xs text-[#1f241d]">
                      <p className="m-0 leading-relaxed">{msg.content}</p>
                    </div>
                  )}
                </div>
              ),
            )}
          </div>
        )}

        {/* Legacy Day 5 single-turn answer fallback (for isolated Day 5 test mocks) */}
        {!conversationsSupported && legacyStructured && legacyAnswer && (
          <div className="mt-3">
            <TutorResponseCard
              structured={legacyStructured}
              citations={legacyAnswer.source_refs}
              sections={sections}
              isLatest={true}
              askingAI={askingAI}
              onInspectPage={onInspectPage}
              onFollowUpClick={(sug) => {
                setFollowUp(sug)
                void runGroundedAsk(sug)
              }}
            />
          </div>
        )}

        {/* Helpful empty state with example starter questions */}
        {((conversationsSupported && messages.length === 0) ||
          (!conversationsSupported && !legacyStructured)) && (
          <div className="mt-3 rounded-xl border border-dashed border-[#dcd6c7] bg-[#f8f6f0]/70 p-3">
            <span className="block font-mono text-[9px] text-[#787c70] uppercase">
              Starter Prompts for This Topic
            </span>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {starterQuestions.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={askingAI}
                  onClick={() => {
                    setFollowUp(q)
                    void runGroundedAsk(q)
                  }}
                  className="cursor-pointer rounded-full border border-[#ded8ca] bg-white px-2.5 py-1 text-left text-[10px] text-[#3c4036] hover:border-[#b85d38] hover:text-[#1f241d]"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Error & Retry Recovery */}
        {qaError && (
          <div
            role="alert"
            className="mt-3 rounded-xl border border-[#e3c3be] bg-[#fbefed] p-3 text-xs text-[#8f2e24]"
          >
            <div className="flex items-start gap-2">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#9c3227]" />
              <div className="min-w-0 flex-1">
                <p className="m-0 leading-relaxed">{qaError}</p>
                {!askingAI && (failedPromptDraft || followUp.trim()) && (
                  <button
                    type="button"
                    onClick={() =>
                      void runGroundedAsk(
                        failedPromptDraft?.content ?? followUp,
                        failedPromptDraft?.clientRequestId,
                      )
                    }
                    className="mt-2 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-white px-2.5 py-1 text-[11px] font-medium text-[#7c231a] hover:bg-[#f7dedb]"
                  >
                    <RefreshCw className="h-3 w-3" />
                    <span>Retry Answer</span>
                  </button>
                )}
              </div>
              <button
                type="button"
                aria-label="Dismiss error"
                onClick={() => setQaError('')}
                className="cursor-pointer rounded p-0.5 text-[#9c3227] hover:bg-[#f7dedb]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}

        {/* Multiline Composer (Enter sends, Shift+Enter newline) + Stop */}
        <form onSubmit={handleAskSubmit} className="mt-3 space-y-2.5">
          <div className="relative">
            <textarea
              rows={2}
              aria-label="Ask a follow-up question"
              value={followUp}
              onChange={(e) => setFollowUp(e.target.value)}
              onKeyDown={handleComposerKeyDown}
              placeholder="Ask anything or follow up (Enter to send, Shift+Enter for newline)…"
              className="w-full resize-y rounded-xl border border-[#ded8ca] bg-[#f8f6f0] py-2 pr-3 pl-9 text-xs text-[#1f241d] placeholder:text-[#8d9084] focus:border-[#b85d38] focus:bg-white focus:outline-none"
            />
            <MessageSquarePlus className="pointer-events-none absolute top-2.5 left-3 h-3.5 w-3.5 text-[#8d9084]" />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="submit"
              disabled={!followUp.trim() || askingAI}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] disabled:cursor-not-allowed disabled:opacity-45"
            >
              {askingAI ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Thinking…</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-3.5 w-3.5 text-[#f2a679]" />
                  <span>Ask AI Tutor</span>
                </>
              )}
            </button>

            {askingAI && (
              <button
                type="button"
                onClick={handleStopGeneration}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-[#fbefed] px-2.5 py-1.5 text-xs font-medium text-[#8f2e24] hover:bg-[#f7dedb]"
              >
                <Square className="h-3 w-3 fill-current" />
                <span>Stop</span>
              </button>
            )}

            <button
              type="button"
              disabled={!followUp.trim()}
              onClick={handleLocalLookup}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#ded8ca] bg-[#f6f3eb] px-3 py-1.5 text-xs font-medium text-[#2d3129] hover:border-[#2d3b31]/40 disabled:cursor-not-allowed disabled:opacity-45"
            >
              <Search className="h-3.5 w-3.5" />
              <span>Find in Lesson & PDF</span>
            </button>

            <button
              type="button"
              disabled={!followUp.trim() || generating}
              onClick={() => void onFocusRegenerate(followUp.trim())}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#ded8ca] bg-white px-3 py-1.5 text-xs font-medium text-[#4d5247] hover:border-[#b85d38] disabled:cursor-not-allowed disabled:opacity-45"
            >
              <span>{generating ? 'Updating lesson…' : 'Refocus Lesson'}</span>
            </button>
          </div>
        </form>

        {submittedQuery && (
          <div className="mt-3 rounded-xl border border-[#e7e2d5] bg-[#f8f6f0] p-3 text-xs">
            <p className="m-0 font-medium text-[#1f241d]">
              Grounded lookup for &ldquo;{submittedQuery}&rdquo;:
            </p>
            {queryMatches.matchingTopics.length === 0 &&
            queryMatches.matchingPages.length === 0 ? (
              <p className="mt-1 mb-0 text-[11px] text-[#696d61]">
                No direct keyword match in the current text—click{' '}
                <strong>Refocus Lesson</strong> to ask Gemini to rebuild this learning path
                around your question.
              </p>
            ) : (
              <div className="mt-2 space-y-2">
                {queryMatches.matchingTopics.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {queryMatches.matchingTopics.map((topic) => (
                      <button
                        key={topic.id}
                        type="button"
                        onClick={() => onSelectTopic(topic.id)}
                        className="cursor-pointer rounded-md border border-[#d9d2c3] bg-white px-2 py-1 text-[11px] text-[#2d3b31] hover:border-[#b85d38]"
                      >
                        Jump to: {topic.title}
                      </button>
                    ))}
                  </div>
                )}
                {queryMatches.matchingPages.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-[10px] text-[#7a7e72]">PDF matches:</span>
                    {queryMatches.matchingPages.map((pg) => (
                      <button
                        key={pg}
                        type="button"
                        onClick={() => onInspectPage(pg)}
                        className="cursor-pointer rounded-full border border-[#d9d2c3] bg-[#f4efe4] px-2 py-0.5 font-mono text-[10px] text-[#5c5345] hover:border-[#b85d38]"
                      >
                        p. {pg}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        <p className="mt-2.5 mb-0 font-mono text-[10px] text-[#8a8d82]">
          Explanations are grounded in extracted SQLite PDF pages with traceable source citations.
        </p>
      </section>

      {/* Topic & Step Navigation Rail */}
      <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_14px_38px_rgba(45,42,33,0.05)]">
        <div className="mb-3 flex items-center justify-between">
          <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#7a7e72] uppercase">
            LESSON SEQUENCE ({lesson.topics.length} TOPICS)
          </p>
        </div>

        <ul className="m-0 space-y-1.5 pl-0 list-none">
          {lesson.topics.map((topic, idx) => {
            const isSelected = topic.id === activeTopic.id
            return (
              <li key={topic.id}>
                <button
                  type="button"
                  onClick={() => onSelectTopic(topic.id)}
                  className={`flex w-full cursor-pointer items-start justify-between gap-2 rounded-xl border px-3 py-2 text-left transition-colors ${
                    isSelected
                      ? 'border-[#2d3b31] bg-[#eef2ee] text-[#1f241d]'
                      : 'border-[#ebe6da] bg-white text-[#4d5247] hover:border-[#cfc7b5]'
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <span className="font-mono text-[10px] text-[#8a8d82]">
                      0{idx + 1} · {topic.estimated_minutes} min
                    </span>
                    <p className="m-0 truncate text-xs font-medium">{topic.title}</p>
                  </div>
                </button>

                {isSelected && frames.length > 1 && (
                  <div className="mt-1.5 ml-3 space-y-1 border-l border-[#ded8ca] pl-2.5">
                    {frames.map((frame, stepIdx) => (
                      <button
                        key={frame.id}
                        type="button"
                        onClick={() => onSelectStep(stepIdx)}
                        className={`block w-full cursor-pointer truncate rounded-lg px-2 py-1 text-left text-[11px] transition-colors ${
                          stepIdx === activeStepIndex
                            ? 'bg-[#b85d38]/12 font-semibold text-[#9a4624]'
                            : 'text-[#696d61] hover:bg-[#f4f1e8] hover:text-[#1f241d]'
                        }`}
                      >
                        {stepIdx + 1}. {frame.title}
                      </button>
                    ))}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      </section>
    </aside>
  )
}
