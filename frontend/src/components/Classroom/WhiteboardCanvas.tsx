import { useRef, useState, type PointerEvent } from 'react'
import { MathRenderer } from '../Math/MathRenderer'
import { VisualComponentRenderer } from '../Visuals/VisualComponentRenderer'
import { CANVAS_HEIGHT, CANVAS_WIDTH, type ReconstructedSceneState } from './whiteboardSceneReducer'
import type {
  AnnotationObject,
  ArrowObject,
  CircleObject,
  ConnectorObject,
  EllipseObject,
  EquationObject,
  GroupObject,
  HighlightObject,
  LabelObject,
  LineObject,
  Point2D,
  PolygonObject,
  RectObject,
  StudentAnnotation,
  StudentAnnotationTool,
  TextObject,
  VisualComponentObject,
  WhiteboardObject,
} from '../../types/whiteboard'

const THEME_COLORS: Record<string, string> = {
  ink: '#1f241d',
  pine: '#2d3b31',
  terracotta: '#b85d38',
  amber: '#c2842c',
  sage: '#edf3ed',
  paper: '#fcfbf8',
  none: 'none',
  transparent: 'transparent',
}

function resolveColor(token: string | undefined, fallback: string): string {
  if (!token) return fallback
  const trimmed = token.trim()
  if (trimmed in THEME_COLORS) return THEME_COLORS[trimmed]
  if (/^#[0-9A-Fa-f]{3,8}$/.test(trimmed)) return trimmed
  return fallback
}

function arrowMarkerUrl(stroke: string | undefined): string {
  const c = (stroke ?? '').trim().toLowerCase()
  if (c === 'terracotta' || c === '#b85d38') return 'url(#wb-arrow-terracotta)'
  if (c === 'pine' || c === '#2d3b31') return 'url(#wb-arrow-pine)'
  if (c === 'amber' || c === '#c2842c') return 'url(#wb-arrow-amber)'
  return 'url(#wb-arrow-ink)'
}

function wrapLines(text: string, maxChars: number): string[] {
  const words = text.trim().split(/\s+/)
  const lines: string[] = []
  let current = ''
  for (const w of words) {
    if (!current) {
      current = w
    } else if (`${current} ${w}`.length <= maxChars) {
      current = `${current} ${w}`
    } else {
      lines.push(current)
      current = w
    }
    if (lines.length >= 4) break
  }
  if (current && lines.length < 4) lines.push(current)
  return lines
}

function renderObjectSvg(
  obj: WhiteboardObject,
  highlightedIds: Set<string>,
  animateClass: string,
  strokeAnimClass: string,
) {
  const isHighlighted = Boolean(obj.highlighted) || highlightedIds.has(obj.id)
  const opacity = obj.opacity ?? 1
  if (obj.visible === false) return null

  switch (obj.type) {
    case 'rect': {
      const r = obj as RectObject
      const fill = resolveColor(r.fill, '#fcfbf8')
      const stroke = isHighlighted ? '#c2842c' : resolveColor(r.stroke, '#1f241d')
      const lines = r.label ? wrapLines(r.label, Math.max(8, Math.floor(r.width / 7.5))) : []
      return (
        <g key={r.id} data-object-id={r.id} data-object-type="rect" opacity={opacity} className={animateClass}>
          <rect
            x={r.x}
            y={r.y}
            width={r.width}
            height={r.height}
            rx={r.rx ?? 8}
            fill={fill}
            stroke={stroke}
            strokeWidth={isHighlighted ? 2.6 : 1.7}
          />
          {lines.length > 0 && (
            <text
              x={r.x + r.width / 2}
              y={r.y + r.height / 2 - (lines.length - 1) * 6.5}
              textAnchor="middle"
              dominantBaseline="middle"
              fontSize={11.5}
              fontWeight={600}
              fill="#1f241d"
              fontFamily="DM Sans, sans-serif"
            >
              {lines.map((line, i) => (
                <tspan key={i} x={r.x + r.width / 2} dy={i === 0 ? 0 : 13.5}>
                  {line}
                </tspan>
              ))}
            </text>
          )}
        </g>
      )
    }

    case 'circle': {
      const c = obj as CircleObject
      const fill = resolveColor(c.fill, '#fcfbf8')
      const stroke = isHighlighted ? '#c2842c' : resolveColor(c.stroke, '#2d3b31')
      return (
        <g key={c.id} data-object-id={c.id} data-object-type="circle" opacity={opacity} className={animateClass}>
          <circle
            cx={c.cx}
            cy={c.cy}
            r={c.r}
            fill={fill}
            stroke={stroke}
            strokeWidth={isHighlighted ? 2.8 : 1.8}
          />
          {c.label && (
            <text
              x={c.cx}
              y={c.cy}
              textAnchor="middle"
              dominantBaseline="middle"
              fontSize={11}
              fontWeight={600}
              fill="#1f241d"
            >
              {c.label}
            </text>
          )}
        </g>
      )
    }

    case 'ellipse': {
      const e = obj as EllipseObject
      const fill = resolveColor(e.fill, '#edf3ed')
      const stroke = isHighlighted ? '#c2842c' : resolveColor(e.stroke, '#2d3b31')
      return (
        <g key={e.id} data-object-id={e.id} data-object-type="ellipse" opacity={opacity} className={animateClass}>
          <ellipse
            cx={e.cx}
            cy={e.cy}
            rx={e.rx}
            ry={e.ry}
            fill={fill}
            stroke={stroke}
            strokeWidth={isHighlighted ? 2.6 : 1.8}
          />
          {e.label && (
            <text x={e.cx} y={e.cy} textAnchor="middle" dominantBaseline="middle" fontSize={11.5} fontWeight={600} fill="#1f241d">
              {e.label}
            </text>
          )}
        </g>
      )
    }

    case 'polygon': {
      const p = obj as PolygonObject
      const pts = p.points.map((pt) => `${pt.x},${pt.y}`).join(' ')
      return (
        <g key={p.id} data-object-id={p.id} data-object-type="polygon" opacity={opacity} className={animateClass}>
          <polygon
            points={pts}
            fill={resolveColor(p.fill, '#edf3ed')}
            stroke={isHighlighted ? '#c2842c' : resolveColor(p.stroke, '#2d3b31')}
            strokeWidth={1.8}
          />
        </g>
      )
    }

    case 'line': {
      const l = obj as LineObject
      const stroke = isHighlighted ? '#c2842c' : resolveColor(l.stroke, '#1f241d')
      return (
        <g key={l.id} data-object-id={l.id} data-object-type="line" opacity={opacity}>
          <line
            x1={l.x1}
            y1={l.y1}
            x2={l.x2}
            y2={l.y2}
            stroke={stroke}
            strokeWidth={l.stroke_width ?? 2}
            strokeDasharray={l.dashed ? '6 4' : undefined}
            strokeLinecap="round"
            className={strokeAnimClass}
          />
          {l.label && (
            <text
              x={(l.x1 + l.x2) / 2}
              y={(l.y1 + l.y2) / 2 - 6}
              textAnchor="middle"
              fontSize={10}
              fontFamily="DM Mono, monospace"
              fill="#5c6155"
            >
              {l.label}
            </text>
          )}
        </g>
      )
    }

    case 'arrow': {
      const a = obj as ArrowObject
      const stroke = isHighlighted ? '#c2842c' : resolveColor(a.stroke, '#b85d38')
      const mx = (a.x1 + a.x2) / 2
      const my = (a.y1 + a.y2) / 2
      return (
        <g key={a.id} data-object-id={a.id} data-object-type="arrow" opacity={opacity}>
          <line
            x1={a.x1}
            y1={a.y1}
            x2={a.x2}
            y2={a.y2}
            stroke={stroke}
            strokeWidth={a.stroke_width ?? 2.4}
            strokeLinecap="round"
            markerEnd={arrowMarkerUrl(a.stroke)}
            className={strokeAnimClass}
          />
          {a.label && (
            <g transform={`translate(${mx}, ${my - 10})`}>
              <rect x={-16} y={-8} width={32} height={15} rx={4} fill="#fcfbf8" stroke="#e3ddd0" strokeWidth={1} />
              <text
                x={0}
                y={0}
                textAnchor="middle"
                dominantBaseline="middle"
                fontSize={10.5}
                fontWeight={700}
                fontFamily="DM Mono, monospace"
                fill={stroke}
              >
                {a.label}
              </text>
            </g>
          )}
        </g>
      )
    }

    case 'connector': {
      const c = obj as ConnectorObject
      const stroke = isHighlighted ? '#c2842c' : resolveColor(c.stroke, '#2d3b31')
      const midX = (c.from_x + c.to_x) / 2
      const midY = (c.from_y + c.to_y) / 2
      const pathD =
        c.curve && c.curve !== 0
          ? `M ${c.from_x} ${c.from_y} Q ${midX} ${midY + c.curve} ${c.to_x} ${c.to_y}`
          : `M ${c.from_x} ${c.from_y} L ${c.to_x} ${c.to_y}`
      return (
        <g key={c.id} data-object-id={c.id} data-object-type="connector" opacity={opacity}>
          <path
            d={pathD}
            fill="none"
            stroke={stroke}
            strokeWidth={c.stroke_width ?? 2}
            strokeLinecap="round"
            markerEnd={c.arrow_end ? arrowMarkerUrl(c.stroke) : undefined}
            className={strokeAnimClass}
          />
          {c.label && (
            <text
              x={midX}
              y={midY + (c.curve ?? 0) / 2 - 6}
              textAnchor="middle"
              fontSize={10}
              fontFamily="DM Mono, monospace"
              fill={stroke}
            >
              {c.label}
            </text>
          )}
        </g>
      )
    }

    case 'text': {
      const t = obj as TextObject
      const lines = wrapLines(t.text, Math.max(18, Math.floor((t.width ?? 260) / 7)))
      return (
        <g key={t.id} data-object-id={t.id} data-object-type="text" opacity={opacity} className={animateClass}>
          <text
            x={t.x}
            y={t.y}
            textAnchor={t.align ?? 'start'}
            fontSize={t.font_size ?? 14}
            fontWeight={600}
            fill={resolveColor(t.color, '#1f241d')}
            fontFamily="Playfair Display, Georgia, serif"
          >
            {lines.map((line, i) => (
              <tspan key={i} x={t.x} dy={i === 0 ? 0 : (t.font_size ?? 14) + 3}>
                {line}
              </tspan>
            ))}
          </text>
        </g>
      )
    }

    case 'label': {
      const lbl = obj as LabelObject
      const toneFill =
        lbl.tone === 'terracotta'
          ? '#faece5'
          : lbl.tone === 'pine'
            ? '#e8f1e7'
            : lbl.tone === 'amber'
              ? '#faf0df'
              : '#f4f1e8'
      const toneText =
        lbl.tone === 'terracotta'
          ? '#9b4322'
          : lbl.tone === 'pine'
            ? '#2d4e31'
            : lbl.tone === 'amber'
              ? '#84531d'
              : '#3c4037'
      const pillW = Math.min(240, Math.max(26, lbl.text.length * 7 + 14))
      const pillX =
        lbl.anchor === 'start' ? lbl.x : lbl.anchor === 'end' ? lbl.x - pillW : lbl.x - pillW / 2
      return (
        <g key={lbl.id} data-object-id={lbl.id} data-object-type="label" opacity={opacity} className={animateClass}>
          <rect x={pillX} y={lbl.y - 10} width={pillW} height={20} rx={10} fill={toneFill} stroke="#ded8ca" strokeWidth={0.9} />
          <text
            x={pillX + pillW / 2}
            y={lbl.y + 1}
            textAnchor="middle"
            dominantBaseline="middle"
            fontSize={10.5}
            fontWeight={600}
            fontFamily="DM Mono, monospace"
            fill={toneText}
          >
            {lbl.text}
          </text>
        </g>
      )
    }

    case 'equation': {
      const eq = obj as EquationObject
      const w = eq.width ?? 280
      const h = eq.height ?? 62
      const accent = isHighlighted ? '#c2842c' : resolveColor(eq.color, '#2d3b31')
      return (
        <g
          key={eq.id}
          data-object-id={eq.id}
          data-object-type="equation"
          data-equation-latex={eq.latex}
          opacity={opacity}
          className={animateClass}
        >
          <rect
            x={eq.x}
            y={eq.y}
            width={w}
            height={h}
            rx={10}
            fill="#f8f6f0"
            stroke={isHighlighted ? '#c2842c' : '#d8d2c3'}
            strokeWidth={isHighlighted ? 2.2 : 1.4}
          />
          <rect x={eq.x} y={eq.y + 6} width={4} height={h - 12} rx={2} fill={accent} />
          <foreignObject
            x={eq.x + 11}
            y={eq.y + 4}
            width={Math.max(40, w - 18)}
            height={Math.max(28, h - 8)}
          >
            <div
              {...({ xmlns: 'http://www.w3.org/1999/xhtml' } as Record<string, string>)}
              className="als-math-svg-card flex h-full w-full flex-col justify-center overflow-hidden text-left"
            >
              {eq.label && (
                <div className="truncate font-mono text-[9.5px] font-semibold tracking-[0.04em] text-[#696d61] uppercase leading-tight">
                  {eq.label}
                </div>
              )}
              <div className="max-w-full overflow-x-auto overflow-y-hidden py-0.5 text-[12px] font-medium leading-tight text-[#1f241d]">
                <MathRenderer latex={eq.latex} compact />
              </div>
              {eq.description && h >= 58 && (
                <div className="truncate text-[9px] leading-tight text-[#5c6155]">
                  {eq.description}
                </div>
              )}
            </div>
          </foreignObject>
        </g>
      )
    }

    case 'highlight': {
      const hl = obj as HighlightObject
      const stroke =
        hl.tone === 'terracotta' ? '#b85d38' : hl.tone === 'pine' ? '#436b4f' : '#c2842c'
      const fill =
        hl.tone === 'terracotta'
          ? 'rgba(184, 93, 56, 0.10)'
          : hl.tone === 'pine'
            ? 'rgba(67, 107, 79, 0.10)'
            : 'rgba(229, 179, 80, 0.16)'
      return (
        <g
          key={hl.id}
          data-object-id={hl.id}
          data-object-type="highlight"
          className={animateClass}
        >
          <rect
            x={hl.x}
            y={hl.y}
            width={hl.width}
            height={hl.height}
            rx={10}
            fill={fill}
            stroke={stroke}
            strokeWidth={2}
            strokeDasharray="6 3"
          />
        </g>
      )
    }

    case 'annotation': {
      const ann = obj as AnnotationObject
      const lines = wrapLines(ann.text, 44)
      const boxW = Math.min(314, Math.max(150, lines[0]?.length * 6.8 + 24 || 200))
      const boxH = Math.max(36, lines.length * 14 + 16)
      return (
        <g key={ann.id} data-object-id={ann.id} data-object-type="annotation" opacity={opacity} className={animateClass}>
          <rect x={ann.x} y={ann.y} width={boxW} height={boxH} rx={8} fill="#faf3e6" stroke="#d9a648" strokeWidth={1.3} />
          <text x={ann.x + 10} y={ann.y + 18} fontSize={10.5} fontWeight={500} fill="#5a4229">
            {lines.map((line, i) => (
              <tspan key={i} x={ann.x + 10} dy={i === 0 ? 0 : 14}>
                {line}
              </tspan>
            ))}
          </text>
        </g>
      )
    }

    case 'group': {
      const grp = obj as GroupObject
      return (
        <g
          key={grp.id}
          data-object-id={grp.id}
          data-object-type="group"
          transform={`translate(${grp.x}, ${grp.y})`}
          opacity={opacity}
          className={animateClass}
        >
          {grp.children.map((child) => renderObjectSvg(child, highlightedIds, '', ''))}
        </g>
      )
    }

    case 'visual_component': {
      const vc = obj as VisualComponentObject
      const x = vc.visual.x ?? 12
      const y = vc.visual.y ?? 10
      const w = vc.visual.width ?? 776
      const h = vc.visual.height ?? 438
      return (
        <g
          key={vc.id}
          data-object-id={vc.id}
          data-object-type="visual_component"
          opacity={opacity}
          className={animateClass}
        >
          <foreignObject x={x} y={y} width={w} height={h}>
            <div
              {...({ xmlns: 'http://www.w3.org/1999/xhtml' } as Record<string, string>)}
              className="h-full w-full overflow-y-auto"
            >
              <VisualComponentRenderer spec={vc.visual} compact />
            </div>
          </foreignObject>
        </g>
      )
    }

    default:
      return null
  }
}

interface WhiteboardCanvasProps {
  title: string
  sceneState: ReconstructedSceneState
  animate: boolean
  reducedMotion: boolean
  activeTool: StudentAnnotationTool
  annotations: StudentAnnotation[]
  annotationsVisible: boolean
  onAddAnnotation: (annotation: StudentAnnotation) => void
}

export function WhiteboardCanvas({
  title,
  sceneState,
  animate,
  reducedMotion,
  activeTool,
  annotations,
  annotationsVisible,
  onAddAnnotation,
}: WhiteboardCanvasProps) {
  const svgRef = useRef<SVGSVGElement | null>(null)
  const [draftPoints, setDraftPoints] = useState<Point2D[]>([])
  const [draftRectStart, setDraftRectStart] = useState<Point2D | null>(null)
  const [draftRectEnd, setDraftRectEnd] = useState<Point2D | null>(null)
  const [noteInputPos, setNoteInputPos] = useState<Point2D | null>(null)
  const [noteText, setNoteText] = useState('')

  function toBoardCoords(e: PointerEvent<SVGSVGElement>): Point2D {
    const svg = svgRef.current
    if (!svg) return { x: 120, y: 120 }
    const rect = svg.getBoundingClientRect()
    if (!rect.width || !rect.height) return { x: 120, y: 120 }
    return {
      x: Math.max(0, Math.min(CANVAS_WIDTH, ((e.clientX - rect.left) / rect.width) * CANVAS_WIDTH)),
      y: Math.max(0, Math.min(CANVAS_HEIGHT, ((e.clientY - rect.top) / rect.height) * CANVAS_HEIGHT)),
    }
  }

  function handlePointerDown(e: PointerEvent<SVGSVGElement>) {
    if (activeTool === 'none') return
    const pt = toBoardCoords(e)
    if (activeTool === 'pen') {
      setDraftPoints([pt])
    } else if (activeTool === 'highlight_region') {
      setDraftRectStart(pt)
      setDraftRectEnd(pt)
    } else if (activeTool === 'note') {
      setNoteInputPos(pt)
      setNoteText('')
    }
  }

  function handlePointerMove(e: PointerEvent<SVGSVGElement>) {
    if (activeTool === 'pen' && draftPoints.length > 0) {
      setDraftPoints((prev) => [...prev, toBoardCoords(e)])
    } else if (activeTool === 'highlight_region' && draftRectStart) {
      setDraftRectEnd(toBoardCoords(e))
    }
  }

  function handlePointerUp() {
    if (activeTool === 'pen' && draftPoints.length >= 2) {
      onAddAnnotation({
        id: `stu_pen_${Date.now().toString(36)}`,
        kind: 'pen',
        points: draftPoints,
      })
    } else if (activeTool === 'highlight_region' && draftRectStart && draftRectEnd) {
      const x = Math.min(draftRectStart.x, draftRectEnd.x)
      const y = Math.min(draftRectStart.y, draftRectEnd.y)
      const width = Math.max(18, Math.abs(draftRectEnd.x - draftRectStart.x))
      const height = Math.max(18, Math.abs(draftRectEnd.y - draftRectStart.y))
      onAddAnnotation({
        id: `stu_hl_${Date.now().toString(36)}`,
        kind: 'highlight_region',
        x,
        y,
        width,
        height,
      })
    }
    setDraftPoints([])
    setDraftRectStart(null)
    setDraftRectEnd(null)
  }

  function handleSubmitNote() {
    if (!noteInputPos || !noteText.trim()) {
      setNoteInputPos(null)
      return
    }
    onAddAnnotation({
      id: `stu_note_${Date.now().toString(36)}`,
      kind: 'note',
      x: Math.min(620, noteInputPos.x),
      y: Math.min(410, noteInputPos.y),
      text: noteText.trim().slice(0, 120),
    })
    setNoteInputPos(null)
    setNoteText('')
  }

  if (sceneState.validationError) {
    return (
      <div
        role="alert"
        className="rounded-xl border border-[#e3c3be] bg-[#fbefed] p-4 text-xs text-[#8f2e24]"
      >
        Invalid whiteboard scene rejected for safety: {sceneState.validationError}
      </div>
    )
  }

  const animationsEnabled = animate && !reducedMotion

  return (
    <div className="relative overflow-hidden rounded-xl border border-[#ded8ca] bg-[#fcfbf8]">
      <svg
        ref={svgRef}
        viewBox={`0 0 ${CANVAS_WIDTH} ${CANVAS_HEIGHT}`}
        role="img"
        aria-label={`Interactive visual board: ${title}`}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        className={`block h-auto w-full select-none ${activeTool !== 'none' ? 'cursor-crosshair touch-none' : ''}`}
      >
        <defs>
          <marker id="wb-arrow-ink" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#1f241d" />
          </marker>
          <marker id="wb-arrow-pine" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#2d3b31" />
          </marker>
          <marker id="wb-arrow-terracotta" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#b85d38" />
          </marker>
          <marker id="wb-arrow-amber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#c2842c" />
          </marker>
        </defs>

        {/* Grounded AI/Lesson Scene Layer */}
        {sceneState.objects.map((obj) => {
          const isNew = sceneState.newlyAddedIds.has(obj.id)
          const animFade = animationsEnabled && isNew ? 'wb-fade-in' : ''
          const animStroke = animationsEnabled && isNew ? 'wb-draw-stroke' : ''
          return renderObjectSvg(obj, sceneState.highlightedIds, animFade, animStroke)
        })}

        {/* Isolated Student Annotations Layer (never mutates AI teaching objects) */}
        {annotationsVisible && (
          <g data-layer="student-annotations">
            {annotations.map((ann) => {
              if (ann.kind === 'pen') {
                const pts = ann.points.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
                return (
                  <polyline
                    key={ann.id}
                    points={pts}
                    fill="none"
                    stroke="#3e5c76"
                    strokeWidth={2.2}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                )
              }
              if (ann.kind === 'highlight_region') {
                return (
                  <rect
                    key={ann.id}
                    x={ann.x}
                    y={ann.y}
                    width={ann.width}
                    height={ann.height}
                    rx={6}
                    fill="rgba(247, 223, 171, 0.35)"
                    stroke="#d9a648"
                    strokeWidth={1.4}
                  />
                )
              }
              return (
                <g key={ann.id}>
                  <rect
                    x={ann.x}
                    y={ann.y}
                    width={Math.min(200, Math.max(90, ann.text.length * 7 + 18))}
                    height={26}
                    rx={6}
                    fill="#fff8e6"
                    stroke="#d4b56a"
                    strokeWidth={1.2}
                  />
                  <text x={ann.x + 8} y={ann.y + 16} fontSize={10.5} fill="#4f3d1d">
                    {ann.text}
                  </text>
                </g>
              )
            })}

            {draftPoints.length > 1 && (
              <polyline
                points={draftPoints.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')}
                fill="none"
                stroke="#3e5c76"
                strokeWidth={2.2}
                strokeLinecap="round"
              />
            )}

            {draftRectStart && draftRectEnd && (
              <rect
                x={Math.min(draftRectStart.x, draftRectEnd.x)}
                y={Math.min(draftRectStart.y, draftRectEnd.y)}
                width={Math.abs(draftRectEnd.x - draftRectStart.x)}
                height={Math.abs(draftRectEnd.y - draftRectStart.y)}
                fill="rgba(247, 223, 171, 0.3)"
                stroke="#d9a648"
              />
            )}
          </g>
        )}
      </svg>

      {noteInputPos && (
        <div className="border-t border-[#e5dfd2] bg-[#faf3e6] px-3 py-2 flex flex-wrap items-center gap-2 text-xs">
          <input
            type="text"
            aria-label="Student board note text"
            value={noteText}
            onChange={(e) => setNoteText(e.target.value)}
            placeholder="Add study note on board…"
            className="min-w-0 flex-1 rounded-lg border border-[#d9c4af] bg-white px-2.5 py-1 text-xs text-[#1f241d]"
          />
          <button
            type="button"
            onClick={handleSubmitNote}
            className="cursor-pointer rounded-lg bg-[#2d3b31] px-2.5 py-1 text-[11px] font-medium text-white"
          >
            Place Note
          </button>
          <button
            type="button"
            onClick={() => setNoteInputPos(null)}
            className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-[11px] text-[#5c6155]"
          >
            Cancel
          </button>
        </div>
      )}
    </div>
  )
}
