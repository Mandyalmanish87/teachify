import { useState } from 'react'
import type { ComparisonDiagramPayload, LabelledIllustrationPayload } from '../../types/visuals'
import { MathRenderer } from '../Math/MathRenderer'
import { RichMathText } from '../Math/RichMathText'

export function ComparisonDiagramRenderer({ payload }: { payload: ComparisonDiagramPayload }) {
  return (
    <div
      aria-label="Comparison diagram"
      className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
    >
      {payload.columns.map((col) => (
        <article
          key={col.id}
          data-comparison-col={col.id}
          className="flex flex-col justify-between rounded-xl border border-[#ded8ca] bg-[#fcfbf8] p-3.5"
        >
          <div>
            <div className="flex flex-wrap items-center justify-between gap-1.5 border-b border-[#ece7dc] pb-2">
              <h4 className="m-0 font-serif text-base font-medium text-[#1f241d]">{col.title}</h4>
              {col.badge && (
                <span className="rounded-full bg-[#e6efe5] px-2 py-0.5 font-mono text-[9.5px] text-[#355c37]">
                  {col.badge}
                </span>
              )}
            </div>
            <ul className="mt-2.5 mb-0 list-disc space-y-1.5 pl-4 text-xs text-[#2d3129]">
              {col.items.map((item, idx) => (
                <li key={idx}>
                  <RichMathText text={item} />
                </li>
              ))}
            </ul>
          </div>
          {col.equation_latex && (
            <div className="mt-3 pt-2 border-t border-[#ece7dc]">
              <MathRenderer latex={col.equation_latex} displayMode compact />
            </div>
          )}
        </article>
      ))}
    </div>
  )
}

export function LabelledIllustrationRenderer({ payload }: { payload: LabelledIllustrationPayload }) {
  const [selectedCalloutId, setSelectedCalloutId] = useState<string | null>(
    payload.callouts[0]?.id ?? null,
  )
  const W = 620
  const H = 300
  const active = payload.callouts.find((c) => c.id === selectedCalloutId) ?? payload.callouts[0]

  return (
    <div className="space-y-2.5" aria-label="Labelled structural illustration">
      <div className="overflow-hidden rounded-xl border border-[#ded8ca] bg-[#fcfbf8]">
        <svg role="img" aria-label={payload.base_structure_title} viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full">
          {/* Central schematic container representing annotated subject structure */}
          <rect x={W * 0.28} y={H * 0.18} width={W * 0.44} height={H * 0.64} rx={18} fill="#f4f8f4" stroke="#436b4f" strokeWidth={1.8} />
          <text x={W * 0.5} y={H * 0.52} textAnchor="middle" fontSize={12.5} fontWeight={600} fill="#2d3b31">
            {payload.base_structure_title}
          </text>
          {payload.domain && (
            <text x={W * 0.5} y={H * 0.61} textAnchor="middle" fontSize={9.5} fontFamily="DM Mono, monospace" fill="#5c6155">
              {payload.domain.toUpperCase()}
            </text>
          )}

          {payload.callouts.map((c) => {
            const ax = (c.anchor_x / 100) * W
            const ay = (c.anchor_y / 100) * H
            const lx = (c.label_x / 100) * W
            const ly = (c.label_y / 100) * H
            const isSel = active?.id === c.id
            const stroke = isSel ? '#b85d38' : '#4d5247'
            return (
              <g
                key={c.id}
                data-callout-id={c.id}
                className="cursor-pointer"
                onClick={() => setSelectedCalloutId(c.id)}
              >
                <line x1={ax} y1={ay} x2={lx} y2={ly} stroke={stroke} strokeDasharray="3 2" strokeWidth={1.5} />
                <circle cx={ax} cy={ay} r={4} fill={isSel ? '#b85d38' : '#436b4f'} />
                <rect
                  x={Math.max(8, Math.min(W - 148, lx - 66))}
                  y={Math.max(8, Math.min(H - 28, ly - 13))}
                  width={132}
                  height={26}
                  rx={6}
                  fill={isSel ? '#faf0e8' : '#ffffff'}
                  stroke={stroke}
                  strokeWidth={isSel ? 1.8 : 1.2}
                />
                <text
                  x={Math.max(74, Math.min(W - 82, lx))}
                  y={Math.max(24, Math.min(H - 12, ly + 4))}
                  textAnchor="middle"
                  fontSize={10}
                  fontWeight={600}
                  fill="#1f241d"
                >
                  {c.part_name.slice(0, 20)}
                </text>
              </g>
            )
          })}
        </svg>
      </div>

      {active && (
        <div className="rounded-xl border border-[#e3ddd0] bg-[#f8f6f0] px-3.5 py-2 text-xs text-[#2d3129]">
          <strong className="text-[#1f241d]">{active.part_name}:</strong>{' '}
          <RichMathText text={active.description} />
        </div>
      )}
    </div>
  )
}
