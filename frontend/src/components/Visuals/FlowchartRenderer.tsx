import { useId, useMemo, useState } from 'react'
import { AlertCircle } from 'lucide-react'
import type { FlowchartEdge, FlowchartNode, FlowchartPayload } from '../../types/visuals'

interface FlowchartRendererProps {
  payload: FlowchartPayload
  highlightedIds?: string[]
}

interface PositionedNode {
  node: FlowchartNode
  layer: number
  x: number
  y: number
  w: number
  h: number
}

/**
 * Deterministic layered graph layout ensuring zero overlapping nodes even without AI coordinates.
 */
export function computeFlowchartLayout(
  nodes: FlowchartNode[],
  edges: FlowchartEdge[],
  direction: 'top_to_bottom' | 'left_to_right',
): { positioned: Map<string, PositionedNode>; width: number; height: number } {
  const inDegree = new Map<string, number>()
  const adj = new Map<string, string[]>()
  for (const n of nodes) {
    inDegree.set(n.id, 0)
    adj.set(n.id, [])
  }
  for (const e of edges) {
    if (e.is_feedback || e.from_id === e.to_id) continue
    adj.get(e.from_id)?.push(e.to_id)
    inDegree.set(e.to_id, (inDegree.get(e.to_id) ?? 0) + 1)
  }

  const queue: string[] = nodes.filter((n) => (inDegree.get(n.id) ?? 0) === 0).map((n) => n.id)
  if (queue.length === 0 && nodes.length > 0) queue.push(nodes[0].id)

  const layerOf = new Map<string, number>()
  for (const id of queue) layerOf.set(id, 0)

  const visited = new Set<string>()
  let cursor = 0
  while (cursor < queue.length) {
    const u = queue[cursor]
    cursor += 1
    visited.add(u)
    const lu = layerOf.get(u) ?? 0
    for (const v of adj.get(u) ?? []) {
      const nextLayer = lu + 1
      if ((layerOf.get(v) ?? -1) < nextLayer) {
        layerOf.set(v, nextLayer)
      }
      if (!visited.has(v) && !queue.includes(v)) {
        queue.push(v)
      }
    }
  }
  for (const n of nodes) {
    if (!layerOf.has(n.id)) layerOf.set(n.id, 0)
  }

  const layers = new Map<number, FlowchartNode[]>()
  for (const n of nodes) {
    const l = layerOf.get(n.id) ?? 0
    const arr = layers.get(l) ?? []
    arr.push(n)
    layers.set(l, arr)
  }

  const positioned = new Map<string, PositionedNode>()
  const nodeW = 166
  const nodeH = 54
  const gapX = 36
  const gapY = 38
  const maxLayer = Math.max(0, ...Array.from(layers.keys()))
  const maxPerLayer = Math.max(1, ...Array.from(layers.values()).map((a) => a.length))

  if (direction === 'left_to_right') {
    const totalW = Math.max(540, (maxLayer + 1) * (nodeW + gapX) + 40)
    const totalH = Math.max(240, maxPerLayer * (nodeH + gapY) + 40)
    for (const [l, list] of layers.entries()) {
      const x = 36 + l * (nodeW + gapX)
      const colH = list.length * nodeH + Math.max(0, list.length - 1) * gapY
      const startY = (totalH - colH) / 2
      list.forEach((node, idx) => {
        positioned.set(node.id, { node, layer: l, x, y: startY + idx * (nodeH + gapY), w: nodeW, h: nodeH })
      })
    }
    return { positioned, width: totalW, height: totalH }
  }

  const totalW = Math.max(580, maxPerLayer * (nodeW + gapX) + 60)
  const totalH = Math.max(260, (maxLayer + 1) * (nodeH + gapY) + 32)
  for (const [l, list] of layers.entries()) {
    const y = 26 + l * (nodeH + gapY)
    const rowW = list.length * nodeW + Math.max(0, list.length - 1) * gapX
    const startX = (totalW - rowW) / 2
    list.forEach((node, idx) => {
      positioned.set(node.id, { node, layer: l, x: startX + idx * (nodeW + gapX), y, w: nodeW, h: nodeH })
    })
  }
  return { positioned, width: totalW, height: totalH }
}

export function FlowchartRenderer({ payload, highlightedIds = [] }: FlowchartRendererProps) {
  const markerUid = useId().replace(/:/g, '_')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const highlightedSet = useMemo(() => new Set(highlightedIds), [highlightedIds])

  const nodeIds = useMemo(() => new Set(payload.nodes.map((n) => n.id)), [payload.nodes])
  const danglingEdge = payload.edges.find((e) => !nodeIds.has(e.from_id) || !nodeIds.has(e.to_id))

  const direction = payload.direction ?? 'top_to_bottom'
  const layout = useMemo(
    () => computeFlowchartLayout(payload.nodes, payload.edges, direction),
    [payload.nodes, payload.edges, direction],
  )

  if (danglingEdge) {
    return (
      <div role="alert" className="rounded-xl border border-[#e3c3be] bg-[#fbefed] p-3 text-xs text-[#8f2e24]">
        <AlertCircle className="mr-1.5 inline h-4 w-4" />
        Invalid flowchart edge '{danglingEdge.id}' references missing node.
      </div>
    )
  }

  const selectedNode = payload.nodes.find((n) => n.id === selectedId) ?? null

  return (
    <div className="space-y-2.5" aria-label="Flowchart renderer">
      {selectedNode && selectedNode.detail && (
        <div className="rounded-lg border border-[#ded8ca] bg-[#f8f6f0] px-3 py-1.5 text-xs text-[#2d3129]">
          <strong>{selectedNode.label}:</strong> {selectedNode.detail}
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-[#ded8ca] bg-[#fcfbf8]">
        <svg
          role="img"
          aria-label="Structured process flowchart"
          viewBox={`0 0 ${layout.width} ${layout.height}`}
          className="block h-auto w-full"
        >
          <defs>
            <marker
              id={`flow-arrow-${markerUid}`}
              markerWidth="7"
              markerHeight="7"
              refX="6"
              refY="3.5"
              orient="auto"
            >
              <polygon points="0 0, 7 3.5, 0 7" fill="#3b4d3e" />
            </marker>
          </defs>

          {/* Edges */}
          {payload.edges.map((edge) => {
            const fromPos = layout.positioned.get(edge.from_id)
            const toPos = layout.positioned.get(edge.to_id)
            if (!fromPos || !toPos) return null
            const sx = fromPos.x + fromPos.w / 2
            const sy = direction === 'top_to_bottom' ? fromPos.y + fromPos.h : fromPos.y + fromPos.h / 2
            const ex = direction === 'top_to_bottom' ? toPos.x + toPos.w / 2 : toPos.x
            const ey = direction === 'top_to_bottom' ? toPos.y : toPos.y + toPos.h / 2
            const startX = direction === 'left_to_right' ? fromPos.x + fromPos.w : sx

            const isLoop = edge.is_feedback || toPos.layer <= fromPos.layer
            const d = isLoop
              ? `M ${fromPos.x + fromPos.w} ${fromPos.y + fromPos.h / 2} C ${fromPos.x + fromPos.w + 46} ${fromPos.y}, ${toPos.x + toPos.w + 46} ${toPos.y + toPos.h}, ${toPos.x + toPos.w} ${toPos.y + toPos.h / 2}`
              : `M ${startX} ${sy} L ${ex} ${ey}`
            const midX = isLoop ? Math.max(fromPos.x, toPos.x) + fromPos.w + 26 : (startX + ex) / 2
            const midY = (sy + ey) / 2

            return (
              <g key={edge.id} data-flowchart-edge={edge.id}>
                <path
                  d={d}
                  fill="none"
                  stroke={isLoop ? '#b85d38' : '#3b4d3e'}
                  strokeWidth={1.7}
                  strokeDasharray={isLoop ? '4 3' : undefined}
                  markerEnd={`url(#flow-arrow-${markerUid})`}
                />
                {edge.label && (
                  <g>
                    <rect
                      x={midX - Math.max(18, edge.label.length * 3.4 + 6)}
                      y={midY - 9}
                      width={Math.max(36, edge.label.length * 6.8 + 12)}
                      height={16}
                      rx={4}
                      fill="#fcfbf8"
                      stroke="#dcd6c7"
                    />
                    <text x={midX} y={midY + 2.5} textAnchor="middle" fontSize={9} fontWeight={600} fill="#4d5247">
                      {edge.label}
                    </text>
                  </g>
                )}
              </g>
            )
          })}

          {/* Nodes */}
          {Array.from(layout.positioned.values()).map(({ node, x, y, w, h }) => {
            const hl = node.highlighted || selectedId === node.id || highlightedSet.has(node.id)
            const stroke = hl ? '#b85d38' : '#2d3b31'
            const fill =
              node.kind === 'start_end'
                ? '#e8efe6'
                : node.kind === 'decision'
                  ? '#faf3e6'
                  : '#ffffff'
            const cx = x + w / 2
            const cy = y + h / 2

            return (
              <g
                key={node.id}
                data-flowchart-node={node.id}
                data-flowchart-kind={node.kind}
                className="cursor-pointer"
                onClick={() => setSelectedId(node.id)}
              >
                {node.kind === 'decision' ? (
                  <polygon
                    points={`${cx},${y - 4} ${x + w + 4},${cy} ${cx},${y + h + 4} ${x - 4},${cy}`}
                    fill={fill}
                    stroke={stroke}
                    strokeWidth={hl ? 2.2 : 1.6}
                  />
                ) : node.kind === 'input_output' ? (
                  <polygon
                    points={`${x + 12},${y} ${x + w},${y} ${x + w - 12},${y + h} ${x},${y + h}`}
                    fill={fill}
                    stroke={stroke}
                    strokeWidth={hl ? 2.2 : 1.6}
                  />
                ) : (
                  <rect
                    x={x}
                    y={y}
                    width={w}
                    height={h}
                    rx={node.kind === 'start_end' ? h / 2 : 9}
                    fill={fill}
                    stroke={stroke}
                    strokeWidth={hl ? 2.2 : 1.6}
                  />
                )}
                <text
                  x={cx}
                  y={cy + 3}
                  textAnchor="middle"
                  fontSize={10.5}
                  fontWeight={600}
                  fill="#1f241d"
                >
                  {node.label.length > 26 ? `${node.label.slice(0, 23)}…` : node.label}
                </text>
              </g>
            )
          })}
        </svg>
      </div>
    </div>
  )
}
