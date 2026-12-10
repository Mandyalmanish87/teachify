import { useId, useMemo, useState } from 'react'
import { BookOpenText, Layers, MessageSquare } from 'lucide-react'
import type { ConceptMapPayload } from '../../types/visuals'
import { MathRenderer } from '../Math/MathRenderer'

interface ConceptMapRendererProps {
  payload: ConceptMapPayload
  selectedTopicId?: string | null
  highlightedIds?: string[]
  onSelectTopic?: (topicId: string) => void
  onInspectPage?: (pageNumber: number) => void
  onAskAboutConcept?: (conceptLabel: string) => void
}

export function ConceptMapRenderer({
  payload,
  selectedTopicId = null,
  highlightedIds = [],
  onSelectTopic,
  onInspectPage,
  onAskAboutConcept,
}: ConceptMapRendererProps) {
  const markerUid = useId().replace(/:/g, '_')
  const [activeNodeId, setActiveNodeId] = useState<string | null>(null)
  const highlightedSet = useMemo(() => new Set(highlightedIds), [highlightedIds])

  const layout = useMemo(() => {
    const levels = new Map<string, number>()
    const adj = new Map<string, string[]>()
    const inDeg = new Map<string, number>()

    for (const n of payload.nodes) {
      adj.set(n.id, [])
      inDeg.set(n.id, 0)
    }
    for (const e of payload.edges) {
      adj.get(e.from_id)?.push(e.to_id)
      inDeg.set(e.to_id, (inDeg.get(e.to_id) ?? 0) + 1)
    }

    const q = payload.nodes.filter((n) => (inDeg.get(n.id) ?? 0) === 0).map((n) => n.id)
    if (q.length === 0 && payload.nodes.length > 0) q.push(payload.nodes[0].id)
    for (const id of q) levels.set(id, 0)

    let idx = 0
    while (idx < q.length) {
      const u = q[idx++]
      const lu = levels.get(u) ?? 0
      for (const v of adj.get(u) ?? []) {
        if ((levels.get(v) ?? -1) < lu + 1) {
          levels.set(v, lu + 1)
        }
        if (!q.includes(v)) q.push(v)
      }
    }
    for (const n of payload.nodes) {
      if (!levels.has(n.id)) levels.set(n.id, 0)
    }

    const byLayer = new Map<number, typeof payload.nodes>()
    for (const n of payload.nodes) {
      const l = levels.get(n.id) ?? 0
      const arr = byLayer.get(l) ?? []
      arr.push(n)
      byLayer.set(l, arr)
    }

    const nodeW = 164
    const nodeH = 44
    const gapX = 28
    const gapY = 58
    const maxCols = Math.max(1, ...Array.from(byLayer.values()).map((a) => a.length))
    const maxLayer = Math.max(0, ...Array.from(byLayer.keys()))
    const W = Math.max(600, maxCols * (nodeW + gapX) + 40)
    const H = Math.max(230, (maxLayer + 1) * (nodeH + gapY) + 32)

    const positions = new Map<string, { x: number; y: number; w: number; h: number }>()
    for (const [l, list] of byLayer.entries()) {
      const rowW = list.length * nodeW + Math.max(0, list.length - 1) * gapX
      const startX = (W - rowW) / 2
      const y = 24 + l * (nodeH + gapY)
      list.forEach((n, i) => {
        positions.set(n.id, { x: startX + i * (nodeW + gapX), y, w: nodeW, h: nodeH })
      })
    }
    return { positions, width: W, height: H }
  }, [payload])

  const activeNode =
    payload.nodes.find((n) => n.id === activeNodeId) ??
    payload.nodes.find((n) => n.topic_id && n.topic_id === selectedTopicId) ??
    null

  return (
    <div className="space-y-3" aria-label="Concept map renderer">
      <div className="overflow-hidden rounded-xl border border-[#ded8ca] bg-[#fcfbf8]">
        <svg
          role="img"
          aria-label="Concept relationship graph"
          viewBox={`0 0 ${layout.width} ${layout.height}`}
          className="block h-auto w-full"
        >
          <defs>
            <marker
              id={`cm-arrow-${markerUid}`}
              markerWidth="7"
              markerHeight="7"
              refX="6"
              refY="3.5"
              orient="auto"
            >
              <polygon points="0 0, 7 3.5, 0 7" fill="#436b4f" />
            </marker>
          </defs>

          {payload.edges.map((e) => {
            const p1 = layout.positions.get(e.from_id)
            const p2 = layout.positions.get(e.to_id)
            if (!p1 || !p2) return null
            const x1 = p1.x + p1.w / 2
            const y1 = p1.y + p1.h
            const x2 = p2.x + p2.w / 2
            const y2 = p2.y
            const mx = (x1 + x2) / 2
            const my = (y1 + y2) / 2
            return (
              <g key={e.id} data-concept-edge={e.id}>
                <line
                  x1={x1}
                  y1={y1}
                  x2={x2}
                  y2={y2}
                  stroke="#436b4f"
                  strokeWidth={1.6}
                  markerEnd={e.directed !== false ? `url(#cm-arrow-${markerUid})` : undefined}
                />
                {e.label && (
                  <g>
                    <rect
                      x={mx - 58}
                      y={my - 9}
                      width={116}
                      height={15}
                      rx={4}
                      fill="#fcfbf8"
                      stroke="#e3ddd0"
                    />
                    <text x={mx} y={my + 1.5} textAnchor="middle" fontSize={8} fontWeight={600} fill="#5c6155">
                      {e.label.length > 18 ? `${e.label.slice(0, 16)}…` : e.label}
                    </text>
                  </g>
                )}
              </g>
            )
          })}

          {payload.nodes.map((node) => {
            const pos = layout.positions.get(node.id)
            if (!pos) return null
            const isSelected =
              activeNode?.id === node.id ||
              highlightedSet.has(node.id) ||
              (Boolean(node.topic_id) && node.topic_id === selectedTopicId)
            return (
              <g
                key={node.id}
                data-concept-node={node.id}
                className="cursor-pointer"
                onClick={() => {
                  setActiveNodeId(node.id)
                  if (node.topic_id && onSelectTopic) onSelectTopic(node.topic_id)
                }}
              >
                <rect
                  x={pos.x}
                  y={pos.y}
                  width={pos.w}
                  height={pos.h}
                  rx={10}
                  fill={isSelected ? '#f9ece3' : node.highlighted ? '#eef5ed' : '#ffffff'}
                  stroke={isSelected || node.highlighted ? '#b85d38' : '#3c5e41'}
                  strokeWidth={isSelected ? 2.2 : 1.5}
                />
                <text
                  x={pos.x + pos.w / 2}
                  y={pos.y + (node.group ? 18 : 25)}
                  textAnchor="middle"
                  fontSize={10.5}
                  fontWeight={600}
                  fill="#1f241d"
                >
                  {node.label.length > 23 ? `${node.label.slice(0, 20)}…` : node.label}
                </text>
                {node.group && (
                  <text
                    x={pos.x + pos.w / 2}
                    y={pos.y + 33}
                    textAnchor="middle"
                    fontSize={8.5}
                    fontFamily="DM Mono, monospace"
                    fill="#696d61"
                  >
                    {node.group.slice(0, 24)}
                  </text>
                )}
              </g>
            )
          })}
        </svg>
      </div>

      {/* Interactive Node Detail & Cross-Navigation Bar */}
      {activeNode && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e3ddd0] bg-[#f8f6f0] px-3.5 py-2.5 text-xs">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <strong className="text-[#1f241d]">{activeNode.label}</strong>
              {activeNode.group && (
                <span className="rounded bg-[#e6efe5] px-1.5 py-0.5 font-mono text-[10px] text-[#355c37]">
                  {activeNode.group}
                </span>
              )}
            </div>
            {activeNode.equation_latex && (
              <div>
                <MathRenderer latex={activeNode.equation_latex} displayMode={false} />
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {activeNode.topic_id && onSelectTopic && (
              <button
                type="button"
                onClick={() => onSelectTopic(activeNode.topic_id!)}
                className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#cedcc9] bg-[#eef5ed] px-2.5 py-1 text-[11px] font-medium text-[#2e5231] hover:bg-[#e1ede0]"
              >
                <Layers className="h-3 w-3" />
                <span>Inspect Topic</span>
              </button>
            )}
            {(activeNode.source_pages ?? []).slice(0, 2).map((pg) =>
              onInspectPage ? (
                <button
                  key={pg}
                  type="button"
                  onClick={() => onInspectPage(pg)}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#dfd8c8] bg-white px-2.5 py-1 font-mono text-[10px] text-[#6e3f23] hover:border-[#b85d38]"
                >
                  <BookOpenText className="h-3 w-3" />
                  <span>p. {pg}</span>
                </button>
              ) : null,
            )}
            {onAskAboutConcept && (
              <button
                type="button"
                onClick={() => onAskAboutConcept(`Explain ${activeNode.label} and how it connects to prerequisite topics.`)}
                className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-[#2d3b31] px-2.5 py-1 text-[11px] font-medium text-[#fcfbf7] hover:bg-[#212b24]"
              >
                <MessageSquare className="h-3 w-3" />
                <span>Ask Tutor</span>
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
