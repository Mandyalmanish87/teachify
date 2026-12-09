import type { SourceReference } from './lesson'

export type VisualComponentType =
  | 'math_plot'
  | 'circuit_diagram'
  | 'flowchart'
  | 'concept_map'
  | 'process_diagram'
  | 'comparison_diagram'
  | 'labelled_illustration'

export type VisualGroundingMode =
  | 'source_derived'
  | 'mathematical_derivation'
  | 'conceptual_model'

export interface PlotPoint2D {
  x: number
  y: number
  label?: string
}

export interface PiecewiseSegment {
  x_min: number
  x_max: number
  expression: string
}

export interface MathPlotSeries {
  id: string
  label: string
  kind: 'function' | 'line' | 'scatter' | 'bar' | 'piecewise'
  expression?: string
  latex?: string
  segments?: PiecewiseSegment[]
  points?: PlotPoint2D[]
  color?: 'pine' | 'terracotta' | 'amber' | 'slate' | 'ink'
  dashed?: boolean
  is_illustrative?: boolean
}

export interface PlotAnnotation {
  id: string
  kind: 'point' | 'tangent' | 'intersection' | 'region' | 'callout'
  x: number
  y: number
  x2?: number | null
  y2?: number | null
  slope?: number | null
  label: string
  tone?: 'pine' | 'terracotta' | 'amber' | 'ink'
}

export interface MathPlotPayload {
  kind: 'math_plot'
  x_label: string
  y_label: string
  x_unit?: string
  y_unit?: string
  x_range: [number, number]
  y_range: [number, number]
  show_grid?: boolean
  show_legend?: boolean
  series: MathPlotSeries[]
  annotations?: PlotAnnotation[]
  data_provenance_note?: string
}

export type CircuitComponentType =
  | 'resistor'
  | 'capacitor'
  | 'inductor'
  | 'dc_source'
  | 'ac_source'
  | 'ground'
  | 'diode'
  | 'led'
  | 'npn_bjt'
  | 'pnp_bjt'
  | 'op_amp'

export interface CircuitNode {
  id: string
  x: number
  y: number
  label?: string
  is_junction?: boolean
  is_reference_ground?: boolean
}

export interface CircuitComponent {
  id: string
  component_type: CircuitComponentType
  label: string
  value?: string
  from_node_id: string
  to_node_id: string
  control_node_id?: string | null
  orientation?: 'horizontal' | 'vertical'
  highlighted?: boolean
}

export interface CircuitWire {
  id: string
  from_node_id: string
  to_node_id: string
  current_arrow?: boolean
  current_label?: string
  highlighted?: boolean
}

export interface CircuitVoltageMarker {
  id: string
  pos_node_id: string
  neg_node_id: string
  label: string
  polarity_note?: string
}

export interface CircuitDiagramPayload {
  kind: 'circuit_diagram'
  is_conceptual_schematic?: boolean
  schematic_note?: string
  nodes: CircuitNode[]
  components: CircuitComponent[]
  wires: CircuitWire[]
  voltage_markers?: CircuitVoltageMarker[]
}

export interface FlowchartNode {
  id: string
  kind: 'start_end' | 'process' | 'decision' | 'input_output' | 'document' | 'stage'
  label: string
  detail?: string
  stage_group?: string
  highlighted?: boolean
}

export interface FlowchartEdge {
  id: string
  from_id: string
  to_id: string
  label?: string
  is_feedback?: boolean
}

export interface FlowchartPayload {
  kind: 'flowchart' | 'process_diagram'
  direction?: 'top_to_bottom' | 'left_to_right'
  nodes: FlowchartNode[]
  edges: FlowchartEdge[]
}

export interface ConceptMapNode {
  id: string
  label: string
  group?: string
  topic_id?: string | null
  source_pages?: number[]
  equation_latex?: string
  highlighted?: boolean
}

export interface ConceptMapEdge {
  id: string
  from_id: string
  to_id: string
  label?: string
  directed?: boolean
}

export interface ConceptMapPayload {
  kind: 'concept_map'
  layout?: 'hierarchical' | 'radial'
  nodes: ConceptMapNode[]
  edges: ConceptMapEdge[]
}

export interface ComparisonColumn {
  id: string
  title: string
  badge?: string
  items: string[]
  equation_latex?: string
}

export interface ComparisonDiagramPayload {
  kind: 'comparison_diagram'
  columns: ComparisonColumn[]
}

export interface IllustrationCallout {
  id: string
  part_name: string
  description: string
  anchor_x: number
  anchor_y: number
  label_x: number
  label_y: number
  shape?: 'box' | 'circle' | 'capsule' | 'diamond'
}

export interface LabelledIllustrationPayload {
  kind: 'labelled_illustration'
  domain?: string
  base_structure_title: string
  callouts: IllustrationCallout[]
}

export type VisualPayload =
  | MathPlotPayload
  | CircuitDiagramPayload
  | FlowchartPayload
  | ConceptMapPayload
  | ComparisonDiagramPayload
  | LabelledIllustrationPayload

export interface VisualComponentSpec {
  id: string
  visual_type: VisualComponentType
  title: string
  description?: string
  x?: number
  y?: number
  width?: number
  height?: number
  z_index?: number
  grounding_mode?: VisualGroundingMode
  accessible_description: string
  source_refs?: SourceReference[]
  payload: VisualPayload
}
