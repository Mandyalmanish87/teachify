import type { SourceReference } from './lesson'
import type { VisualComponentSpec } from './visuals'

export type WhiteboardObjectType =
  | 'text'
  | 'equation'
  | 'line'
  | 'arrow'
  | 'rect'
  | 'circle'
  | 'ellipse'
  | 'polygon'
  | 'connector'
  | 'label'
  | 'highlight'
  | 'group'
  | 'annotation'
  | 'visual_component'

export type WhiteboardEventType =
  | 'add_object'
  | 'remove_object'
  | 'update_object'
  | 'highlight_object'
  | 'draw_connection'
  | 'reveal_equation'
  | 'show_label'
  | 'show_checkpoint'

export interface Point2D {
  x: number
  y: number
}

export interface BaseWhiteboardObject {
  id: string
  type: WhiteboardObjectType
  z_index?: number
  opacity?: number
  visible?: boolean
  highlighted?: boolean
}

export interface TextObject extends BaseWhiteboardObject {
  type: 'text'
  x: number
  y: number
  width?: number
  text: string
  font_size?: number
  align?: 'start' | 'middle' | 'end'
  color?: string
}

export interface EquationObject extends BaseWhiteboardObject {
  type: 'equation'
  x: number
  y: number
  width?: number
  height?: number
  label?: string
  latex: string
  description?: string
  color?: string
}

export interface LineObject extends BaseWhiteboardObject {
  type: 'line'
  x1: number
  y1: number
  x2: number
  y2: number
  stroke?: string
  stroke_width?: number
  dashed?: boolean
  label?: string
}

export interface ArrowObject extends BaseWhiteboardObject {
  type: 'arrow'
  x1: number
  y1: number
  x2: number
  y2: number
  stroke?: string
  stroke_width?: number
  label?: string
}

export interface RectObject extends BaseWhiteboardObject {
  type: 'rect'
  x: number
  y: number
  width: number
  height: number
  rx?: number
  fill?: string
  stroke?: string
  label?: string
}

export interface CircleObject extends BaseWhiteboardObject {
  type: 'circle'
  cx: number
  cy: number
  r: number
  fill?: string
  stroke?: string
  label?: string
}

export interface EllipseObject extends BaseWhiteboardObject {
  type: 'ellipse'
  cx: number
  cy: number
  rx: number
  ry: number
  fill?: string
  stroke?: string
  label?: string
}

export interface PolygonObject extends BaseWhiteboardObject {
  type: 'polygon'
  points: Point2D[]
  fill?: string
  stroke?: string
  label?: string
}

export interface ConnectorObject extends BaseWhiteboardObject {
  type: 'connector'
  from_x: number
  from_y: number
  to_x: number
  to_y: number
  from_id?: string | null
  to_id?: string | null
  curve?: number
  arrow_end?: boolean
  stroke?: string
  stroke_width?: number
  label?: string
}

export interface LabelObject extends BaseWhiteboardObject {
  type: 'label'
  x: number
  y: number
  text: string
  tone?: 'neutral' | 'pine' | 'terracotta' | 'amber'
  anchor?: 'start' | 'middle' | 'end'
}

export interface HighlightObject extends BaseWhiteboardObject {
  type: 'highlight'
  target_id?: string | null
  x: number
  y: number
  width: number
  height: number
  tone?: 'amber' | 'terracotta' | 'pine'
  pulse?: boolean
}

export interface AnnotationObject extends BaseWhiteboardObject {
  type: 'annotation'
  x: number
  y: number
  text: string
  target_id?: string | null
  callout_dir?: 'left' | 'right' | 'top' | 'bottom'
}

export interface GroupObject extends BaseWhiteboardObject {
  type: 'group'
  x: number
  y: number
  title?: string
  children: WhiteboardObject[]
}

export interface VisualComponentObject extends BaseWhiteboardObject {
  type: 'visual_component'
  visual: VisualComponentSpec
}

export type WhiteboardObject =
  | TextObject
  | EquationObject
  | LineObject
  | ArrowObject
  | RectObject
  | CircleObject
  | EllipseObject
  | PolygonObject
  | ConnectorObject
  | LabelObject
  | HighlightObject
  | AnnotationObject
  | GroupObject
  | VisualComponentObject

export interface WhiteboardObjectPatch {
  x?: number | null
  y?: number | null
  text?: string | null
  latex?: string | null
  label?: string | null
  stroke?: string | null
  fill?: string | null
  color?: string | null
  opacity?: number | null
  highlighted?: boolean | null
  z_index?: number | null
}

export interface WhiteboardCheckpoint {
  id: string
  prompt: string
  expected_answer: string
  hint?: string
}

export interface WhiteboardEvent {
  event_type: WhiteboardEventType
  object?: WhiteboardObject | null
  target_id?: string | null
  patch?: WhiteboardObjectPatch | null
  highlight_tone?: 'amber' | 'terracotta' | 'pine'
  note?: string
  checkpoint?: WhiteboardCheckpoint | null
}

export interface WhiteboardFrameScene {
  id: string
  step_number: number
  title: string
  explanation: string
  events: WhiteboardEvent[]
  equation_refs: string[]
  evidence_refs: SourceReference[]
  duration_ms: number
  checkpoint: WhiteboardCheckpoint | null
}

export interface WhiteboardSceneSequence {
  id: string
  document_id: string
  curriculum_id: string | null
  lesson_id: string | null
  topic_id: string | null
  title: string
  subject: string
  frames: WhiteboardFrameScene[]
  source_pages: number[]
  evidence_ids: string[]
  provider: string
  model: string
  scene_version: string
  reused_cached: boolean
  rich_visuals?: VisualComponentSpec[]
}

export interface WhiteboardVisibleObjectSummary {
  id: string
  type: string
  label: string
  role_hint: string
}

export interface WhiteboardContextSnapshot {
  scene_title: string
  step_number: number
  total_steps: number
  step_title: string
  step_explanation: string
  visible_objects: WhiteboardVisibleObjectSummary[]
  highlighted_ids: string[]
  equations: string[]
  previous_equations: string[]
  visual_type?: string
  active_component_title?: string
  grounding_mode?: string
  visual_details?: string[]
}

export type StudentAnnotationTool = 'none' | 'pen' | 'note' | 'highlight_region'

export type StudentAnnotation =
  | {
      id: string
      kind: 'pen'
      points: Point2D[]
    }
  | {
      id: string
      kind: 'note'
      x: number
      y: number
      text: string
    }
  | {
      id: string
      kind: 'highlight_region'
      x: number
      y: number
      width: number
      height: number
    }
