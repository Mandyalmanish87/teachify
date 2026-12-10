import { useId, useMemo, useState, type PointerEvent } from 'react'
import { ZoomIn, ZoomOut, RotateCcw, AlertCircle } from 'lucide-react'
import type { MathPlotPayload } from '../../types/visuals'
import { MathRenderer } from '../Math/MathRenderer'
import { samplePlotExpression } from './safeMathExpr'

const PLOT_COLORS: Record<string, string> = {
  pine: '#2d6040',
  terracotta: '#b85d38',
  amber: '#c2842c',
  slate: '#3e5c76',
  ink: '#1f241d',
}

interface MathPlotRendererProps {
  payload: MathPlotPayload
  compact?: boolean
  highlightedIds?: string[]
}

function niceTicks(min: number, max: number, targetCount = 5): number[] {
  const span = max - min
  if (!Number.isFinite(span) || span <= 0) return []
  const rawStep = span / targetCount
  const mag = Math.pow(10, Math.floor(Math.log10(rawStep)))
  const norm = rawStep / mag
  const step = norm < 1.5 ? 1 * mag : norm < 3.5 ? 2 * mag : norm < 7.5 ? 5 * mag : 10 * mag
  const start = Math.ceil(min / step) * step
  const ticks: number[] = []
  for (let v = start; v <= max + step * 1e-6; v += step) {
    const clean = Math.abs(v) < step * 1e-6 ? 0 : Number(v.toPrecision(4))
    ticks.push(clean)
    if (ticks.length > 14) break
  }
  return ticks
}

export function MathPlotRenderer({
  payload,
  compact = false,
  highlightedIds = [],
}: MathPlotRendererProps) {
  const clipUid = useId().replace(/:/g, '_')
  const highlightedSet = useMemo(() => new Set(highlightedIds), [highlightedIds])
  const baseX = payload.x_range
  const baseY = payload.y_range
  const [xRange, setXRange] = useState<[number, number]>(baseX)
  const [yRange, setYRange] = useState<[number, number]>(baseY)
  const [dragOrigin, setDragOrigin] = useState<{ cx: number; cy: number; xr: [number, number]; yr: [number, number] } | null>(null)
  const [inspectedPoint, setInspectedPoint] = useState<{
    x: number
    y: number
    seriesLabel: string
  } | null>(null)

  const invalidRange =
    !Number.isFinite(xRange[0]) ||
    !Number.isFinite(xRange[1]) ||
    xRange[0] >= xRange[1] ||
    !Number.isFinite(yRange[0]) ||
    !Number.isFinite(yRange[1]) ||
    yRange[0] >= yRange[1]

  const W = 620
  const H = compact ? 290 : 340
  const PAD_L = 56
  const PAD_R = 24
  const PAD_T = 22
  const PAD_B = 46
  const innerW = W - PAD_L - PAD_R
  const innerH = H - PAD_T - PAD_B

  const toPxX = (x: number) => PAD_L + ((x - xRange[0]) / (xRange[1] - xRange[0])) * innerW
  const toPxY = (y: number) => PAD_T + ((yRange[1] - y) / (yRange[1] - yRange[0])) * innerH

  const compiledSeries = useMemo(() => {
    if (invalidRange) return []
    return payload.series.map((s) => {
      if (s.kind === 'function') {
        const res = samplePlotExpression(s.expression ?? '', xRange[0], xRange[1], yRange[0], yRange[1])
        return { series: s, segments: res.segments, error: res.error }
      }
      if (s.kind === 'piecewise') {
        const segs = s.segments ?? []
        const allSegments: Array<Array<{ x: number; y: number }>> = []
        let errMsg: string | null = null
        for (const seg of segs) {
          const sx0 = Math.max(xRange[0], seg.x_min)
          const sx1 = Math.min(xRange[1], seg.x_max)
          if (sx0 >= sx1) continue
          const res = samplePlotExpression(seg.expression, sx0, sx1, yRange[0], yRange[1], 60)
          if (res.error) errMsg = res.error
          allSegments.push(...res.segments)
        }
        return { series: s, segments: allSegments, error: errMsg }
      }
      return {
        series: s,
        segments: s.points && s.points.length ? [s.points] : [],
        error: s.points && s.points.length ? null : 'Series has no data points.',
      }
    })
  }, [payload.series, xRange, yRange, invalidRange])

  const validationErrors = compiledSeries.filter((c) => c.error !== null)
  const xTicks = invalidRange ? [] : niceTicks(xRange[0], xRange[1], 6)
  const yTicks = invalidRange ? [] : niceTicks(yRange[0], yRange[1], 5)

  function handleZoom(factor: number) {
    const cx = (xRange[0] + xRange[1]) / 2
    const cy = (yRange[0] + yRange[1]) / 2
    const hx = ((xRange[1] - xRange[0]) / 2) * factor
    const hy = ((yRange[1] - yRange[0]) / 2) * factor
    if (hx < 1e-3 || hx > 1e5 || hy < 1e-3 || hy > 1e5) return
    setXRange([Number((cx - hx).toPrecision(4)), Number((cx + hx).toPrecision(4))])
    setYRange([Number((cy - hy).toPrecision(4)), Number((cy + hy).toPrecision(4))])
  }

  function handleResetView() {
    setXRange(baseX)
    setYRange(baseY)
    setInspectedPoint(null)
  }

  function handlePointerDown(e: PointerEvent<SVGSVGElement>) {
    setDragOrigin({ cx: e.clientX, cy: e.clientY, xr: xRange, yr: yRange })
  }

  function handlePointerMove(e: PointerEvent<SVGSVGElement>) {
    if (!dragOrigin) return
    const rect = e.currentTarget.getBoundingClientRect()
    if (!rect.width || !rect.height) return
    const dxNorm = ((e.clientX - dragOrigin.cx) / rect.width) * (W / innerW)
    const dyNorm = ((e.clientY - dragOrigin.cy) / rect.height) * (H / innerH)
    const spanX = dragOrigin.xr[1] - dragOrigin.xr[0]
    const spanY = dragOrigin.yr[1] - dragOrigin.yr[0]
    setXRange([dragOrigin.xr[0] - dxNorm * spanX, dragOrigin.xr[1] - dxNorm * spanX])
    setYRange([dragOrigin.yr[0] + dyNorm * spanY, dragOrigin.yr[1] + dyNorm * spanY])
  }

  function handlePointerUp() {
    setDragOrigin(null)
  }

  if (invalidRange) {
    return (
      <div role="alert" className="rounded-xl border border-[#e3c3be] bg-[#fbefed] p-3 text-xs text-[#8f2e24]">
        <AlertCircle className="mr-1.5 inline h-4 w-4" />
        Invalid axis bounds provided for plot ({String(xRange)} / {String(yRange)}).
      </div>
    )
  }

  if (!payload.series.length) {
    return (
      <div className="rounded-xl border border-dashed border-[#dcd6c7] bg-[#f8f6f0] p-4 text-center text-xs text-[#5c6155]">
        No mathematical series or experimental points are available to plot.
      </div>
    )
  }

  const clipId = `plot-clip-${clipUid}`

  return (
    <div className="space-y-2.5" aria-label="Mathematical plot renderer">
      {/* Toolbar: Zoom / Reset / Inspect Readout */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            aria-label="Zoom in plot"
            onClick={() => handleZoom(0.75)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-[#ded8ca] bg-white px-2 py-1 font-mono text-[10px] text-[#3c4036] hover:bg-[#efece3]"
          >
            <ZoomIn className="h-3 w-3" />
            <span>Zoom in</span>
          </button>
          <button
            type="button"
            aria-label="Zoom out plot"
            onClick={() => handleZoom(1.33)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-[#ded8ca] bg-white px-2 py-1 font-mono text-[10px] text-[#3c4036] hover:bg-[#efece3]"
          >
            <ZoomOut className="h-3 w-3" />
            <span>Zoom out</span>
          </button>
          <button
            type="button"
            aria-label="Reset plot view"
            onClick={handleResetView}
            className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-[#ded8ca] bg-white px-2 py-1 font-mono text-[10px] text-[#3c4036] hover:bg-[#efece3]"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Reset view</span>
          </button>
        </div>

        <span className="font-mono text-[10px] text-[#5c6155]" data-testid="plot-inspect-readout">
          {inspectedPoint
            ? `${inspectedPoint.seriesLabel}: (${inspectedPoint.x.toPrecision(3)}, ${inspectedPoint.y.toPrecision(3)})`
            : `x ∈ [${xRange[0].toPrecision(3)}, ${xRange[1].toPrecision(3)}]`}
        </span>
      </div>

      {validationErrors.length > 0 && (
        <div role="alert" className="rounded-lg border border-[#e3c3be] bg-[#fbefed] px-3 py-2 text-[11px] text-[#8f2e24]">
          {validationErrors.map((v) => (
            <div key={v.series.id}>
              Could not evaluate <strong>{v.series.label}</strong>: {v.error}
            </div>
          ))}
        </div>
      )}

      {/* Responsive SVG Cartesian Canvas */}
      <div className="overflow-hidden rounded-xl border border-[#ded8ca] bg-[#fcfbf8]">
        <svg
          role="img"
          aria-label={`Cartesian plot of ${payload.y_label} versus ${payload.x_label}`}
          viewBox={`0 0 ${W} ${H}`}
          className="block h-auto w-full select-none cursor-grab active:cursor-grabbing"
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerLeave={handlePointerUp}
        >
          <defs>
            <clipPath id={clipId}>
              <rect x={PAD_L} y={PAD_T} width={innerW} height={innerH} />
            </clipPath>
          </defs>

          <rect x={PAD_L} y={PAD_T} width={innerW} height={innerH} fill="#fcfbf8" />

          {/* Grid lines */}
          {payload.show_grid !== false && (
            <g stroke="#e8e2d5" strokeWidth={1}>
              {xTicks.map((t) => (
                <line key={`gx-${t}`} x1={toPxX(t)} y1={PAD_T} x2={toPxX(t)} y2={PAD_T + innerH} />
              ))}
              {yTicks.map((t) => (
                <line key={`gy-${t}`} x1={PAD_L} y1={toPxY(t)} x2={PAD_L + innerW} y2={toPxY(t)} />
              ))}
            </g>
          )}

          {/* Plot interior (clipped) */}
          <g clipPath={`url(#${clipId})`}>
            {/* Zero axes when inside viewport */}
            {xRange[0] <= 0 && xRange[1] >= 0 && (
              <line x1={toPxX(0)} y1={PAD_T} x2={toPxX(0)} y2={PAD_T + innerH} stroke="#9c988b" strokeWidth={1.3} />
            )}
            {yRange[0] <= 0 && yRange[1] >= 0 && (
              <line x1={PAD_L} y1={toPxY(0)} x2={PAD_L + innerW} y2={toPxY(0)} stroke="#9c988b" strokeWidth={1.3} />
            )}

            {/* Highlighted regions */}
            {(payload.annotations ?? [])
              .filter((a) => a.kind === 'region' && a.x2 != null && a.y2 != null)
              .map((reg) => {
                const rx1 = toPxX(reg.x)
                const rx2 = toPxX(reg.x2!)
                const ry1 = toPxY(reg.y)
                const ry2 = toPxY(reg.y2!)
                return (
                  <rect
                    key={reg.id}
                    x={Math.min(rx1, rx2)}
                    y={Math.min(ry1, ry2)}
                    width={Math.abs(rx2 - rx1)}
                    height={Math.abs(ry2 - ry1)}
                    fill="rgba(194, 132, 44, 0.14)"
                    stroke="#c2842c"
                    strokeDasharray="4 3"
                  />
                )
              })}

            {/* Data series */}
            {compiledSeries.map(({ series, segments }) => {
              const color = PLOT_COLORS[series.color ?? 'pine'] ?? '#2d6040'
              if (series.kind === 'bar') {
                const pts = segments[0] ?? []
                const barW = Math.max(8, Math.min(28, innerW / Math.max(4, pts.length * 2)))
                const basePy = toPxY(Math.max(yRange[0], Math.min(yRange[1], 0)))
                return (
                  <g key={series.id} data-series-id={series.id}>
                    {pts.map((pt, i) => {
                      const py = toPxY(pt.y)
                      return (
                        <rect
                          key={i}
                          x={toPxX(pt.x) - barW / 2}
                          y={Math.min(py, basePy)}
                          width={barW}
                          height={Math.max(2, Math.abs(basePy - py))}
                          rx={3}
                          fill={color}
                          opacity={0.85}
                          onClick={() => setInspectedPoint({ x: pt.x, y: pt.y, seriesLabel: series.label })}
                        />
                      )
                    })}
                  </g>
                )
              }

              return (
                <g key={series.id} data-series-id={series.id}>
                  {series.kind !== 'scatter' &&
                    segments.map((seg, sIdx) => {
                      if (seg.length < 2) return null
                      const d = seg
                        .map((pt, pIdx) => `${pIdx === 0 ? 'M' : 'L'}${toPxX(pt.x).toFixed(1)},${toPxY(pt.y).toFixed(1)}`)
                        .join(' ')
                      return (
                        <path
                          key={sIdx}
                          d={d}
                          fill="none"
                          stroke={color}
                          strokeWidth={2.3}
                          strokeDasharray={series.dashed ? '6 4' : undefined}
                        />
                      )
                    })}

                  {(series.kind === 'scatter' || series.kind === 'line') &&
                    (segments[0] ?? []).map((pt, pIdx) => (
                      <circle
                        key={pIdx}
                        cx={toPxX(pt.x)}
                        cy={toPxY(pt.y)}
                        r={4}
                        fill={color}
                        stroke="#fcfbf8"
                        strokeWidth={1.3}
                        className="cursor-pointer"
                        onClick={() => setInspectedPoint({ x: pt.x, y: pt.y, seriesLabel: series.label })}
                      />
                    ))}

                  {/* Clickable hover sample nodes along continuous functions */}
                  {(series.kind === 'function' || series.kind === 'piecewise') &&
                    segments
                      .flat()
                      .filter((_, i) => i % 16 === 0)
                      .map((pt, pIdx) => (
                        <circle
                          key={`probe-${pIdx}`}
                          cx={toPxX(pt.x)}
                          cy={toPxY(pt.y)}
                          r={3.2}
                          fill={color}
                          opacity={0.72}
                          className="cursor-pointer hover:opacity-100"
                          onClick={() => setInspectedPoint({ x: pt.x, y: pt.y, seriesLabel: series.label })}
                        />
                      ))}
                </g>
              )
            })}

            {/* Tangent segments & Marked points / intersections */}
            {(payload.annotations ?? []).map((ann) => {
              const color = PLOT_COLORS[ann.tone ?? 'terracotta'] ?? '#b85d38'
              const px = toPxX(ann.x)
              const py = toPxY(ann.y)
              if (ann.kind === 'tangent' && ann.slope != null) {
                const dx = (xRange[1] - xRange[0]) * 0.16
                const xL = ann.x - dx
                const yL = ann.y - ann.slope * dx
                const xR = ann.x + dx
                const yR = ann.y + ann.slope * dx
                return (
                  <g key={ann.id} data-plot-annotation={ann.id}>
                    <line
                      x1={toPxX(xL)}
                      y1={toPxY(yL)}
                      x2={toPxX(xR)}
                      y2={toPxY(yR)}
                      stroke={color}
                      strokeWidth={1.8}
                      strokeDasharray="5 3"
                    />
                    <circle cx={px} cy={py} r={4.5} fill={color} stroke="#fff" strokeWidth={1.5} />
                    <text x={px + 7} y={py - 8} fontSize={10.5} fontWeight={600} fill={color}>
                      {ann.label}
                    </text>
                  </g>
                )
              }
              if (ann.kind === 'region') return null
              const isHl = highlightedSet.has(ann.id)
              return (
                <g key={ann.id} data-plot-annotation={ann.id}>
                  {isHl && (
                    <circle
                      cx={px}
                      cy={py}
                      r={10}
                      fill="rgba(184, 93, 56, 0.22)"
                      stroke="#b85d38"
                      strokeWidth={1.5}
                    />
                  )}
                  <circle
                    cx={px}
                    cy={py}
                    r={isHl ? 6.5 : ann.kind === 'intersection' ? 5.5 : 4.5}
                    fill={ann.kind === 'intersection' ? '#fff' : color}
                    stroke={isHl ? '#1f241d' : color}
                    strokeWidth={2}
                    className="cursor-pointer"
                    onClick={() => setInspectedPoint({ x: ann.x, y: ann.y, seriesLabel: ann.label })}
                  />
                  <text x={Math.min(PAD_L + innerW - 90, px + 8)} y={Math.max(PAD_T + 14, py - 8)} fontSize={10.5} fontWeight={600} fill={color}>
                    {ann.label}
                  </text>
                </g>
              )
            })}
          </g>

          {/* Outer Plot Frame */}
          <rect x={PAD_L} y={PAD_T} width={innerW} height={innerH} fill="none" stroke="#c8c2b3" strokeWidth={1.2} />

          {/* X Tick Labels */}
          {xTicks.map((t) => (
            <text
              key={`xt-${t}`}
              x={toPxX(t)}
              y={PAD_T + innerH + 15}
              textAnchor="middle"
              fontSize={9.5}
              fontFamily="DM Mono, monospace"
              fill="#696d61"
            >
              {t}
            </text>
          ))}

          {/* Y Tick Labels */}
          {yTicks.map((t) => (
            <text
              key={`yt-${t}`}
              x={PAD_L - 7}
              y={toPxY(t) + 3}
              textAnchor="end"
              fontSize={9.5}
              fontFamily="DM Mono, monospace"
              fill="#696d61"
            >
              {t}
            </text>
          ))}

          {/* Axis Titles */}
          <text
            x={PAD_L + innerW / 2}
            y={H - 8}
            textAnchor="middle"
            fontSize={11}
            fontWeight={600}
            fill="#2d3b31"
          >
            {payload.x_label}
            {payload.x_unit ? ` (${payload.x_unit})` : ''}
          </text>
          <text
            x={16}
            y={PAD_T + innerH / 2}
            textAnchor="middle"
            fontSize={11}
            fontWeight={600}
            fill="#2d3b31"
            transform={`rotate(-90 16 ${PAD_T + innerH / 2})`}
          >
            {payload.y_label}
            {payload.y_unit ? ` (${payload.y_unit})` : ''}
          </text>
        </svg>
      </div>

      {/* Series Legend with KaTeX Mathematical Expressions */}
      {payload.show_legend !== false && (
        <div className="flex flex-wrap items-center gap-2">
          {payload.series.map((s) => {
            const color = PLOT_COLORS[s.color ?? 'pine'] ?? '#2d6040'
            return (
              <div
                key={`leg-${s.id}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#e3ddd0] bg-[#fcfbf7] px-2.5 py-1 text-[11px] text-[#2d3129]"
              >
                <span
                  aria-hidden="true"
                  className="inline-block h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: color }}
                />
                <span className="font-medium">{s.label}</span>
                {s.latex && (
                  <span className="border-l border-[#e3ddd0] pl-1.5">
                    <MathRenderer latex={s.latex} displayMode={false} />
                  </span>
                )}
              </div>
            )
          })}
        </div>
      )}

      {payload.data_provenance_note && (
        <p className="m-0 font-mono text-[10px] text-[#6d7064]">
          Data provenance: {payload.data_provenance_note}
        </p>
      )}
    </div>
  )
}
