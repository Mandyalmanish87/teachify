import { useState, type FormEvent } from 'react'
import {
  ArrowRight,
  BookOpen,
  FileText,
  FileUp,
  MessageSquareText,
  NotebookPen,
  Pencil,
  Sigma,
  Sparkles,
} from 'lucide-react'
import type { ComposerMode, DocumentWithLessonCount, SubjectShortcut } from '../../types/dashboard'
import type { DocumentDetail } from '../../types/document'
import { UploadPanel } from '../UploadPanel'

interface QuestionComposerProps {
  documents: DocumentWithLessonCount[]
  selectedDocId: string
  uploading: boolean
  uploadProgress?: number | null
  maxUploadMb?: number
  uploadError: string
  lastUploaded?: DocumentDetail | null
  onSelectDocId: (documentId: string) => void
  onStartLearning: (params: {
    question: string
    mode: ComposerMode
    documentId: string | null
  }) => void
  onUploadPdf: (file: File) => Promise<DocumentDetail | null>
  onOpenUploadedDocument: (documentId: string) => void
  onDismissUploadSuccess: () => void
}

const SUBJECT_SHORTCUTS: Array<{
  subject: SubjectShortcut
  sampleQuestion: string
}> = [
  {
    subject: 'Mathematics',
    sampleQuestion: 'Walk through intuition, key equations, and worked examples for eigenvalues.',
  },
  {
    subject: 'Physics',
    sampleQuestion: 'Explain fundamental laws step by step using diagrams and physical units.',
  },
  {
    subject: 'Chemistry',
    sampleQuestion: 'Break down reaction mechanisms, equilibrium shifts, and problem-solving steps.',
  },
  {
    subject: 'Biology',
    sampleQuestion: 'Illustrate core cellular processes cleanly with cause-and-effect steps.',
  },
  {
    subject: 'Computer Science',
    sampleQuestion: 'Explain the algorithm or circuit system from first principles with trace examples.',
  },
]

export function QuestionComposer({
  documents,
  selectedDocId,
  uploading,
  uploadProgress = null,
  maxUploadMb = 30,
  uploadError,
  lastUploaded = null,
  onSelectDocId,
  onStartLearning,
  onUploadPdf,
  onOpenUploadedDocument,
  onDismissUploadSuccess,
}: QuestionComposerProps) {
  const [question, setQuestion] = useState('')
  const [mode, setMode] = useState<ComposerMode>('topic')
  const [studyIntent, setStudyIntent] = useState<'explain' | 'exam' | 'homework'>('explain')
  const [showUploadTray, setShowUploadTray] = useState(false)

  const selectedDoc =
    documents.find((doc) => doc.document_id === selectedDocId) ?? documents[0] ?? null

  const suggestedPrompts = selectedDoc
    ? [
        `Walk through key derivations and examples in ${selectedDoc.metadata.title || selectedDoc.filename}`,
        `Break down core equations step by step from ${selectedDoc.metadata.title || selectedDoc.filename}`,
        'Focus on worked examples with exact page references',
      ]
    : [
        'Explain voltage-divider biasing and Q-point stability step by step',
        'Derive key formulas cleanly with visual analogies and worked checks',
        'Prepare an exam revision path from my uploaded lecture notes',
      ]

  const useCases = [
    {
      title: 'Explain a Concept',
      description: 'Step by step, with a visual whiteboard',
      icon: MessageSquareText,
      prompt: suggestedPrompts[0],
      mode: 'topic' as const,
    },
    {
      title: 'Understand a PDF',
      description: 'Turn your notes into clear lessons',
      icon: FileText,
      prompt: selectedDoc
        ? suggestedPrompts[1]
        : 'Explain the main ideas in my PDF and cite the source pages.',
      mode: 'document' as const,
    },
    {
      title: 'Solve & Learn',
      description: 'Work through a problem with explanations',
      icon: Sigma,
      prompt: 'Walk me through a representative problem step by step, explain each choice, and check the final answer.',
      mode: 'topic' as const,
    },
    {
      title: 'Make Revision Notes',
      description: 'Create a concise exam revision path',
      icon: NotebookPen,
      prompt: selectedDoc
        ? 'Prepare an exam revision path from my uploaded notes with key ideas and page references.'
        : suggestedPrompts[2],
      mode: selectedDoc ? 'document' as const : 'topic' as const,
    },
  ]

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!selectedDoc && !question.trim()) {
      setShowUploadTray(true)
      return
    }
    if (!selectedDoc) {
      setShowUploadTray(true)
      return
    }
    onStartLearning({
      question: question.trim(),
      mode,
      documentId: selectedDoc?.document_id ?? null,
    })
  }

  return (
    <div className="als-composer-wrap mx-auto w-full max-w-[780px]">
      <form
        onSubmit={handleSubmit}
        className="als-composer rounded-2xl border border-[#ded8ca] bg-[#fcfbf7] p-4 shadow-[0_22px_54px_rgba(45,42,33,0.08)] sm:p-5"
      >
        <div className="als-study-modes" role="group" aria-label="Choose a learning mode">
          {([
            ['explain', 'Explain & Learn', 'Let’s make this idea click.'],
            ['exam', 'Exam Prep', 'Build a focused revision path.'],
            ['homework', 'Homework Help', 'Untangle this one step at a time.'],
          ] as const).map(([intent, label, prompt]) => (
            <button key={intent} type="button" aria-pressed={studyIntent === intent} className={studyIntent === intent ? 'is-selected' : ''} onClick={() => {
              setStudyIntent(intent)
              setQuestion((current) => current || (intent === 'exam' ? 'Help me prepare for my next exam with the key ideas, a worked example, and practice questions.' : intent === 'homework' ? 'Help me understand how to approach this homework problem, step by step.' : 'Explain this idea with a clear picture and a worked example.'))
              setMode(intent === 'exam' && selectedDoc ? 'document' : 'topic')
            }}>
              <span>{intent === 'explain' ? <BookOpen size={18}/> : intent === 'exam' ? <NotebookPen size={18}/> : <Pencil size={18}/>}</span>
              <strong>{label}</strong><small>{prompt}</small>
            </button>
          ))}
        </div>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 als-composer-source-mode">
          <div
            role="group"
            aria-label="Learning focus mode"
            className="inline-flex rounded-full border border-[#e3ddd0] bg-[#f4f1e8] p-0.5"
          >
            <button
              type="button"
              onClick={() => setMode('topic')}
              className={`cursor-pointer rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                mode === 'topic'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#5a5e53] hover:text-[#1f241d]'
              }`}
            >
              Concept & Whiteboard
            </button>
            <button
              type="button"
              onClick={() => setMode('document')}
              className={`cursor-pointer rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                mode === 'document'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#5a5e53] hover:text-[#1f241d]'
              }`}
            >
              From My PDF
            </button>
          </div>

          <button
            type="button"
            aria-expanded={showUploadTray}
            onClick={() => setShowUploadTray((prev) => !prev)}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#ded8ca] bg-[#f6f3eb] px-3 py-1 text-xs font-medium text-[#3b4035] transition-colors hover:border-[#b85d38]/60 hover:bg-[#efeae0]"
          >
            <FileUp className="h-3.5 w-3.5 text-[#b85d38]" />
            <span>{showUploadTray ? 'Hide PDF Upload' : 'Upload PDF / Notes'}</span>
          </button>
        </div>

        <label htmlFor="home-question-input" className="sr-only">
          What would you like to understand today?
        </label>
        <textarea
          id="home-question-input"
          rows={3}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              handleSubmit(e as unknown as FormEvent)
            }
          }}
          placeholder="What would you like to understand today?"
          className="w-full resize-none border-0 bg-transparent px-1 py-1 text-base leading-relaxed text-[#1f241d] placeholder:text-[#8d9084] focus:outline-none sm:text-lg"
        />

        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[#ece7dc] pt-3">
          <div className="flex min-w-0 flex-wrap items-center gap-2 text-xs text-[#5d6156]">
            {documents.length > 0 ? (
              <label className="inline-flex min-w-0 items-center gap-1.5 rounded-lg border border-[#e3ddd0] bg-[#f6f3eb] px-2.5 py-1.5">
                <BookOpen className="h-3.5 w-3.5 shrink-0 text-[#436b4f]" />
                <span className="sr-only">Source PDF</span>
                <select
                  aria-label="Source PDF for lesson"
                  value={selectedDoc?.document_id ?? ''}
                  onChange={(e) => onSelectDocId(e.target.value)}
                  className="max-w-[230px] truncate border-0 bg-transparent font-mono text-[11px] text-[#292d25] focus:outline-none"
                >
                  {documents.map((doc) => (
                    <option key={doc.document_id} value={doc.document_id}>
                      {doc.metadata.title || doc.filename} ({doc.page_count}p)
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <span className="font-mono text-[11px] text-[#7c7f73]">
                Attach a PDF to ground whiteboard explanations in your material.
              </span>
            )}
          </div>

          <button
            type="submit"
            disabled={uploading}
            className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-xl bg-[#2d3b31] px-5 py-2.5 text-sm font-medium text-[#fcfbf7] transition-colors hover:bg-[#212b24] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Sparkles className="h-4 w-4 text-[#f2a679]" />
            <span>Start Learning</span>
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </form>

      {showUploadTray && (
        <div className="mt-4 text-left">
          <UploadPanel
            busy={uploading}
            progress={uploadProgress}
            maxUploadMb={maxUploadMb}
            error={uploadError}
            lastUploaded={lastUploaded}
            onUpload={onUploadPdf}
            onOpenDocument={(docId) => {
              setShowUploadTray(false)
              onOpenUploadedDocument(docId)
            }}
            onDismissSuccess={onDismissUploadSuccess}
          />
        </div>
      )}

      <section className="als-use-cases" aria-label="Popular use cases">
        <div className="als-use-cases-heading"><h2>Popular Use Cases</h2><span>Start with an idea</span></div>
        <div className="als-use-case-grid">
          {useCases.map((item, index) => {
            const Icon = item.icon
            return (
              <button
                key={item.title}
                type="button"
                className={`als-use-case als-use-case-${index + 1}`}
                onClick={() => {
                  setMode(item.mode)
                  setQuestion(item.prompt)
                  if (item.mode === 'document' && !selectedDoc) setShowUploadTray(true)
                }}
              >
                <span className="als-use-case-icon"><Icon size={19} /></span>
                <strong>{item.title}</strong>
                <span>{item.description}</span>
              </button>
            )
          })}
        </div>
      </section>

      <div className="als-suggested-prompts mt-4 flex flex-wrap items-center justify-center gap-2">
        {suggestedPrompts.map((prompt) => (
          <button
            key={prompt}
            type="button"
            onClick={() => setQuestion(prompt)}
            className="cursor-pointer rounded-full border border-[#e3ddd0] bg-[#fcfbf7]/90 px-3.5 py-1.5 text-xs text-[#4d5247] transition-colors hover:border-[#b85d38]/55 hover:bg-[#f6ece3] hover:text-[#1f241d]"
          >
            {prompt}
          </button>
        ))}
      </div>

      <div className="als-subject-shortcuts mt-5 flex flex-wrap items-center justify-center gap-2">
        <span className="mr-1 font-mono text-[10px] tracking-[0.1em] text-[#7a7e72] uppercase">
          Subjects
        </span>
        {SUBJECT_SHORTCUTS.map((item) => (
          <button
            key={item.subject}
            type="button"
            onClick={() => {
              setMode('topic')
              setQuestion(item.sampleQuestion)
            }}
            className="cursor-pointer rounded-lg border border-[#e4dfd3] bg-[#f8f6f0] px-3 py-1 font-mono text-[11px] text-[#3d4237] transition-colors hover:border-[#2d3b31]/50 hover:bg-[#efece2]"
          >
            {item.subject}
          </button>
        ))}
      </div>
    </div>
  )
}
