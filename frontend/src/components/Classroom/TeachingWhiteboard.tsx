import { useState } from 'react'
import {
  BookMarked,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Compass,
  Eye,
  HelpCircle,
  Layers,
  Mic,
  Pause,
  Play,
  Sigma,
  Type,
} from 'lucide-react'
import type { DocumentSection } from '../../types/document'
import type { LessonTopic } from '../../types/lesson'
import { SourceRefList } from '../LessonPlanner/SourceRefList'
import type { BoardFrame } from './whiteboardSteps'

interface TeachingWhiteboardProps {
  lessonSubject: string
  topic: LessonTopic
  topicIndex: number
  totalTopics: number
  sections: DocumentSection[]
  frames: BoardFrame[]
  activeStepIndex: number
  showAllSteps: boolean
  isPlaying: boolean
  interactionMode: 'text' | 'voice'
  onSelectStep: (index: number) => void
  onToggleShowAll: () => void
  onTogglePlay: () => void
  onSwitchMode: (mode: 'text' | 'voice') => void
  onPrevTopic: () => void
  onNextTopic: () => void
  onInspectPage: (pageNumber: number) => void
}

function VisualDiagramCard({
  visual,
}: {
  visual: Extract<BoardFrame, { kind: 'visual' }>['visual']
}) {
  return (
    <div className="rounded-xl border border-[#ded8ca] bg-white p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="rounded-full bg-[#f1ece0] px-2.5 py-0.5 font-mono text-[10px] tracking-[0.08em] text-[#8a4d2c] uppercase">
          {visual.visual_type.replace(/_/g, ' ')} plan
        </span>
        <span className="font-mono text-[10px] text-[#7a7e72]">
          Interactive drawing canvas · Upcoming (Phase 4)
        </span>
      </div>

      {/* Tactile vector wireframe illustrating where live canvas / computed graph attaches */}
      <div className="mb-3 rounded-lg border border-dashed border-[#d4cdbc] bg-[#faf8f3] p-4">
        <svg
          viewBox="0 0 360 110"
          className="h-24 w-full"
          role="img"
          aria-label={`${visual.title} diagram placeholder`}
        >
          <line x1="28" y1="88" x2="332" y2="88" stroke="#c8c1b0" strokeWidth="1.5" />
          <line x1="28" y1="16" x2="28" y2="88" stroke="#c8c1b0" strokeWidth="1.5" />
          <rect
            x="52"
            y="28"
            width="92"
            height="38"
            rx="6"
            fill="#f5ece3"
            stroke="#b85d38"
            strokeWidth="1.5"
          />
          <path
            d="M144 47 L196 47"
            stroke="#2d3b31"
            strokeWidth="1.5"
            strokeDasharray="4 3"
          />
          <rect
            x="196"
            y="22"
            width="116"
            height="50"
            rx="6"
            fill="#eef3ee"
            stroke="#436b4f"
            strokeWidth="1.5"
          />
          <text
            x="98"
            y="51"
            textAnchor="middle"
            fill="#8a4d2c"
            fontSize="10"
            fontFamily="monospace"
          >
            Source Concept
          </text>
          <text
            x="254"
            y="51"
            textAnchor="middle"
            fill="#2d3b31"
            fontSize="10"
            fontFamily="monospace"
          >
            {visual.visual_type === 'graph' ? 'Plot / Curve' : 'Visual Map'}
          </text>
        </svg>
      </div>

      <p className="m-0 text-xs leading-relaxed text-[#4d5247]">{visual.description}</p>
    </div>
  )
}

export function TeachingWhiteboard({
  lessonSubject,
  topic,
  topicIndex,
  totalTopics,
  sections,
  frames,
  activeStepIndex,
  showAllSteps,
  isPlaying,
  interactionMode,
  onSelectStep,
  onToggleShowAll,
  onTogglePlay,
  onSwitchMode,
  onPrevTopic,
  onNextTopic,
  onInspectPage,
}: TeachingWhiteboardProps) {
  const [revealedHints, setRevealedHints] = useState<Record<string, boolean>>({})
  const [revealedAnswers, setRevealedAnswers] = useState<Record<string, boolean>>({})

  const clampedIndex = Math.min(activeStepIndex, Math.max(frames.length - 1, 0))
  const visibleFrames = showAllSteps ? frames : frames.slice(0, clampedIndex + 1)

  return (
    <section
      aria-label="Teaching whiteboard"
      className="flex flex-col overflow-hidden rounded-2xl border border-[#dcd6c7] bg-[#fcfbf8] shadow-[0_22px_52px_rgba(45,42,33,0.08)]"
    >
      {/* Whiteboard studio top rule */}
      <div className="flex flex-col gap-3 border-b border-[#e7e1d4] bg-[#f8f5ec] px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] tracking-[0.12em] text-[#7a7e72] uppercase">
            <span className="text-[#b85d38]">
              TOPIC {topicIndex + 1} OF {totalTopics}
            </span>
            <span>·</span>
            <span className="truncate">{lessonSubject}</span>
          </div>
          <h2 className="mt-1 mb-0 font-serif text-xl leading-snug font-medium text-[#1f241d] sm:truncate sm:text-2xl">
            {topic.title}
          </h2>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 sm:justify-end">
          <button
            type="button"
            onClick={onToggleShowAll}
            className={`cursor-pointer rounded-full border px-3 py-1 font-mono text-[11px] transition-colors ${
              showAllSteps
                ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                : 'border-[#dcd6c7] bg-white text-[#4d5247] hover:border-[#2d3b31]/50'
            }`}
          >
            {showAllSteps ? 'Full Board View' : 'Progressive Step View'}
          </button>

          <div className="inline-flex items-center gap-1">
            <button
              type="button"
              aria-label="Previous topic"
              disabled={topicIndex <= 0}
              onClick={onPrevTopic}
              className="cursor-pointer rounded-lg border border-[#dcd6c7] bg-white p-1.5 text-[#3b4035] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              aria-label="Next topic"
              disabled={topicIndex >= totalTopics - 1}
              onClick={onNextTopic}
              className="cursor-pointer rounded-lg border border-[#dcd6c7] bg-white p-1.5 text-[#3b4035] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Main dot-grid whiteboard canvas */}
      <div className="whiteboard-surface min-h-[460px] flex-1 space-y-5 p-5 sm:p-7">
        {visibleFrames.map((frame, index) => {
          const isCurrent = index === clampedIndex
          const containerRing = isCurrent
            ? 'border-[#b85d38]/65 bg-white shadow-[0_10px_28px_rgba(184,93,56,0.08)]'
            : 'border-[#e5dfd2] bg-white/85'

          return (
            <div
              key={frame.id}
              onClick={() => onSelectStep(index)}
              className={`rounded-xl border p-5 transition-all ${containerRing}`}
            >
              <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-medium ${
                      isCurrent
                        ? 'bg-[#b85d38] text-white'
                        : 'bg-[#efece3] text-[#6d7064]'
                    }`}
                  >
                    Step {index + 1}
                  </span>
                  <span className="font-mono text-[10px] tracking-[0.1em] text-[#7a7e72] uppercase">
                    {frame.stepLabel}
                  </span>
                </div>

                <SourceRefList
                  refs={frame.sourceRefs}
                  sections={sections}
                  onInspectPage={onInspectPage}
                />
              </div>

              {frame.kind === 'overview' && (
                <div className="space-y-4">
                  <p className="m-0 text-sm leading-relaxed text-[#2d3129]">
                    {frame.topic.summary}
                  </p>

                  {frame.topic.learning_objectives.length > 0 && (
                    <div className="rounded-xl border border-[#e7e2d5] bg-[#faf8f3] p-4">
                      <p className="mt-0 mb-2.5 flex items-center gap-1.5 font-mono text-[10px] tracking-[0.1em] text-[#436b4f] uppercase">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        What you will master in this topic
                      </p>
                      <ul className="m-0 space-y-2 pl-0 list-none">
                        {frame.topic.learning_objectives.map((obj) => (
                          <li
                            key={obj.id}
                            className="flex flex-wrap items-start justify-between gap-2 text-xs text-[#2f332b]"
                          >
                            <span>
                              <span className="mr-2 rounded bg-[#e5eee6] px-1.5 py-0.5 font-mono text-[9px] text-[#33583c] uppercase">
                                {obj.bloom_level}
                              </span>
                              {obj.description}
                            </span>
                            <SourceRefList
                              refs={obj.source_refs}
                              sections={sections}
                              onInspectPage={onInspectPage}
                            />
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {(frame.topic.prerequisites.length > 0 ||
                    frame.topic.subtopics.length > 0) && (
                    <div className="flex flex-wrap gap-4 text-xs text-[#5c6155]">
                      {frame.topic.prerequisites.length > 0 && (
                        <div>
                          <span className="mr-1.5 font-mono text-[10px] text-[#7a7e72] uppercase">
                            Prerequisites:
                          </span>
                          <span>{frame.topic.prerequisites.join(', ')}</span>
                        </div>
                      )}
                      {frame.topic.subtopics.length > 0 && (
                        <div>
                          <span className="mr-1.5 font-mono text-[10px] text-[#7a7e72] uppercase">
                            Covers:
                          </span>
                          <span>{frame.topic.subtopics.join(', ')}</span>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {frame.kind === 'concept' && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <BookMarked className="h-4 w-4 text-[#b85d38]" />
                    <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                      {frame.concept.term}
                    </h3>
                  </div>

                  <div className="rounded-xl border-l-4 border-[#436b4f] bg-[#f4f8f4] px-4 py-3">
                    <span className="block font-mono text-[10px] tracking-[0.08em] text-[#436b4f] uppercase">
                      Grounded definition from PDF
                    </span>
                    <p className="mt-1 mb-0 text-sm leading-relaxed text-[#262b23]">
                      {frame.concept.source_definition}
                    </p>
                  </div>

                  {frame.concept.teacher_explanation && (
                    <div className="rounded-xl border border-[#ece6da] bg-[#fbf9f3] px-4 py-3">
                      <span className="block font-mono text-[10px] tracking-[0.08em] text-[#b85d38] uppercase">
                        Intuition & Teacher Explanation
                      </span>
                      <p className="mt-1 mb-0 text-xs leading-relaxed text-[#4d5247]">
                        {frame.concept.teacher_explanation}
                      </p>
                    </div>
                  )}
                </div>
              )}

              {frame.kind === 'equation' && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <Sigma className="h-4 w-4 text-[#2d3b31]" />
                    <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                      {frame.equation.label}
                    </h3>
                  </div>

                  <div className="rounded-xl border border-[#dcd6c7] bg-[#f8f6f0] px-5 py-4 text-center">
                    <code className="block overflow-x-auto font-mono text-base font-medium text-[#1f241d] sm:text-lg">
                      {frame.equation.latex}
                    </code>
                  </div>

                  <p className="m-0 text-xs leading-relaxed text-[#4d5247]">
                    <strong className="text-[#1f241d]">Physical / Mathematical meaning:</strong>{' '}
                    {frame.equation.meaning}
                  </p>
                </div>
              )}

              {frame.kind === 'visual' && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <Eye className="h-4 w-4 text-[#b85d38]" />
                    <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                      {frame.visual.title}
                    </h3>
                  </div>
                  <VisualDiagramCard visual={frame.visual} />
                </div>
              )}

              {frame.kind === 'example' && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Compass className="h-4 w-4 text-[#436b4f]" />
                    <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                      {frame.example.title}
                    </h3>
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-mono text-[10px] ${
                        frame.example.is_supplementary_ai_example
                          ? 'bg-[#faecd9] text-[#834d21]'
                          : 'bg-[#e6efe5] text-[#355c37]'
                      }`}
                    >
                      {frame.example.is_supplementary_ai_example
                        ? 'Supplementary AI Example'
                        : 'Worked Example from PDF'}
                    </span>
                  </div>

                  <p className="m-0 whitespace-pre-line text-sm leading-relaxed text-[#34382f]">
                    {frame.example.walkthrough}
                  </p>
                </div>
              )}

              {frame.kind === 'checkpoint' && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <HelpCircle className="h-4 w-4 text-[#b85d38]" />
                    <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                      {frame.question.prompt}
                    </h3>
                  </div>

                  {frame.question.options.length > 0 && (
                    <ul className="m-0 space-y-1.5 pl-4 text-xs text-[#3f443a]">
                      {frame.question.options.map((opt) => (
                        <li key={opt}>{opt}</li>
                      ))}
                    </ul>
                  )}

                  <div className="flex flex-wrap gap-2">
                    {frame.question.hint && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          setRevealedHints((prev) => ({
                            ...prev,
                            [frame.question.id]: !prev[frame.question.id],
                          }))
                        }}
                        className="cursor-pointer rounded-lg border border-[#dcd6c7] bg-[#f8f5ec] px-3 py-1.5 font-mono text-[11px] text-[#5c513e] hover:bg-[#efe9db]"
                      >
                        {revealedHints[frame.question.id] ? 'Hide hint' : 'Show hint'}
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        setRevealedAnswers((prev) => ({
                          ...prev,
                          [frame.question.id]: !prev[frame.question.id],
                        }))
                      }}
                      className="cursor-pointer rounded-lg border border-[#cedcc9] bg-[#eef5ed] px-3 py-1.5 font-mono text-[11px] text-[#2e5231] hover:bg-[#e1ede0]"
                    >
                      {revealedAnswers[frame.question.id] ? 'Hide solution' : 'Reveal solution'}
                    </button>
                  </div>

                  {revealedHints[frame.question.id] && frame.question.hint && (
                    <p className="m-0 rounded-lg bg-[#faf3e6] px-3.5 py-2.5 text-xs text-[#734b24]">
                      <strong>Hint:</strong> {frame.question.hint}
                    </p>
                  )}

                  {revealedAnswers[frame.question.id] && (
                    <div className="rounded-lg bg-[#edf5ec] px-3.5 py-2.5 text-xs text-[#264228]">
                      <p className="m-0 font-semibold">
                        Answer: {frame.question.expected_answer}
                      </p>
                      <p className="mt-1 mb-0 text-[#3e5940]">{frame.question.explanation}</p>
                    </div>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>

      {/* Classroom playback & mode control dock */}
      <div className="border-t border-[#e5dfd2] bg-[#f8f5ec] px-4 py-3 sm:px-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={clampedIndex <= 0}
              onClick={() => onSelectStep(Math.max(0, clampedIndex - 1))}
              className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#dcd6c7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#2d3129] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Prev Step
            </button>

            <button
              type="button"
              onClick={onTogglePlay}
              disabled={frames.length <= 1}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#2d3b31] px-3.5 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] disabled:cursor-not-allowed disabled:opacity-45"
            >
              {isPlaying ? (
                <>
                  <Pause className="h-3.5 w-3.5" />
                  <span>Pause</span>
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" />
                  <span>{clampedIndex >= frames.length - 1 ? 'Replay Steps' : 'Play Steps'}</span>
                </>
              )}
            </button>

            <button
              type="button"
              disabled={clampedIndex >= frames.length - 1}
              onClick={() => onSelectStep(Math.min(frames.length - 1, clampedIndex + 1))}
              className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#dcd6c7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#2d3129] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
            >
              Next Step
              <ChevronRight className="h-3.5 w-3.5" />
            </button>

            <span className="ml-1 font-mono text-[11px] text-[#6d7064]">
              Step {clampedIndex + 1} of {frames.length}
            </span>
          </div>

          <div
            role="group"
            aria-label="Classroom delivery mode"
            className="inline-flex items-center rounded-full border border-[#dcd6c7] bg-white p-0.5"
          >
            <button
              type="button"
              onClick={() => onSwitchMode('text')}
              className={`inline-flex cursor-pointer items-center gap-1 rounded-full px-3 py-1 text-[11px] font-medium transition-colors ${
                interactionMode === 'text'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#5c6155] hover:text-[#1f241d]'
              }`}
            >
              <Type className="h-3 w-3" />
              <span>Text Mode</span>
            </button>
            <button
              type="button"
              onClick={() => onSwitchMode('voice')}
              className={`inline-flex cursor-pointer items-center gap-1 rounded-full px-3 py-1 text-[11px] font-medium transition-colors ${
                interactionMode === 'voice'
                  ? 'bg-[#b85d38] text-white'
                  : 'text-[#5c6155] hover:text-[#1f241d]'
              }`}
            >
              <Mic className="h-3 w-3" />
              <span>Voice (Upcoming)</span>
            </button>
          </div>
        </div>

        {interactionMode === 'voice' && (
          <p className="mt-2.5 mb-0 flex items-center gap-1.5 rounded-lg border border-[#e7d6be] bg-[#faf2e4] px-3 py-2 text-[11px] text-[#754f25]">
            <Layers className="h-3.5 w-3.5 shrink-0" />
            <span>
              Synchronized TTS voice lecture playback arrives in upcoming Phases 3–5. Step-by-step
              whiteboard narration remains active in Text Mode.
            </span>
          </p>
        )}
      </div>
    </section>
  )
}
