import { useId, useMemo, useState } from 'react'
import { AlertCircle, Zap } from 'lucide-react'
import type { CircuitComponent, CircuitDiagramPayload, CircuitNode } from '../../types/visuals'

interface CircuitDiagramRendererProps {
  payload: CircuitDiagramPayload
  compact?: boolean
  highlightedIds?: string[]
}

function renderComponentSymbol(
  comp: CircuitComponent,
  fromNode: CircuitNode,
  toNode: CircuitNode,
  controlNode: CircuitNode | undefined,
  isSelected: boolean,
) {
  const stroke = isSelected || comp.highlighted ? '#b85d38' : '#1f241d'
  const sw = isSelected || comp.highlighted ? 2.4 : 1.9
  const mx = (fromNode.x + toNode.x) / 2
  const my = (fromNode.y + toNode.y) / 2
  const isVert = Math.abs(toNode.y - fromNode.y) >= Math.abs(toNode.x - fromNode.x)

  switch (comp.component_type) {
    case 'resistor': {
      if (isVert) {
        const top = Math.min(fromNode.y, toNode.y)
        const bot = Math.max(fromNode.y, toNode.y)
        const y1 = my - 22
        const y2 = my + 22
        const zig = `M ${mx} ${top} L ${mx} ${y1} L ${mx - 9} ${y1 + 6} L ${mx + 9} ${y1 + 14} L ${mx - 9} ${y1 + 22} L ${mx + 9} ${y1 + 30} L ${mx - 9} ${y1 + 38} L ${mx} ${y2} L ${mx} ${bot}`
        return (
          <g>
            <path d={zig} fill="none" stroke={stroke} strokeWidth={sw} strokeLinejoin="round" />
            <rect x={mx + 14} y={my - 14} width={66} height={24} rx={5} fill="#fcfbf8" stroke="#dcd6c7" />
            <text x={mx + 20} y={my - 1} fontSize={10.5} fontWeight={600} fill={stroke}>
              {comp.label}
            </text>
            {comp.value && (
              <text x={mx + 20} y={my + 8} fontSize={8.5} fontFamily="DM Mono, monospace" fill="#5c6155">
                {comp.value}
              </text>
            )}
          </g>
        )
      }
      const left = Math.min(fromNode.x, toNode.x)
      const right = Math.max(fromNode.x, toNode.x)
      const x1 = mx - 22
      const x2 = mx + 22
      const zigH = `M ${left} ${my} L ${x1} ${my} L ${x1 + 6} ${my - 8} L ${x1 + 14} ${my + 8} L ${x1 + 22} ${my - 8} L ${x1 + 30} ${my + 8} L ${x1 + 38} ${my - 8} L ${x2} ${my} L ${right} ${my}`
      return (
        <g>
          <path d={zigH} fill="none" stroke={stroke} strokeWidth={sw} strokeLinejoin="round" />
          <text x={mx} y={my - 14} textAnchor="middle" fontSize={10.5} fontWeight={600} fill={stroke}>
            {comp.label}{comp.value ? ` (${comp.value})` : ''}
          </text>
        </g>
      )
    }

    case 'capacitor': {
      if (isVert) {
        return (
          <g>
            <line x1={fromNode.x} y1={fromNode.y} x2={mx} y2={my - 5} stroke={stroke} strokeWidth={sw} />
            <line x1={mx - 14} y1={my - 5} x2={mx + 14} y2={my - 5} stroke={stroke} strokeWidth={sw + 0.4} />
            <line x1={mx - 14} y1={my + 5} x2={mx + 14} y2={my + 5} stroke={stroke} strokeWidth={sw + 0.4} />
            <line x1={mx} y1={my + 5} x2={toNode.x} y2={toNode.y} stroke={stroke} strokeWidth={sw} />
            <text x={mx + 18} y={my + 3} fontSize={10} fontWeight={600} fill={stroke}>
              {comp.label}{comp.value ? ` (${comp.value})` : ''}
            </text>
          </g>
        )
      }
      return (
        <g>
          <line x1={fromNode.x} y1={fromNode.y} x2={mx - 5} y2={my} stroke={stroke} strokeWidth={sw} />
          <line x1={mx - 5} y1={my - 14} x2={mx - 5} y2={my + 14} stroke={stroke} strokeWidth={sw + 0.4} />
          <line x1={mx + 5} y1={my - 14} x2={mx + 5} y2={my + 14} stroke={stroke} strokeWidth={sw + 0.4} />
          <line x1={mx + 5} y1={my} x2={toNode.x} y2={toNode.y} stroke={stroke} strokeWidth={sw} />
          <text x={mx} y={my - 18} textAnchor="middle" fontSize={10} fontWeight={600} fill={stroke}>
            {comp.label}{comp.value ? ` (${comp.value})` : ''}
          </text>
        </g>
      )
    }

    case 'inductor': {
      return (
        <g>
          <line x1={fromNode.x} y1={fromNode.y} x2={mx - 20} y2={my} stroke={stroke} strokeWidth={sw} />
          <path
            d={`M ${mx - 20} ${my} Q ${mx - 15} ${my - 12} ${mx - 10} ${my} Q ${mx - 5} ${my - 12} ${mx} ${my} Q ${mx + 5} ${my - 12} ${mx + 10} ${my} Q ${mx + 15} ${my - 12} ${mx + 20} ${my}`}
            fill="none"
            stroke={stroke}
            strokeWidth={sw}
          />
          <line x1={mx + 20} y1={my} x2={toNode.x} y2={toNode.y} stroke={stroke} strokeWidth={sw} />
          <text x={mx} y={my - 15} textAnchor="middle" fontSize={10} fontWeight={600} fill={stroke}>
            {comp.label}{comp.value ? ` (${comp.value})` : ''}
          </text>
        </g>
      )
    }

    case 'dc_source':
    case 'ac_source': {
      return (
        <g>
          <line x1={fromNode.x} y1={fromNode.y} x2={mx} y2={my - 16} stroke={stroke} strokeWidth={sw} />
          <circle cx={mx} cy={my} r={16} fill="#fcfbf8" stroke={stroke} strokeWidth={sw} />
          {comp.component_type === 'dc_source' ? (
            <>
              <text x={mx} y={my - 3} textAnchor="middle" fontSize={11} fontWeight={700} fill="#b85d38">+</text>
              <text x={mx} y={my + 10} textAnchor="middle" fontSize={11} fontWeight={700} fill="#2d3b31">-</text>
            </>
          ) : (
            <path
              d={`M ${mx - 8} ${my} Q ${mx - 4} ${my - 8} ${mx} ${my} T ${mx + 8} ${my}`}
              fill="none"
              stroke={stroke}
              strokeWidth={1.6}
            />
          )}
          <line x1={mx} y1={my + 16} x2={toNode.x} y2={toNode.y} stroke={stroke} strokeWidth={sw} />
          <text x={mx + 22} y={my + 3} fontSize={10} fontWeight={600} fill={stroke}>
            {comp.label}{comp.value ? ` (${comp.value})` : ''}
          </text>
        </g>
      )
    }

    case 'ground': {
      const gx = toNode.x
      const gy = toNode.y
      return (
        <g>
          <line x1={fromNode.x} y1={fromNode.y} x2={gx} y2={gy} stroke={stroke} strokeWidth={sw} />
          <line x1={gx - 16} y1={gy} x2={gx + 16} y2={gy} stroke={stroke} strokeWidth={2.2} />
          <line x1={gx - 10} y1={gy + 6} x2={gx + 10} y2={gy + 6} stroke={stroke} strokeWidth={1.9} />
          <line x1={gx - 4} y1={gy + 12} x2={gx + 4} y2={gy + 12} stroke={stroke} strokeWidth={1.6} />
          <text x={gx + 22} y={gy + 4} fontSize={9.5} fontFamily="DM Mono, monospace" fill="#5c6155">
            {comp.label}
          </text>
        </g>
      )
    }

    case 'diode':
    case 'led': {
      return (
        <g>
          <line x1={fromNode.x} y1={fromNode.y} x2={mx - 8} y2={my} stroke={stroke} strokeWidth={sw} />
          <polygon
            points={`${mx - 8},${my - 9} ${mx - 8},${my + 9} ${mx + 8},${my}`}
            fill="#f8f6f0"
            stroke={stroke}
            strokeWidth={sw}
          />
          <line x1={mx + 8} y1={my - 9} x2={mx + 8} y2={my + 9} stroke={stroke} strokeWidth={sw + 0.4} />
          <line x1={mx + 8} y1={my} x2={toNode.x} y2={toNode.y} stroke={stroke} strokeWidth={sw} />
          {comp.component_type === 'led' && (
            <path d={`M ${mx} ${my - 13} l 6 -6 m -1 11 l 6 -6`} stroke="#c2842c" strokeWidth={1.5} />
          )}
          <text x={mx} y={my + 22} textAnchor="middle" fontSize={10} fontWeight={600} fill={stroke}>
            {comp.label}
          </text>
        </g>
      )
    }

    case 'npn_bjt':
    case 'pnp_bjt': {
      const cx = controlNode ? controlNode.x + 36 : mx
      const cy = controlNode ? controlNode.y : my
      const isPnp = comp.component_type === 'pnp_bjt'
      return (
        <g>
          <circle cx={cx} cy={cy} r={24} fill="#fcfbf8" stroke={stroke} strokeWidth={2} />
          {/* Base bar */}
          <line x1={cx - 8} y1={cy - 12} x2={cx - 8} y2={cy + 12} stroke={stroke} strokeWidth={3} />
          {/* Base lead from controlNode */}
          {controlNode && (
            <line x1={controlNode.x} y1={controlNode.y} x2={cx - 8} y2={cy} stroke={stroke} strokeWidth={sw} />
          )}
          {/* Collector leg to fromNode */}
          <line x1={cx - 8} y1={cy - 6} x2={cx + 8} y2={cy - 18} stroke={stroke} strokeWidth={sw} />
          <line x1={cx + 8} y1={cy - 18} x2={fromNode.x} y2={fromNode.y} stroke={stroke} strokeWidth={sw} />
          {/* Emitter leg to toNode */}
          <line x1={cx - 8} y1={cy + 6} x2={cx + 8} y2={cy + 18} stroke={stroke} strokeWidth={sw} />
          <line x1={cx + 8} y1={cy + 18} x2={toNode.x} y2={toNode.y} stroke={stroke} strokeWidth={sw} />
          {/* Emitter arrow indicating npn (outward) or pnp (inward) */}
          <polygon
            points={
              isPnp
                ? `${cx - 5},${cy + 8} ${cx + 2},${cy + 10} ${cx - 1},${cy + 15}`
                : `${cx + 8},${cy + 18} ${cx + 1},${cy + 15} ${cx + 5},${cy + 10}`
            }
            fill={stroke}
          />
          <text x={cx + 30} y={cy + 3} fontSize={10.5} fontWeight={600} fill={stroke}>
            {comp.label}{comp.value ? ` (${comp.value})` : ''}
          </text>
        </g>
      )
    }

    case 'op_amp': {
      const cx = (fromNode.x + toNode.x) / 2
      const cy = (fromNode.y + toNode.y) / 2
      return (
        <g>
          <polygon
            points={`${cx - 26},${cy - 24} ${cx - 26},${cy + 24} ${cx + 28},${cy}`}
            fill="#fcfbf8"
            stroke={stroke}
            strokeWidth={2}
          />
          <text x={cx - 20} y={cy - 6} fontSize={11} fontWeight={700} fill={stroke}>+</text>
          <text x={cx - 20} y={cy + 13} fontSize={11} fontWeight={700} fill={stroke}>-</text>
          <line x1={fromNode.x} y1={fromNode.y} x2={cx - 26} y2={cy - 10} stroke={stroke} strokeWidth={sw} />
          {controlNode && (
            <line x1={controlNode.x} y1={controlNode.y} x2={cx - 26} y2={cy + 10} stroke={stroke} strokeWidth={sw} />
          )}
          <line x1={cx + 28} y1={cy} x2={toNode.x} y2={toNode.y} stroke={stroke} strokeWidth={sw} />
          <text x={cx} y={cy - 30} textAnchor="middle" fontSize={10} fontWeight={600} fill={stroke}>
            {comp.label}
          </text>
        </g>
      )
    }
  }
}

export function CircuitDiagramRenderer({
  payload,
  compact = false,
  highlightedIds = [],
}: CircuitDiagramRendererProps) {
  const markerUid = useId().replace(/:/g, '_')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const highlightedSet = useMemo(() => new Set(highlightedIds), [highlightedIds])

  const nodeMap = useMemo(() => new Map(payload.nodes.map((n) => [n.id, n])), [payload.nodes])

  const danglingErrors = useMemo(() => {
    const errs: string[] = []
    for (const c of payload.components) {
      if (!nodeMap.has(c.from_node_id) || !nodeMap.has(c.to_node_id)) {
        errs.push(`Component ${c.id} has missing terminal node reference.`)
      }
      if (c.control_node_id && !nodeMap.has(c.control_node_id)) {
        errs.push(`Component ${c.id} has missing control node ${c.control_node_id}.`)
      }
    }
    for (const w of payload.wires) {
      if (!nodeMap.has(w.from_node_id) || !nodeMap.has(w.to_node_id)) {
        errs.push(`Wire ${w.id} connects invalid node reference.`)
      }
    }
    return errs
  }, [payload, nodeMap])

  const selectedComp = payload.components.find((c) => c.id === selectedId) ?? null
  const selectedNode = payload.nodes.find((n) => n.id === selectedId) ?? null

  if (danglingErrors.length > 0) {
    return (
      <div role="alert" className="rounded-xl border border-[#e3c3be] bg-[#fbefed] p-3 text-xs text-[#8f2e24]">
        <AlertCircle className="mr-1.5 inline h-4 w-4" />
        Invalid circuit topology: {danglingErrors[0]}
      </div>
    )
  }

  return (
    <div className="space-y-2.5" aria-label="Electrical circuit schematic">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1 rounded-full border border-[#d6dfd2] bg-[#eef5ed] px-2.5 py-0.5 font-mono text-[10px] text-[#2d4a31]">
          <Zap className="h-3 w-3" />
          {payload.is_conceptual_schematic !== false
            ? 'Conceptual Node-Wire Schematic'
            : 'Source-Specified Component Values'}
        </span>

        <span className="font-mono text-[10px] text-[#5c6155]">
          {selectedComp
            ? `${selectedComp.label} (${selectedComp.component_type}) · Nodes ${selectedComp.from_node_id} → ${selectedComp.to_node_id}`
            : selectedNode
              ? `Node ${selectedNode.id}${selectedNode.label ? ` (${selectedNode.label})` : ''}`
              : 'Click any component or node to inspect connections'}
        </span>
      </div>

      <div className="overflow-hidden rounded-xl border border-[#ded8ca] bg-[#fcfbf8]">
        <svg
          role="img"
          aria-label="Structured node-and-wire circuit schematic"
          viewBox="0 0 800 440"
          className={`block h-auto w-full ${compact ? 'max-h-[300px]' : ''}`}
        >
          <defs>
            <marker
              id={`cur-arrow-${markerUid}`}
              markerWidth="7"
              markerHeight="7"
              refX="6"
              refY="3.5"
              orient="auto"
            >
              <polygon points="0 0, 7 3.5, 0 7" fill="#b85d38" />
            </marker>
          </defs>

          {/* Explicit wires between validated nodes */}
          {payload.wires.map((wire) => {
            const a = nodeMap.get(wire.from_node_id)!
            const b = nodeMap.get(wire.to_node_id)!
            const stroke = wire.highlighted ? '#b85d38' : '#2d3129'
            const mx = (a.x + b.x) / 2
            const my = (a.y + b.y) / 2
            return (
              <g key={wire.id} data-circuit-wire={wire.id}>
                <line
                  x1={a.x}
                  y1={a.y}
                  x2={b.x}
                  y2={b.y}
                  stroke={stroke}
                  strokeWidth={wire.highlighted ? 2.4 : 1.7}
                  markerEnd={wire.current_arrow ? `url(#cur-arrow-${markerUid})` : undefined}
                />
                {wire.current_label && (
                  <g>
                    <rect x={mx - 14} y={my - 10} width={28} height={18} rx={4} fill="#faf0e8" stroke="#b85d38" />
                    <text x={mx} y={my + 3} textAnchor="middle" fontSize={9.5} fontWeight={700} fill="#9c4221">
                      {wire.current_label}
                    </text>
                  </g>
                )}
              </g>
            )
          })}

          {/* Circuit Components anchored to explicit nodes */}
          {payload.components.map((comp) => {
            const fromN = nodeMap.get(comp.from_node_id)!
            const toN = nodeMap.get(comp.to_node_id)!
            const ctrlN = comp.control_node_id ? nodeMap.get(comp.control_node_id) : undefined
            return (
              <g
                key={comp.id}
                data-circuit-component={comp.id}
                className="cursor-pointer"
                onClick={() => setSelectedId(comp.id)}
              >
                {renderComponentSymbol(
                  comp,
                  fromN,
                  toN,
                  ctrlN,
                  selectedId === comp.id || highlightedSet.has(comp.id),
                )}
              </g>
            )
          })}

          {/* Voltage Polarity Markers */}
          {(payload.voltage_markers ?? []).map((vm) => {
            const pN = nodeMap.get(vm.pos_node_id)
            const nN = nodeMap.get(vm.neg_node_id)
            if (!pN || !nN) return null
            const badgeW = Math.max(84, vm.label.length * 6.8 + 16)
            const leftSide = pN.x < nN.x
            const mx = leftSide ? Math.max(12, pN.x - badgeW - 12) : (pN.x + nN.x) / 2 + 28
            const my = leftSide ? (pN.y + nN.y) / 2 + 12 : (pN.y + nN.y) / 2
            return (
              <g key={vm.id} data-circuit-voltage={vm.id}>
                <text x={pN.x - (leftSide ? 12 : -12)} y={pN.y + 12} fontSize={10.5} fontWeight={700} fill="#2d6040">+</text>
                <text x={nN.x - 16} y={nN.y + 4} fontSize={11} fontWeight={700} fill="#2d6040">-</text>
                <rect x={mx} y={my - 11} width={badgeW} height={22} rx={6} fill="#edf5ed" stroke="#436b4f" />
                <text x={mx + badgeW / 2} y={my + 4} textAnchor="middle" fontSize={10} fontWeight={600} fill="#264228">
                  {vm.label}
                </text>
              </g>
            )
          })}

          {/* Validated Circuit Nodes */}
          {payload.nodes.map((node) => (
            <g
              key={node.id}
              data-circuit-node={node.id}
              className="cursor-pointer"
              onClick={() => setSelectedId(node.id)}
            >
              <circle
                cx={node.x}
                cy={node.y}
                r={node.is_junction ? 4.5 : 3.2}
                fill={node.is_reference_ground ? '#1f241d' : node.is_junction ? '#2d3b31' : '#fcfbf8'}
                stroke="#1f241d"
                strokeWidth={1.6}
              />
              {node.label && (
                <rect
                  x={node.x - Math.max(26, node.label.length * 3.6 + 8)}
                  y={node.y - 22}
                  width={Math.max(52, node.label.length * 7.2 + 12)}
                  height={16}
                  rx={4}
                  fill="#f8f6f0"
                  stroke="#dcd6c7"
                />
              )}
              {node.label && (
                <text
                  x={node.x}
                  y={node.y - 10}
                  textAnchor="middle"
                  fontSize={9.5}
                  fontWeight={600}
                  fill="#2d3b31"
                >
                  {node.label}
                </text>
              )}
            </g>
          ))}
        </svg>
      </div>

      {payload.schematic_note && (
        <p className="m-0 font-mono text-[10px] text-[#6d7064]">{payload.schematic_note}</p>
      )}
    </div>
  )
}
