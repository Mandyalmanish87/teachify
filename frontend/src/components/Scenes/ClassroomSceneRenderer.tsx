import { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  BookOpenText,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Compass,
  Eye,
  HelpCircle,
  Info,
  Lightbulb,
  MessageSquare,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  Volume2,
  XCircle,
} from 'lucide-react'
import type { DocumentSection } from '../../types/document'
import type { CitationInspectionTarget } from '../../types/qa'
import type {
  ClassroomParticipantRole,
  ClassroomScene,
  DerivationSceneContent,
  DiagramSceneContent,
  DiscussionSceneContent,
  DiscussionTurn,
  InteractionControl,
  InteractiveSimulationContent,
  ProjectActivitySceneContent,
  QuizSceneContent,
  SlideCalloutBlock,
  SlideSceneContent,
  WhiteboardExplanationContent,
  WorkedExampleSceneContent,
} from '../../types/classroomScene'
import { WhiteboardCanvas } from '../Classroom/WhiteboardCanvas'
import { reconstructSceneAtStep } from '../Classroom/whiteboardSceneReducer'
import { SourceRefList } from '../LessonPlanner/SourceRefList'
import { MathRenderer } from '../Math/MathRenderer'
import { RichMathText } from '../Math/RichMathText'
import { VisualComponentRenderer } from '../Visuals/VisualComponentRenderer'
import {
  compileSafeParametricMathExpression,
  sampleParametricPlotExpression,
} from '../Visuals/safeMathExpr'

export interface ClassroomSceneRendererProps {
  scene: ClassroomScene
  sections?: DocumentSection[]
  onInspectPage?: (pageNumber: number, target?: CitationInspectionTarget) => void
  onTriggerControl?: (control: InteractionControl, scene: ClassroomScene) => void
  onQuizAnswered?: (result: { questionId: string; isCorrect: boolean }) => void
}

const SCENE_TYPE_LABELS: Record<string, string> = {
  lecture_slide: 'Lecture Slide',
  whiteboard_explanation: 'Whiteboard Walkthrough',
  derivation: 'Stepwise Derivation',
  diagram: 'Conceptual Diagram',
  interactive_simulation: 'Interactive Simulation Lab',
  worked_example: 'Worked Example',
  discussion: 'Classroom Discussion',
  quiz: 'Formative Checkpoint',
  project_activity: 'Project Activity',
}

const CURVE_COLORS: Record<string, string> = {
  pine: '#2d3b31',
  terracotta: '#b85d38',
  amber: '#c2842c',
  slate: '#3e5469',
  ink: '#1f241d',
}

function calloutToneClasses(tone: SlideCalloutBlock['tone']): string {
  if (tone === 'pitfall') return 'border-[#e6c4b5] bg-[#fdf4ef] text-[#7a351c]'
  if (tone === 'key_insight') return 'border-[#c5d9c7] bg-[#f2f7f2] text-[#234126]'
  if (tone === 'definition') return 'border-[#cfd9e3] bg-[#f3f7fb] text-[#243d54]'
  return 'border-[#ded8ca] bg-[#faf7f0] text-[#3f443c]'
}

function roleBadge(role: ClassroomParticipantRole): { label: string; cls: string } {
  if (role === 'teacher') return { label: 'Teacher', cls: 'bg-[#2d3b31] text-[#fcfbf7]' }
  if (role === 'classmate_curious') return { label: 'Curious Peer', cls: 'bg-[#efe4d2] text-[#7a4b19]' }
  if (role === 'classmate_skeptic') return { label: 'Skeptic Peer', cls: 'bg-[#f6e3dc] text-[#8a3a1e]' }
  return { label: 'Pragmatic Peer', cls: 'bg-[#e6efe7] text-[#284b2c]' }
}

function formatDuration(sec: number): string {
  const mins = Math.floor(sec / 60)
  const rem = sec % 60
  if (mins <= 0) return `${sec}s`
  return rem === 0 ? `${mins}m` : `${mins}m ${rem}s`
}

function DiscussionTurnCard({ turn }: { turn: DiscussionTurn }) {
  const badge = roleBadge(turn.role)
  return (
    <div className="rounded-xl border border-[#e3ddd0] bg-[#fcfbf8] p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-medium ${badge.cls}`}>
          {badge.label}
        </span>
        <span className="text-xs font-medium text-[#1f241d]">{turn.speaker_name}</span>
      </div>
      <div className="mt-1.5 text-sm leading-relaxed text-[#3a3f37]">
        <RichMathText text={turn.message} />
      </div>
    </div>
  )
}

function SlideSceneCard({
  content,
  onInspectPage,
}: {
  content: SlideSceneContent
  onInspectPage?: (pageNumber: number) => void
}) {
  return (
    <div className="space-y-4">
      {content.subtitle && (
        <p className="m-0 font-serif text-base italic text-[#55594f]">{content.subtitle}</p>
      )}

      <ul className="m-0 space-y-2.5 pl-5 text-sm leading-relaxed text-[#252a23]">
        {content.summary_bullets.map((bullet, idx) => (
          <li key={idx}>
            <RichMathText text={bullet} />
          </li>
        ))}
      </ul>

      {content.key_equations && content.key_equations.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2">
          {content.key_equations.map((eq) => (
            <div
              key={eq.id}
              data-scene-element-id={eq.id}
              className="rounded-xl border border-[#ded8ca] bg-[#fbf8f2] p-3"
            >
              <div className="font-mono text-[10px] uppercase tracking-wide text-[#6b6557]">
                {eq.label}
              </div>
              <div className="mt-1.5 overflow-x-auto">
                <MathRenderer latex={eq.latex} displayMode label={eq.label} />
              </div>
              {eq.meaning && (
                <p className="m-0 mt-1.5 text-xs leading-relaxed text-[#55594f]">
                  <RichMathText text={eq.meaning} />
                </p>
              )}
            </div>
          ))}
        </div>
      )}

      {content.callout_blocks && content.callout_blocks.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2">
          {content.callout_blocks.map((block) => (
            <div
              key={block.id}
              data-scene-element-id={block.id}
              className={`rounded-xl border p-3.5 ${calloutToneClasses(block.tone)}`}
            >
              <div className="font-mono text-[10px] font-semibold uppercase tracking-wide">
                {block.label}
              </div>
              <div className="mt-1 text-xs leading-relaxed">
                <RichMathText text={block.body} />
              </div>
              {block.equation_latex && (
                <div className="mt-2 overflow-x-auto">
                  <MathRenderer latex={block.equation_latex} displayMode />
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {content.visual_component && (
        <VisualComponentRenderer
          spec={content.visual_component}
          onInspectPage={onInspectPage}
        />
      )}
    </div>
  )
}

function WhiteboardSceneCard({ content }: { content: WhiteboardExplanationContent }) {
  const frames = content.whiteboard_scene.frames
  const [stepIdx, setStepIdx] = useState(0)

  useEffect(() => {
    setStepIdx(0)
  }, [content.whiteboard_scene.id])

  const safeIdx = Math.max(0, Math.min(stepIdx, Math.max(0, frames.length - 1)))
  const currentFrame = frames[safeIdx]
  const activeCues = (content.focus_cues ?? []).filter(
    (c) => c.step_number === safeIdx + 1,
  )

  const sceneState = useMemo(() => {
    const base = reconstructSceneAtStep(frames, safeIdx)
    if (activeCues.length === 0) return base
    const nextHighlighted = new Set(base.highlightedIds)
    for (const cue of activeCues) {
      nextHighlighted.add(cue.target_object_id)
    }
    return {
      ...base,
      highlightedIds: nextHighlighted,
    }
  }, [frames, safeIdx, activeCues])

  return (
    <div className="space-y-3">
      {content.board_summary && (
        <p className="m-0 text-sm text-[#4f5449]">{content.board_summary}</p>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#ded8ca] bg-[#f8f4eb] px-3 py-2">
        <div className="space-y-0.5">
          <div className="font-mono text-[10px] uppercase tracking-wide text-[#6b6557]">
            Board Step {safeIdx + 1} of {frames.length}
          </div>
          <div className="text-sm font-medium text-[#1f241d]">
            {currentFrame?.title ?? content.whiteboard_scene.title}
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={safeIdx <= 0}
            onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#d6cfc0] bg-white px-2.5 py-1 text-xs text-[#2d3b31] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            <span>Prev Step</span>
          </button>
          <button
            type="button"
            disabled={safeIdx >= frames.length - 1}
            onClick={() => setStepIdx((i) => Math.min(frames.length - 1, i + 1))}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#2d3b31] bg-[#2d3b31] px-2.5 py-1 text-xs text-[#fcfbf7] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <span>Next Step</span>
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {currentFrame && (
        <p className="m-0 rounded-xl border border-[#e7e1d4] bg-[#fcfbf8] px-3.5 py-2.5 text-sm leading-relaxed text-[#373c34]">
          <RichMathText text={currentFrame.explanation} />
        </p>
      )}

      {activeCues.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {activeCues.map((cue) => (
            <div
              key={cue.id}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#e6c4b5] bg-[#fdf4ef] px-2.5 py-1 text-xs text-[#8a3d1f]"
            >
              <Sparkles className="h-3 w-3" />
              <span className="font-mono text-[10px] uppercase">{cue.cue_kind ?? 'spotlight'}:</span>
              <span>{cue.caption || cue.target_object_id}</span>
            </div>
          ))}
        </div>
      )}

      <div className="overflow-hidden rounded-2xl border border-[#ded8ca] bg-[#fcfbf8]">
        <WhiteboardCanvas
          title={content.whiteboard_scene.title}
          sceneState={sceneState}
          animate={false}
          reducedMotion
          activeTool="none"
          annotations={[]}
          annotationsVisible={false}
          onAddAnnotation={() => undefined}
        />
      </div>
    </div>
  )
}

function InteractiveSimulationSceneCard({
  content,
  onInspectPage,
}: {
  content: InteractiveSimulationContent
  onInspectPage?: (pageNumber: number, target?: CitationInspectionTarget) => void
}) {
  const defaultValues = useMemo(
    () => Object.fromEntries(content.parameters.map((p) => [p.id, p.default_value])),
    [content.parameters],
  )
  const [values, setValues] = useState<Record<string, number>>(defaultValues)

  useEffect(() => {
    setValues(defaultValues)
  }, [defaultValues])

  const allowedParamIds = useMemo(() => content.parameters.map((p) => p.id), [content.parameters])

  const computedMetrics = useMemo(() => {
    return (content.metrics ?? []).map((metric) => {
      const compiled = compileSafeParametricMathExpression(metric.expression, allowedParamIds)
      if (!compiled.ok) {
        return { ...metric, valueText: 'Err', error: compiled.error }
      }
      const raw = compiled.fn(values)
      const precision = metric.format_precision ?? 2
      return {
        ...metric,
        valueText: Number.isFinite(raw) ? raw.toFixed(precision) : 'N/A',
        error: null,
      }
    })
  }, [content.metrics, allowedParamIds, values])

  const operatingPoint = useMemo(() => {
    if (!content.operating_point_expr || content.operating_point_expr.length !== 2) {
      return null
    }
    const [xExpr, yExpr] = content.operating_point_expr
    const compiledX = compileSafeParametricMathExpression(xExpr, allowedParamIds)
    const compiledY = compileSafeParametricMathExpression(yExpr, allowedParamIds)
    if (!compiledX.ok || !compiledY.ok) {
      return null
    }
    const xVal = compiledX.fn(values)
    const yVal = compiledY.fn(values)
    if (!Number.isFinite(xVal) || !Number.isFinite(yVal)) {
      return null
    }
    return { x: xVal, y: yVal }
  }, [content.operating_point_expr, allowedParamIds, values])

  const sampledCurves = useMemo(() => {
    return content.curves.map((curve) => {
      const sampled = sampleParametricPlotExpression(
        curve.expression,
        values,
        content.x_range[0],
        content.x_range[1],
        content.y_range[0],
        content.y_range[1],
        100,
      )
      return { curve, sampled }
    })
  }, [content.curves, values, content.x_range, content.y_range])

  const plotError = sampledCurves.find((c) => c.sampled.error)?.sampled.error ?? null

  const SVG_W = 540
  const SVG_H = 260
  const PAD_L = 52
  const PAD_R = 20
  const PAD_T = 18
  const PAD_B = 40
  const innerW = SVG_W - PAD_L - PAD_R
  const innerH = SVG_H - PAD_T - PAD_B
  const [xMin, xMax] = content.x_range
  const [yMin, yMax] = content.y_range
  const toSvgX = (x: number) => PAD_L + ((x - xMin) / Math.max(1e-6, xMax - xMin)) * innerW
  const toSvgY = (y: number) =>
    PAD_T + innerH - ((y - yMin) / Math.max(1e-6, yMax - yMin)) * innerH

  const clampedOpSvg = useMemo(() => {
    if (!operatingPoint) return null
    const cx = Math.max(xMin, Math.min(xMax, operatingPoint.x))
    const cy = Math.max(yMin, Math.min(yMax, operatingPoint.y))
    return {
      svgX: toSvgX(cx),
      svgY: toSvgY(cy),
      x: operatingPoint.x,
      y: operatingPoint.y,
      outOfBounds:
        operatingPoint.x < xMin ||
        operatingPoint.x > xMax ||
        operatingPoint.y < yMin ||
        operatingPoint.y > yMax,
    }
  }, [operatingPoint, xMin, xMax, yMin, yMax])

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#e3d2b6] bg-[#faf3e6] p-3 text-xs leading-relaxed text-[#6b4415]">
        <div className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wide">
          <Compass className="h-3.5 w-3.5" />
          <span>Predict Before Sliding</span>
        </div>
        <p className="m-0 mt-1">
          <RichMathText text={content.prediction_prompt} />
        </p>
      </div>

      {content.presets && content.presets.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-[10px] uppercase tracking-wide text-[#6b6557]">
            Presets:
          </span>
          {content.presets.map((preset) => (
            <button
              key={preset.id}
              type="button"
              onClick={() => setValues((prev) => ({ ...prev, ...preset.values }))}
              title={preset.description || preset.label}
              className="cursor-pointer rounded-full border border-[#d6cfc0] bg-[#fcfbf8] px-3 py-1 text-xs font-medium text-[#2d3b31] hover:border-[#2d3b31] hover:bg-[#eef3ee]"
            >
              {preset.label}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setValues(defaultValues)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#ded8ca] bg-white px-2.5 py-1 text-xs text-[#5d5a50] hover:border-[#a45d40]"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Reset</span>
          </button>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-3 rounded-xl border border-[#ded8ca] bg-[#fbf8f2] p-3.5 lg:col-span-5">
          <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wide text-[#6b6557]">
            <SlidersHorizontal className="h-3.5 w-3.5" />
            <span>Model Parameters</span>
          </div>
          {content.parameters.map((param) => {
            const val = values[param.id] ?? param.default_value
            const inputId = `sim-param-${param.id}`
            return (
              <div key={param.id} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <label htmlFor={inputId} className="font-medium text-[#1f241d]">
                    {param.label}
                  </label>
                  <span className="font-mono text-[#2d3b31]" data-testid={`metric-param-${param.id}`}>
                    {val} {param.unit}
                  </span>
                </div>
                <input
                  id={inputId}
                  aria-label={param.label}
                  type="range"
                  min={param.min_value}
                  max={param.max_value}
                  step={param.step}
                  value={val}
                  onChange={(e) => {
                    const nextVal = Number(e.target.value)
                    if (Number.isFinite(nextVal)) {
                      setValues((prev) => ({ ...prev, [param.id]: nextVal }))
                    }
                  }}
                  className="w-full accent-[#2d3b31]"
                />
              </div>
            )
          })}
        </div>

        <div className="space-y-3 lg:col-span-7">
          {computedMetrics.length > 0 && (
            <div className="grid gap-2 sm:grid-cols-3">
              {computedMetrics.map((m) => (
                <div
                  key={m.id}
                  data-testid={`sim-metric-${m.id}`}
                  className="rounded-xl border border-[#ded8ca] bg-[#fcfbf8] p-2.5"
                >
                  <div className="truncate font-mono text-[10px] text-[#6b6557]">{m.label}</div>
                  <div className="mt-1 font-mono text-base font-semibold text-[#1f241d]">
                    {m.valueText}{' '}
                    {m.unit && <span className="text-xs font-normal text-[#55594f]">{m.unit}</span>}
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="rounded-xl border border-[#ded8ca] bg-[#fcfbf8] p-3">
            {plotError ? (
              <div className="rounded-lg border border-[#e6c4b5] bg-[#fdf4ef] p-3 text-xs text-[#8a3a1e]">
                Mathematical curve safely blocked: {plotError}
              </div>
            ) : (
              <>
                <svg
                  viewBox={`0 0 ${SVG_W} ${SVG_H}`}
                  role="img"
                  aria-label={`${content.y_axis_label} vs ${content.x_axis_label}`}
                  className="h-auto w-full"
                >
                  <rect x={PAD_L} y={PAD_T} width={innerW} height={innerH} fill="#fbf8f2" stroke="#ded8ca" />
                  {[0.25, 0.5, 0.75].map((frac) => (
                    <g key={frac}>
                      <line
                        x1={PAD_L}
                        y1={PAD_T + innerH * frac}
                        x2={PAD_L + innerW}
                        y2={PAD_T + innerH * frac}
                        stroke="#ece7dc"
                        strokeDasharray="3 3"
                      />
                      <line
                        x1={PAD_L + innerW * frac}
                        y1={PAD_T}
                        x2={PAD_L + innerW * frac}
                        y2={PAD_T + innerH}
                        stroke="#ece7dc"
                        strokeDasharray="3 3"
                      />
                    </g>
                  ))}
                  {sampledCurves.map(({ curve, sampled }) =>
                    sampled.segments.map((seg, sIdx) => {
                      const d = seg
                        .map((pt, pIdx) => {
                          const sx = toSvgX(pt.x).toFixed(1)
                          const sy = toSvgY(pt.y).toFixed(1)
                          return `${pIdx === 0 ? 'M' : 'L'} ${sx} ${sy}`
                        })
                        .join(' ')
                      return (
                        <path
                          key={`${curve.id}-${sIdx}`}
                          d={d}
                          fill="none"
                          stroke={CURVE_COLORS[curve.color ?? 'pine'] ?? '#2d3b31'}
                          strokeWidth={2.5}
                          strokeDasharray={curve.dashed ? '6 4' : undefined}
                        />
                      )
                    }),
                  )}
                  {clampedOpSvg && (
                    <g data-testid="sim-operating-point">
                      <line
                        x1={clampedOpSvg.svgX}
                        y1={clampedOpSvg.svgY}
                        x2={clampedOpSvg.svgX}
                        y2={PAD_T + innerH}
                        stroke="#a45d40"
                        strokeWidth={1.25}
                        strokeDasharray="4 3"
                      />
                      <line
                        x1={PAD_L}
                        y1={clampedOpSvg.svgY}
                        x2={clampedOpSvg.svgX}
                        y2={clampedOpSvg.svgY}
                        stroke="#a45d40"
                        strokeWidth={1.25}
                        strokeDasharray="4 3"
                      />
                      <circle
                        cx={clampedOpSvg.svgX}
                        cy={clampedOpSvg.svgY}
                        r={5.5}
                        fill="#a45d40"
                        stroke="#fcfbf8"
                        strokeWidth={2}
                      />
                      <text
                        x={clampedOpSvg.svgX > PAD_L + innerW * 0.65 ? clampedOpSvg.svgX - 8 : clampedOpSvg.svgX + 8}
                        y={Math.max(PAD_T + 14, clampedOpSvg.svgY - 8)}
                        textAnchor={clampedOpSvg.svgX > PAD_L + innerW * 0.65 ? 'end' : 'start'}
                        fontSize="10.5"
                        fontWeight="600"
                        fill="#8a3a1e"
                      >
                        Q ({clampedOpSvg.x.toFixed(2)}, {clampedOpSvg.y.toFixed(2)})
                        {clampedOpSvg.outOfBounds ? ' [clamped]' : ''}
                      </text>
                    </g>
                  )}
                  <text
                    x={PAD_L + innerW / 2}
                    y={SVG_H - 8}
                    textAnchor="middle"
                    fontSize="11"
                    fill="#4d5248"
                  >
                    {content.x_axis_label}
                    {content.x_unit ? ` (${content.x_unit})` : ''}
                  </text>
                  <text
                    x={14}
                    y={PAD_T + innerH / 2}
                    textAnchor="middle"
                    fontSize="11"
                    fill="#4d5248"
                    transform={`rotate(-90 14 ${PAD_T + innerH / 2})`}
                  >
                    {content.y_axis_label}
                    {content.y_unit ? ` (${content.y_unit})` : ''}
                  </text>
                  <text x={PAD_L} y={SVG_H - 24} fontSize="10" fill="#6b6557">
                    {xMin}
                  </text>
                  <text x={PAD_L + innerW} y={SVG_H - 24} textAnchor="end" fontSize="10" fill="#6b6557">
                    {xMax}
                  </text>
                  <text x={PAD_L - 6} y={PAD_T + innerH} textAnchor="end" fontSize="10" fill="#6b6557">
                    {yMin}
                  </text>
                  <text x={PAD_L - 6} y={PAD_T + 10} textAnchor="end" fontSize="10" fill="#6b6557">
                    {yMax}
                  </text>
                </svg>
                {content.curves.length > 0 && (
                  <div className="mt-2 flex flex-wrap items-center gap-3 border-t border-[#ece7dc] pt-2">
                    {content.curves.map((curve) => (
                      <span
                        key={curve.id}
                        className="inline-flex items-center gap-1.5 font-mono text-[10px] text-[#4d5248]"
                      >
                        <span
                          className="inline-block h-2 w-4 rounded-xs"
                          style={{
                            backgroundColor: CURVE_COLORS[curve.color ?? 'pine'] ?? '#2d3b31',
                          }}
                        />
                        <span>{curve.label}</span>
                      </span>
                    ))}
                    {clampedOpSvg && (
                      <span className="inline-flex items-center gap-1.5 font-mono text-[10px] text-[#8a3a1e]">
                        <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#a45d40]" />
                        <span>Live Operating Point (Q)</span>
                      </span>
                    )}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      </div>

      {content.diagram_visual && (
        <div className="rounded-xl border border-[#ded8ca] bg-[#fcfbf8] p-3">
          <div className="mb-2 font-mono text-[10px] font-semibold uppercase tracking-wide text-[#6b6557]">
            Circuit & Physical Model Topology
          </div>
          <VisualComponentRenderer
            spec={content.diagram_visual}
            compact
            onInspectPage={onInspectPage}
          />
        </div>
      )}

      {content.model_assumptions && content.model_assumptions.length > 0 && (
        <div
          data-testid="sim-model-assumptions"
          className="rounded-xl border border-[#ded8ca] bg-[#f7f4ec] p-3 text-xs leading-relaxed text-[#4b473d]"
        >
          <div className="mb-1 flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wide text-[#6b6557]">
            <Info className="h-3.5 w-3.5" />
            <span>Model Assumptions</span>
          </div>
          <ul className="m-0 space-y-1 pl-4">
            {content.model_assumptions.map((assumption, idx) => (
              <li key={idx}>
                <RichMathText text={assumption} />
              </li>
            ))}
          </ul>
        </div>
      )}

      {content.insight_rules && content.insight_rules.length > 0 && (
        <div className="rounded-xl border border-[#d6e2d5] bg-[#f4f8f3] p-3 text-xs leading-relaxed text-[#28452a]">
          <div className="mb-1 flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wide">
            <Lightbulb className="h-3.5 w-3.5" />
            <span>What To Observe</span>
          </div>
          <ul className="m-0 space-y-1 pl-4">
            {content.insight_rules.map((rule, idx) => (
              <li key={idx}>
                <RichMathText text={rule} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function QuizSceneCard({
  content,
  onQuizAnswered,
}: {
  content: QuizSceneContent
  onQuizAnswered?: (result: { questionId: string; isCorrect: boolean }) => void
}) {
  const [selectedId, setSelectedId] = useState<string>('')
  const [numericalInput, setNumericalInput] = useState<string>('')
  const [submitted, setSubmitted] = useState(false)
  const [showHint, setShowHint] = useState(false)

  useEffect(() => {
    setSelectedId('')
    setNumericalInput('')
    setSubmitted(false)
    setShowHint(false)
  }, [content.question_id])

  const isCorrect = useMemo(() => {
    if (!submitted) return false
    if (content.question_type === 'numerical' && content.expected_value != null) {
      const parsed = Number(numericalInput)
      if (!Number.isFinite(parsed)) return false
      const tol = content.tolerance ?? Math.max(0.01, Math.abs(content.expected_value) * 0.02)
      return Math.abs(parsed - content.expected_value) <= tol
    }
    if (content.question_type === 'multiple_choice' && content.correct_option_ids) {
      return content.correct_option_ids.includes(selectedId)
    }
    return selectedId !== '' && selectedId === content.correct_option_id
  }, [submitted, content, selectedId, numericalInput])

  function handleSubmit() {
    if (content.question_type === 'numerical') {
      if (!numericalInput.trim()) return
    } else if (!selectedId) {
      return
    }
    setSubmitted(true)
    const correctNow =
      content.question_type === 'numerical' && content.expected_value != null
        ? Math.abs(Number(numericalInput) - content.expected_value) <=
          (content.tolerance ?? Math.max(0.01, Math.abs(content.expected_value) * 0.02))
        : selectedId === content.correct_option_id ||
          Boolean(content.correct_option_ids?.includes(selectedId))
    onQuizAnswered?.({ questionId: content.question_id, isCorrect: correctNow })
  }

  return (
    <div className="space-y-3.5">
      <div className="rounded-xl border border-[#ded8ca] bg-[#fbf8f2] p-3.5">
        <div className="text-sm font-medium leading-relaxed text-[#1f241d]">
          <RichMathText text={content.prompt} />
        </div>
        {content.prompt_latex && (
          <div className="mt-2 overflow-x-auto">
            <MathRenderer latex={content.prompt_latex} displayMode />
          </div>
        )}
      </div>

      {content.question_type === 'numerical' ? (
        <div>
          <label className="block text-xs font-medium text-[#4d5248]" htmlFor={`quiz-num-${content.question_id}`}>
            Numeric Answer
          </label>
          <input
            id={`quiz-num-${content.question_id}`}
            type="number"
            step="any"
            value={numericalInput}
            onChange={(e) => {
              setNumericalInput(e.target.value)
              setSubmitted(false)
            }}
            placeholder="Enter calculated value..."
            className="mt-1 w-full max-w-xs rounded-lg border border-[#d6cfc0] bg-white px-3 py-2 text-sm text-[#1f241d]"
          />
        </div>
      ) : (
        <div className="space-y-2">
          {content.options.map((opt) => {
            const isPicked = selectedId === opt.id
            const isAnswer =
              opt.id === content.correct_option_id ||
              Boolean(content.correct_option_ids?.includes(opt.id))
            let styleCls = 'border-[#ded8ca] bg-[#fcfbf8] hover:border-[#2d3b31]'
            if (submitted && isAnswer) {
              styleCls = 'border-[#2e6b34] bg-[#eef7ee] text-[#1f4723]'
            } else if (submitted && isPicked && !isAnswer) {
              styleCls = 'border-[#b8442a] bg-[#fdf1ed] text-[#7a2815]'
            } else if (isPicked) {
              styleCls = 'border-[#2d3b31] bg-[#eef3ee]'
            }

            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => {
                  setSelectedId(opt.id)
                  setSubmitted(false)
                }}
                className={`flex w-full cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-left text-sm transition-colors ${styleCls}`}
              >
                <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-current text-[10px]">
                  {isPicked ? '●' : ''}
                </span>
                <span className="flex-1">
                  <RichMathText text={opt.text} />
                  {opt.latex && (
                    <span className="mt-1 block">
                      <MathRenderer latex={opt.latex} />
                    </span>
                  )}
                </span>
              </button>
            )
          })}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={handleSubmit}
          className="cursor-pointer rounded-xl bg-[#2d3b31] px-4 py-2 text-xs font-medium text-[#fcfbf7] hover:bg-[#223026]"
        >
          Check Answer
        </button>
        {content.hint && (
          <button
            type="button"
            onClick={() => setShowHint((v) => !v)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-[#d6cfc0] bg-white px-3 py-2 text-xs text-[#55594f] hover:border-[#2d3b31]"
          >
            <HelpCircle className="h-3.5 w-3.5" />
            <span>{showHint ? 'Hide Hint' : 'Show Hint'}</span>
          </button>
        )}
      </div>

      {showHint && content.hint && (
        <div className="rounded-xl border border-[#e3d2b6] bg-[#faf3e6] p-3 text-xs text-[#6b4415]">
          <strong>Hint:</strong> <RichMathText text={content.hint} />
        </div>
      )}

      {submitted && (
        <div
          className={`space-y-2 rounded-xl border p-3.5 text-sm ${
            isCorrect
              ? 'border-[#b9d9bc] bg-[#f1f8f1] text-[#1e4622]'
              : 'border-[#e6c4b5] bg-[#fdf4ef] text-[#7a351c]'
          }`}
        >
          <div className="flex items-center gap-1.5 font-medium">
            {isCorrect ? (
              <>
                <CheckCircle2 className="h-4 w-4" />
                <span>Correct reasoning!</span>
              </>
            ) : (
              <>
                <XCircle className="h-4 w-4" />
                <span>Not quite — review the circuit feedback below.</span>
              </>
            )}
          </div>
          <p className="m-0 text-xs leading-relaxed">
            <RichMathText text={content.explanation} />
          </p>
          {content.common_misconception && (
            <p className="m-0 text-xs leading-relaxed opacity-90">
              <strong>Watch out:</strong> <RichMathText text={content.common_misconception} />
            </p>
          )}
          {content.classmate_reaction && (
            <div className="pt-1">
              <DiscussionTurnCard turn={content.classmate_reaction} />
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function DerivationSceneCard({ content }: { content: DerivationSceneContent }) {
  return (
    <div className="space-y-3">
      <p className="m-0 text-sm font-medium text-[#2d3b31]">{content.goal_statement}</p>
      <div className="space-y-2.5">
        {content.steps.map((step) => (
          <div key={step.id} className="rounded-xl border border-[#ded8ca] bg-[#fcfbf8] p-3">
            <div className="font-mono text-[10px] uppercase tracking-wide text-[#6b6557]">
              Step {step.step_number} · {step.title}
            </div>
            <div className="mt-1.5 overflow-x-auto">
              <MathRenderer latex={step.latex} displayMode />
            </div>
            <p className="m-0 mt-1.5 text-xs text-[#4f5449]">
              <RichMathText text={step.justification} />
            </p>
          </div>
        ))}
      </div>
    </div>
  )
}

function WorkedExampleSceneCard({ content }: { content: WorkedExampleSceneContent }) {
  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[#ded8ca] bg-[#fbf8f2] p-3 text-sm text-[#1f241d]">
        <RichMathText text={content.problem_statement} />
      </div>
      {content.given_values && content.given_values.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {content.given_values.map((item, idx) => (
            <span
              key={idx}
              className="rounded-full border border-[#ded8ca] bg-white px-2.5 py-0.5 font-mono text-[11px] text-[#454a40]"
            >
              <RichMathText text={item} />
            </span>
          ))}
        </div>
      )}
      {content.approach && (
        <div className="rounded-xl border border-[#ded8ca] bg-[#f7f4ec] px-3.5 py-2.5 text-xs text-[#3f443c]">
          <div className="mb-0.5 font-mono text-[10px] font-semibold uppercase tracking-wide text-[#6b6557]">
            Solution Approach
          </div>
          <RichMathText text={content.approach} />
        </div>
      )}
      <div className="space-y-2">
        {content.solution_steps.map((st) => (
          <div key={st.step_number} className="rounded-xl border border-[#e3ddd0] bg-[#fcfbf8] p-3">
            <div className="text-xs font-semibold text-[#2d3b31]">
              {st.step_number}. {st.title}
            </div>
            <p className="m-0 mt-1 text-xs text-[#454a40]">
              <RichMathText text={st.explanation} />
            </p>
            {st.equation_latex && (
              <div className="mt-1.5 overflow-x-auto">
                <MathRenderer latex={st.equation_latex} displayMode />
              </div>
            )}
          </div>
        ))}
      </div>
      <div className="rounded-xl border border-[#c5d9c7] bg-[#f2f7f2] px-3.5 py-2.5 text-xs font-medium text-[#234126]">
        Final Answer: <RichMathText text={content.final_answer} />
      </div>
      {content.common_mistakes && content.common_mistakes.length > 0 && (
        <div className="rounded-xl border border-[#e6c4b5] bg-[#fdf6f1] px-3.5 py-2.5 text-xs text-[#7a351c]">
          <div className="mb-1 flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wide">
            <AlertTriangle className="h-3.5 w-3.5" />
            <span>Common Mistakes to Avoid</span>
          </div>
          <ul className="m-0 space-y-1 pl-4">
            {content.common_mistakes.map((mistake, idx) => (
              <li key={idx}>
                <RichMathText text={mistake} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function DiagramSceneCard({
  content,
  onInspectPage,
}: {
  content: DiagramSceneContent
  onInspectPage?: (pageNumber: number) => void
}) {
  return (
    <div className="space-y-3">
      <VisualComponentRenderer spec={content.visual_component} onInspectPage={onInspectPage} />
      {content.inspection_callouts && content.inspection_callouts.length > 0 && (
        <ul className="m-0 space-y-1 pl-5 text-xs text-[#454a40]">
          {content.inspection_callouts.map((c, idx) => (
            <li key={idx}>
              <RichMathText text={c} />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function DiscussionSceneCard({ content }: { content: DiscussionSceneContent }) {
  const [showHint, setShowHint] = useState(false)
  const [showResolution, setShowResolution] = useState(false)

  useEffect(() => {
    setShowHint(false)
    setShowResolution(false)
  }, [content.prompt_question])

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[#ded8ca] bg-[#fbf8f2] p-3 text-sm font-medium text-[#1f241d]">
        <RichMathText text={content.prompt_question} />
      </div>

      {content.student_prompt_hint && (
        <p className="m-0 text-xs italic text-[#5c594f]">
          <RichMathText text={content.student_prompt_hint} />
        </p>
      )}

      {(content.hint_before_reveal || content.resolution_summary) && (
        <div className="flex flex-wrap items-center gap-2">
          {content.hint_before_reveal && (
            <button
              type="button"
              onClick={() => setShowHint((v) => !v)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#d6cfc0] bg-white px-3 py-1 text-xs font-medium text-[#2d3b31] hover:border-[#2d3b31]"
            >
              <HelpCircle className="h-3.5 w-3.5" />
              <span>{showHint ? 'Hide Hint' : 'Reveal Guided Hint'}</span>
            </button>
          )}
          {content.resolution_summary && (
            <button
              type="button"
              onClick={() => setShowResolution((v) => !v)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#2d3b31] bg-[#2d3b31] px-3 py-1 text-xs font-medium text-[#fcfbf7] hover:bg-[#3b4d40]"
            >
              <Eye className="h-3.5 w-3.5" />
              <span>{showResolution ? 'Hide Resolution' : 'Reveal Resolution'}</span>
            </button>
          )}
        </div>
      )}

      {showHint && content.hint_before_reveal && (
        <div className="rounded-xl border border-[#e3d2b6] bg-[#faf3e6] p-3 text-xs text-[#6b4415]">
          <div className="mb-0.5 font-mono text-[10px] font-semibold uppercase tracking-wide">
            Hint Before Checking Discussion
          </div>
          <RichMathText text={content.hint_before_reveal} />
        </div>
      )}

      <div className="space-y-2">
        {content.turns.map((turn) => (
          <DiscussionTurnCard key={turn.turn_id} turn={turn} />
        ))}
      </div>

      {showResolution && content.resolution_summary && (
        <div className="rounded-xl border border-[#c5d9c7] bg-[#f2f7f2] p-3 text-xs text-[#234126]">
          <div className="mb-0.5 font-mono text-[10px] font-semibold uppercase tracking-wide">
            Teacher Resolution Summary
          </div>
          <RichMathText text={content.resolution_summary} />
        </div>
      )}
    </div>
  )
}

function ProjectSceneCard({ content }: { content: ProjectActivitySceneContent }) {
  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[#ded8ca] bg-[#fbf8f2] p-3.5">
        <h4 className="m-0 font-serif text-base font-medium text-[#1f241d]">
          {content.scenario_title}
        </h4>
        <p className="m-0 mt-1 text-xs leading-relaxed text-[#4f5449]">
          <RichMathText text={content.brief} />
        </p>
      </div>

      {(content.objectives?.length || content.constraints?.length) && (
        <div className="grid gap-3 md:grid-cols-2">
          {content.objectives && content.objectives.length > 0 && (
            <div className="rounded-xl border border-[#ded8ca] bg-[#fcfbf8] p-3 text-xs text-[#3f443c]">
              <div className="mb-1 font-mono text-[10px] font-semibold uppercase tracking-wide text-[#6b6557]">
                Objectives
              </div>
              <ul className="m-0 space-y-1 pl-4">
                {content.objectives.map((obj, idx) => (
                  <li key={idx}>
                    <RichMathText text={obj} />
                  </li>
                ))}
              </ul>
            </div>
          )}
          {content.constraints && content.constraints.length > 0 && (
            <div className="rounded-xl border border-[#e3d2b6] bg-[#faf3e6]/60 p-3 text-xs text-[#6b4415]">
              <div className="mb-1 font-mono text-[10px] font-semibold uppercase tracking-wide">
                Design Constraints
              </div>
              <ul className="m-0 space-y-1 pl-4">
                {content.constraints.map((con, idx) => (
                  <li key={idx}>
                    <RichMathText text={con} />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {content.expected_output && (
        <div className="rounded-xl border border-[#d6e2d5] bg-[#f4f8f3] p-3 text-xs text-[#234126]">
          <span className="font-mono text-[10px] font-semibold uppercase tracking-wide">
            Expected Output:{' '}
          </span>
          <RichMathText text={content.expected_output} />
        </div>
      )}

      <div className="space-y-2">
        {content.milestones.map((ms, idx) => (
          <div key={ms.id} className="rounded-xl border border-[#e3ddd0] bg-[#fcfbf8] p-3">
            <div className="font-mono text-[10px] uppercase tracking-wide text-[#6b6557]">
              Milestone {idx + 1} · {ms.title}
            </div>
            <div className="mt-1 text-xs font-medium text-[#1f241d]">
              <RichMathText text={ms.deliverable} />
            </div>
            {ms.guidance && (
              <p className="m-0 mt-1 text-xs text-[#55594f]">
                <RichMathText text={ms.guidance} />
              </p>
            )}
          </div>
        ))}
      </div>

      {content.evaluation_rubric && content.evaluation_rubric.length > 0 && (
        <div className="rounded-xl border border-[#ded8ca] bg-[#f7f4ec] p-3 text-xs text-[#3f443c]">
          <div className="mb-1 font-mono text-[10px] font-semibold uppercase tracking-wide text-[#6b6557]">
            Evaluation Rubric
          </div>
          <ul className="m-0 space-y-1 pl-4">
            {content.evaluation_rubric.map((item, idx) => (
              <li key={idx}>
                <RichMathText text={item} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export function ClassroomSceneRenderer({
  scene,
  sections = [],
  onInspectPage,
  onTriggerControl,
  onQuizAnswered,
}: ClassroomSceneRendererProps) {
  const [showTranscript, setShowTranscript] = useState(false)

  function renderBody() {
    const c = scene.content
    switch (c.kind) {
      case 'lecture_slide':
        return <SlideSceneCard content={c} onInspectPage={onInspectPage} />
      case 'whiteboard_explanation':
        return <WhiteboardSceneCard content={c} />
      case 'derivation':
        return <DerivationSceneCard content={c} />
      case 'diagram':
        return <DiagramSceneCard content={c} onInspectPage={onInspectPage} />
      case 'interactive_simulation':
        return <InteractiveSimulationSceneCard content={c} onInspectPage={onInspectPage} />
      case 'worked_example':
        return <WorkedExampleSceneCard content={c} />
      case 'discussion':
        return <DiscussionSceneCard content={c} />
      case 'quiz':
        return <QuizSceneCard content={c} onQuizAnswered={onQuizAnswered} />
      case 'project_activity':
        return <ProjectSceneCard content={c} />
      default:
        return (
          <div className="rounded-xl border border-[#e6c4b5] bg-[#fdf4ef] p-3 text-xs text-[#7a351c]">
            Unsupported scene payload kind. Falling back to scene overview: {scene.explanation}
          </div>
        )
    }
  }

  return (
    <article
      data-scene-id={scene.scene_id}
      data-scene-type={scene.scene_type}
      className="space-y-4 rounded-2xl border border-[#ded8ca] bg-[#fcfbf8] p-4 shadow-xs sm:p-6"
    >
      <header className="space-y-2 border-b border-[#ece7dc] pb-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-[#2d3b31] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[#fcfbf7]">
              {SCENE_TYPE_LABELS[scene.scene_type] ?? scene.scene_type}
            </span>
            <span className="rounded-full border border-[#ded8ca] bg-[#fbf8f2] px-2 py-0.5 font-mono text-[10px] text-[#55594f]">
              ~{formatDuration(scene.estimated_duration_seconds)}
            </span>
          </div>

          <button
            type="button"
            onClick={() => setShowTranscript((v) => !v)}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#d9d2c3] bg-white px-2.5 py-1 font-mono text-[10px] text-[#2d3b31] hover:border-[#2d3b31]"
          >
            <Volume2 className="h-3 w-3" />
            <span>{showTranscript ? 'Hide Narration' : 'Teacher Script'}</span>
          </button>
        </div>

        <h3 className="m-0 font-serif text-xl font-medium text-[#1f241d]">{scene.title}</h3>
        <p className="m-0 text-xs font-medium text-[#3c5942]">
          Objective: {scene.learning_objective}
        </p>
        <p className="m-0 text-sm leading-relaxed text-[#4f5449]">
          <RichMathText text={scene.explanation} />
        </p>
        {((scene.prerequisite_concepts && scene.prerequisite_concepts.length > 0) ||
          (scene.taught_concepts && scene.taught_concepts.length > 0)) && (
          <div className="flex flex-wrap items-center gap-1.5 pt-1">
            {scene.prerequisite_concepts?.slice(0, 3).map((c, idx) => (
              <span
                key={`pre-${idx}`}
                className="rounded-full border border-[#ded8ca] bg-[#f7f4ec] px-2 py-0.5 font-mono text-[10px] text-[#5d594e]"
              >
                Prereq: {c}
              </span>
            ))}
            {scene.taught_concepts?.slice(0, 4).map((c, idx) => (
              <span
                key={`taught-${idx}`}
                className="rounded-full border border-[#c5d9c7] bg-[#f2f7f2] px-2 py-0.5 font-mono text-[10px] text-[#28452a]"
              >
                Concept: {c}
              </span>
            ))}
          </div>
        )}
      </header>

      {showTranscript && scene.narration?.spoken_text && (
        <section className="space-y-1.5 rounded-xl border border-[#ded8ca] bg-[#fbf8f2] p-3 text-xs text-[#3f443c]">
          <div className="font-mono text-[10px] uppercase tracking-wide text-[#6b6557]">
            Spoken Narration Script
          </div>
          <p className="m-0 leading-relaxed">{scene.narration.spoken_text}</p>
          {scene.narration.teacher_notes && (
            <p className="m-0 text-[#6b6557]">
              <strong>Teacher Note:</strong> {scene.narration.teacher_notes}
            </p>
          )}
        </section>
      )}

      <div>{renderBody()}</div>

      {scene.discussion_turns && scene.discussion_turns.length > 0 && (
        <section className="space-y-2 border-t border-[#ece7dc] pt-3">
          <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wide text-[#6b6557]">
            <MessageSquare className="h-3 w-3" />
            <span>Classroom Voices</span>
          </div>
          <div className="grid gap-2">
            {scene.discussion_turns.map((turn) => (
              <DiscussionTurnCard key={turn.turn_id} turn={turn} />
            ))}
          </div>
        </section>
      )}

      {(scene.grounding_note || (scene.grounding_claims && scene.grounding_claims.length > 0)) && (
        <section
          data-testid="scene-grounding-panel"
          className="space-y-2 rounded-xl border border-[#ece7dc] bg-[#fbf8f2] p-3 text-xs text-[#4f5449]"
        >
          <div className="font-mono text-[10px] font-semibold uppercase tracking-wide text-[#6b6557]">
            Source Traceability & Assumptions
          </div>
          {scene.grounding_note && (
            <p className="m-0 leading-relaxed">
              <RichMathText text={scene.grounding_note} />
            </p>
          )}
          {scene.grounding_claims && scene.grounding_claims.length > 0 && (
            <ul className="m-0 space-y-1.5 pl-0 list-none">
              {scene.grounding_claims.map((claim, idx) => {
                const basisStyle =
                  claim.basis === 'source_explicit'
                    ? 'border-[#c5d9c7] bg-[#eef5ee] text-[#234126]'
                    : claim.basis === 'illustrative_assumption'
                      ? 'border-[#e3d2b6] bg-[#faf3e6] text-[#6b4415]'
                      : 'border-[#ded8ca] bg-white text-[#4f5449]'
                const basisLabel =
                  claim.basis === 'source_explicit'
                    ? 'Source-explicit'
                    : claim.basis === 'illustrative_assumption'
                      ? 'Illustrative assumption'
                      : 'Domain background'
                return (
                  <li key={idx} className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full border px-2 py-0.5 font-mono text-[10px] ${basisStyle}`}
                    >
                      {basisLabel}
                    </span>
                    <span className="min-w-0 flex-1">
                      <RichMathText text={claim.claim} />
                    </span>
                    {claim.source_pages.length > 0 &&
                      claim.source_pages.map((p) => (
                        <button
                          key={p}
                          type="button"
                          onClick={() =>
                            onInspectPage?.(p, {
                              pageNumber: p,
                              evidenceId: claim.evidence_id ?? undefined,
                            })
                          }
                          className="cursor-pointer rounded-full border border-[#d6cfc0] bg-white px-2 py-0.5 font-mono text-[10px] text-[#2d3b31] hover:border-[#2d3b31]"
                        >
                          p. {p}
                        </button>
                      ))}
                  </li>
                )
              })}
            </ul>
          )}
        </section>
      )}

      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-[#ece7dc] pt-3">
        <div className="flex flex-wrap items-center gap-2">
          {scene.source_refs.length > 0 && onInspectPage && (
            <>
              <span className="inline-flex items-center gap-1 font-mono text-[10px] text-[#6b6557]">
                <BookOpenText className="h-3 w-3" />
                <span>Sources:</span>
              </span>
              <SourceRefList
                refs={scene.source_refs}
                sections={sections}
                onInspectPage={onInspectPage}
              />
            </>
          )}
        </div>

        {scene.interaction_controls && scene.interaction_controls.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            {scene.interaction_controls
              .filter((ctrl) => ctrl.enabled !== false)
              .map((ctrl) => (
                <button
                  key={ctrl.control_id}
                  type="button"
                  onClick={() => onTriggerControl?.(ctrl, scene)}
                  className="cursor-pointer rounded-full border border-[#d6cfc0] bg-[#fcfbf8] px-3 py-1 text-xs font-medium text-[#2d3b31] hover:border-[#2d3b31] hover:bg-[#eef3ee]"
                >
                  {ctrl.label}
                </button>
              ))}
          </div>
        )}
      </footer>
    </article>
  )
}
