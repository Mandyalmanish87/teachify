import type { VisualComponentSpec } from '../../types/visuals'
import type {
  EquationObject,
  VisualComponentObject,
  WhiteboardCheckpoint,
  WhiteboardContextSnapshot,
  WhiteboardFrameScene,
  WhiteboardObject,
  WhiteboardSceneSequence,
  WhiteboardVisibleObjectSummary,
} from '../../types/whiteboard'

export const CANVAS_WIDTH = 800
export const CANVAS_HEIGHT = 460
export const MAX_FRAMES = 16
export const MAX_ACTIVE_OBJECTS = 60

const SUPPORTED_OBJECT_TYPES = new Set([
  'text',
  'equation',
  'line',
  'arrow',
  'rect',
  'circle',
  'ellipse',
  'polygon',
  'connector',
  'label',
  'highlight',
  'group',
  'annotation',
  'visual_component',
])

const SUPPORTED_EVENT_TYPES = new Set([
  'add_object',
  'remove_object',
  'update_object',
  'highlight_object',
  'draw_connection',
  'reveal_equation',
  'show_label',
  'show_checkpoint',
])

const SAFE_ID_RE = /^[A-Za-z][A-Za-z0-9_:-]{1,63}$/
const UNSAFE_MARKUP_RE =
  /<\s*\/?\s*(?:svg|path|foreignObject|script|iframe|object|embed|style|img|html|body|div)\b|javascript\s*:|on[a-z]+\s*=/i

function assertSafeText(val: string | undefined | null, label: string): void {
  if (!val) return
  if (UNSAFE_MARKUP_RE.test(val)) {
    throw new Error(`Unsafe HTML or SVG markup detected in ${label}.`)
  }
  if (val.length > 400) {
    throw new Error(`Field ${label} exceeds maximum whiteboard text limit.`)
  }
}

function checkCoordX(val: number, label: string): void {
  if (!Number.isFinite(val) || val < 0 || val > CANVAS_WIDTH) {
    throw new Error(`Invalid X coordinate '${val}' in ${label}.`)
  }
}

function checkCoordY(val: number, label: string): void {
  if (!Number.isFinite(val) || val < 0 || val > CANVAS_HEIGHT) {
    throw new Error(`Invalid Y coordinate '${val}' in ${label}.`)
  }
}

export function validateWhiteboardObject(obj: WhiteboardObject, skipGroupChildren = false): void {
  if (!obj || typeof obj !== 'object') {
    throw new Error('Malformed whiteboard object.')
  }
  if (!SAFE_ID_RE.test(obj.id)) {
    throw new Error(`Invalid whiteboard object ID '${obj.id}'.`)
  }
  if (!SUPPORTED_OBJECT_TYPES.has(obj.type)) {
    throw new Error(`Unsupported whiteboard primitive '${String((obj as { type: unknown }).type)}'.`)
  }

  switch (obj.type) {
    case 'text':
      checkCoordX(obj.x, `${obj.id}.x`)
      checkCoordY(obj.y, `${obj.id}.y`)
      assertSafeText(obj.text, `${obj.id}.text`)
      break
    case 'equation':
      checkCoordX(obj.x, `${obj.id}.x`)
      checkCoordY(obj.y, `${obj.id}.y`)
      assertSafeText(obj.latex, `${obj.id}.latex`)
      assertSafeText(obj.label, `${obj.id}.label`)
      assertSafeText(obj.description, `${obj.id}.description`)
      break
    case 'line':
    case 'arrow':
      checkCoordX(obj.x1, `${obj.id}.x1`)
      checkCoordY(obj.y1, `${obj.id}.y1`)
      checkCoordX(obj.x2, `${obj.id}.x2`)
      checkCoordY(obj.y2, `${obj.id}.y2`)
      assertSafeText(obj.label, `${obj.id}.label`)
      break
    case 'connector':
      checkCoordX(obj.from_x, `${obj.id}.from_x`)
      checkCoordY(obj.from_y, `${obj.id}.from_y`)
      checkCoordX(obj.to_x, `${obj.id}.to_x`)
      checkCoordY(obj.to_y, `${obj.id}.to_y`)
      assertSafeText(obj.label, `${obj.id}.label`)
      break
    case 'rect':
    case 'highlight':
      checkCoordX(obj.x, `${obj.id}.x`)
      checkCoordY(obj.y, `${obj.id}.y`)
      checkCoordX(obj.x + obj.width, `${obj.id}.x+width`)
      checkCoordY(obj.y + obj.height, `${obj.id}.y+height`)
      if (obj.type === 'rect') assertSafeText(obj.label, `${obj.id}.label`)
      break
    case 'circle':
    case 'ellipse':
      checkCoordX(obj.cx, `${obj.id}.cx`)
      checkCoordY(obj.cy, `${obj.id}.cy`)
      assertSafeText(obj.label, `${obj.id}.label`)
      break
    case 'polygon':
      if (!Array.isArray(obj.points) || obj.points.length < 3 || obj.points.length > 12) {
        throw new Error(`Polygon '${obj.id}' must contain 3..12 points.`)
      }
      for (const pt of obj.points) {
        checkCoordX(pt.x, `${obj.id}.pt.x`)
        checkCoordY(pt.y, `${obj.id}.pt.y`)
      }
      assertSafeText(obj.label, `${obj.id}.label`)
      break
    case 'label':
    case 'annotation':
      checkCoordX(obj.x, `${obj.id}.x`)
      checkCoordY(obj.y, `${obj.id}.y`)
      assertSafeText(obj.text, `${obj.id}.text`)
      break
    case 'group':
      checkCoordX(obj.x, `${obj.id}.x`)
      checkCoordY(obj.y, `${obj.id}.y`)
      assertSafeText(obj.title, `${obj.id}.title`)
      if (!skipGroupChildren && (!Array.isArray(obj.children) || obj.children.length === 0)) {
        throw new Error(`Group '${obj.id}' must have at least one child primitive.`)
      }
      // Group children use coordinates local to group origin; still check safety & IDs
      for (const child of obj.children) {
        if (!SAFE_ID_RE.test(child.id)) {
          throw new Error(`Invalid group child ID '${child.id}'.`)
        }
        if (!SUPPORTED_OBJECT_TYPES.has(child.type)) {
          throw new Error(`Unsupported group child type '${child.type}'.`)
        }
        if ('text' in child) assertSafeText(child.text, child.id)
        if ('label' in child) assertSafeText(child.label, child.id)
      }
      break
    case 'visual_component': {
      const vc = obj as VisualComponentObject
      if (!vc.visual || typeof vc.visual !== 'object') {
        throw new Error(`VisualComponent '${obj.id}' is missing visual specification.`)
      }
      const vx = vc.visual.x ?? 12
      const vy = vc.visual.y ?? 10
      const vw = vc.visual.width ?? 760
      const vh = vc.visual.height ?? 420
      checkCoordX(vx, `${obj.id}.x`)
      checkCoordY(vy, `${obj.id}.y`)
      checkCoordX(vx + vw, `${obj.id}.x+width`)
      checkCoordY(vy + vh, `${obj.id}.y+height`)
      assertSafeText(vc.visual.title, `${obj.id}.title`)
      assertSafeText(vc.visual.description, `${obj.id}.description`)
      break
    }
  }
}

export interface ReconstructedSceneState {
  objects: WhiteboardObject[]
  highlightedIds: Set<string>
  newlyAddedIds: Set<string>
  updatedIds: Set<string>
  equations: EquationObject[]
  previousEquations: EquationObject[]
  activeCheckpoint: WhiteboardCheckpoint | null
  validationError: string | null
}

/**
 * Pure deterministic fold from frame 0 through activeStepIndex.
 * Backward/forward/random-access navigation always reconstructs exact clean state
 * without duplicating objects or accumulating stale transitions.
 */
export function reconstructSceneAtStep(
  frames: WhiteboardFrameScene[],
  stepIndex: number,
): ReconstructedSceneState {
  if (!frames.length) {
    return {
      objects: [],
      highlightedIds: new Set(),
      newlyAddedIds: new Set(),
      updatedIds: new Set(),
      equations: [],
      previousEquations: [],
      activeCheckpoint: null,
      validationError: null,
    }
  }

  if (frames.length > MAX_FRAMES) {
    return {
      objects: [],
      highlightedIds: new Set(),
      newlyAddedIds: new Set(),
      updatedIds: new Set(),
      equations: [],
      previousEquations: [],
      activeCheckpoint: null,
      validationError: `Scene exceeds maximum frame limit (${MAX_FRAMES}).`,
    }
  }

  const targetIdx = Math.max(0, Math.min(stepIndex, frames.length - 1))
  const activeMap = new Map<string, WhiteboardObject>()
  const highlightedIds = new Set<string>()
  let newlyAddedIds = new Set<string>()
  let updatedIds = new Set<string>()
  let previousEquations: EquationObject[] = []
  let activeCheckpoint: WhiteboardCheckpoint | null = null

  try {
    for (let fIdx = 0; fIdx <= targetIdx; fIdx += 1) {
      const frame = frames[fIdx]
      const isCurrentFrame = fIdx === targetIdx
      if (isCurrentFrame) {
        previousEquations = Array.from(activeMap.values()).filter(
          (o): o is EquationObject => o.type === 'equation',
        )
        newlyAddedIds = new Set()
        updatedIds = new Set()
      }

      if (!frame.events || frame.events.length > 30) {
        throw new Error(`Frame ${fIdx + 1} has invalid event count.`)
      }

      for (const ev of frame.events) {
        if (!SUPPORTED_EVENT_TYPES.has(ev.event_type)) {
          throw new Error(`Unsupported whiteboard event '${String(ev.event_type)}'.`)
        }

        if (
          ev.event_type === 'add_object' ||
          ev.event_type === 'draw_connection' ||
          ev.event_type === 'reveal_equation' ||
          ev.event_type === 'show_label'
        ) {
          if (!ev.object) throw new Error(`Event ${ev.event_type} is missing object payload.`)
          validateWhiteboardObject(ev.object)
          if (activeMap.has(ev.object.id)) {
            throw new Error(`Duplicate active whiteboard object ID '${ev.object.id}'.`)
          }
          activeMap.set(ev.object.id, { ...ev.object })
          if (activeMap.size > MAX_ACTIVE_OBJECTS) {
            throw new Error(`Active object count exceeds ${MAX_ACTIVE_OBJECTS}.`)
          }
          if (isCurrentFrame) newlyAddedIds.add(ev.object.id)
        } else if (ev.event_type === 'remove_object') {
          if (!ev.target_id || !activeMap.has(ev.target_id)) {
            throw new Error(`Cannot remove nonexistent object '${ev.target_id ?? ''}'.`)
          }
          activeMap.delete(ev.target_id)
          highlightedIds.delete(ev.target_id)
        } else if (ev.event_type === 'update_object') {
          if (!ev.target_id || !activeMap.has(ev.target_id)) {
            throw new Error(`Cannot update nonexistent object '${ev.target_id ?? ''}'.`)
          }
          const existing = activeMap.get(ev.target_id)!
          const p = ev.patch ?? {}
          if (p.text) assertSafeText(p.text, `${ev.target_id}.text`)
          if (p.latex) assertSafeText(p.latex, `${ev.target_id}.latex`)
          if (p.label) assertSafeText(p.label, `${ev.target_id}.label`)
          const patched: WhiteboardObject = {
            ...existing,
            ...(p.x != null && 'x' in existing ? { x: p.x } : {}),
            ...(p.y != null && 'y' in existing ? { y: p.y } : {}),
            ...(p.text != null && 'text' in existing ? { text: p.text } : {}),
            ...(p.latex != null && 'latex' in existing ? { latex: p.latex } : {}),
            ...(p.label != null && 'label' in existing ? { label: p.label } : {}),
            ...(p.stroke != null && 'stroke' in existing ? { stroke: p.stroke } : {}),
            ...(p.fill != null && 'fill' in existing ? { fill: p.fill } : {}),
            ...(p.color != null && 'color' in existing ? { color: p.color } : {}),
            ...(p.opacity != null ? { opacity: p.opacity } : {}),
            ...(p.highlighted != null ? { highlighted: p.highlighted } : {}),
            ...(p.z_index != null ? { z_index: p.z_index } : {}),
          }
          validateWhiteboardObject(patched)
          activeMap.set(ev.target_id, patched)
          if (p.highlighted) highlightedIds.add(ev.target_id)
          if (isCurrentFrame) updatedIds.add(ev.target_id)
        } else if (ev.event_type === 'highlight_object') {
          if (ev.target_id) {
            if (!activeMap.has(ev.target_id)) {
              throw new Error(`Cannot highlight nonexistent object '${ev.target_id}'.`)
            }
            highlightedIds.add(ev.target_id)
            if (isCurrentFrame) updatedIds.add(ev.target_id)
          }
          if (ev.object) {
            validateWhiteboardObject(ev.object)
            if (activeMap.has(ev.object.id)) {
              throw new Error(`Duplicate highlight object ID '${ev.object.id}'.`)
            }
            activeMap.set(ev.object.id, { ...ev.object })
            if (isCurrentFrame) newlyAddedIds.add(ev.object.id)
          }
        } else if (ev.event_type === 'show_checkpoint' && ev.checkpoint) {
          assertSafeText(ev.checkpoint.prompt, 'checkpoint.prompt')
          assertSafeText(ev.checkpoint.expected_answer, 'checkpoint.expected_answer')
          if (isCurrentFrame) activeCheckpoint = ev.checkpoint
        }
      }

      if (isCurrentFrame && frame.checkpoint) {
        activeCheckpoint = frame.checkpoint
      }
    }
  } catch (err) {
    return {
      objects: [],
      highlightedIds: new Set(),
      newlyAddedIds: new Set(),
      updatedIds: new Set(),
      equations: [],
      previousEquations: [],
      activeCheckpoint: null,
      validationError: err instanceof Error ? err.message : 'Invalid whiteboard scene sequence.',
    }
  }

  const objects = Array.from(activeMap.values()).sort(
    (a, b) => (a.z_index ?? 1) - (b.z_index ?? 1),
  )
  const equations = objects.filter((o): o is EquationObject => o.type === 'equation')

  return {
    objects,
    highlightedIds,
    newlyAddedIds,
    updatedIds,
    equations,
    previousEquations,
    activeCheckpoint,
    validationError: null,
  }
}

export function validateSceneSequence(scene: WhiteboardSceneSequence): string | null {
  const full = reconstructSceneAtStep(scene.frames, scene.frames.length - 1)
  return full.validationError
}

function summarizeVisualDetails(spec: VisualComponentSpec): string[] {
  const details: string[] = []
  const p = spec.payload
  if (p.kind === 'math_plot') {
    details.push(`Plot axes: ${p.x_label} [${p.x_range[0]}..${p.x_range[1]}] vs ${p.y_label} [${p.y_range[0]}..${p.y_range[1]}]`)
    for (const s of p.series.slice(0, 3)) {
      details.push(`Series '${s.label}': ${s.expression || s.latex || `${s.points?.length ?? 0} points`}`)
    }
    if (p.data_provenance_note) details.push(p.data_provenance_note.slice(0, 140))
  } else if (p.kind === 'circuit_diagram') {
    details.push(`Components (${p.components.length}): ${p.components.slice(0, 6).map((c) => `${c.label}[${c.component_type}]`).join(', ')}`)
    const groundNode = p.nodes.find((n) => n.is_reference_ground || n.label?.toLowerCase().includes('gnd'))
    if (groundNode) details.push(`Ground reference node: ${groundNode.id} (${groundNode.label || 'GND'})`)
    const curWires = p.wires.filter((w) => w.current_arrow || w.current_label)
    if (curWires.length) details.push(`Current arrows: ${curWires.map((w) => `${w.current_label || w.id} (${w.from_node_id}->${w.to_node_id})`).join(', ')}`)
    if (p.schematic_note) details.push(p.schematic_note.slice(0, 140))
  } else if (p.kind === 'flowchart' || p.kind === 'process_diagram') {
    details.push(`Steps: ${p.nodes.slice(0, 6).map((n) => n.label).join(' -> ')}`)
  } else if (p.kind === 'concept_map') {
    details.push(`Concepts: ${p.nodes.slice(0, 6).map((n) => n.label).join(', ')}`)
  } else if (p.kind === 'comparison_diagram') {
    details.push(`Compared groups: ${p.columns.map((c) => c.title).join(' vs ')}`)
  } else if (p.kind === 'labelled_illustration') {
    details.push(`Structure: ${p.base_structure_title}; Callouts: ${p.callouts.slice(0, 6).map((c) => c.part_name).join(', ')}`)
  }
  return details.slice(0, 8)
}

export function buildWhiteboardContextSnapshot(params: {
  sceneTitle: string
  stepNumber: number
  totalSteps: number
  stepTitle: string
  stepExplanation: string
  state: ReconstructedSceneState
  activeRichVisual?: VisualComponentSpec | null
}): WhiteboardContextSnapshot {
  const visible_objects: WhiteboardVisibleObjectSummary[] = params.state.objects
    .slice(0, 25)
    .map((obj) => {
      let label = ''
      let role_hint = ''
      if ('label' in obj && obj.label) label = obj.label
      else if ('text' in obj && obj.text) label = obj.text
      else if (obj.type === 'group' && obj.title) label = obj.title
      else if (obj.type === 'visual_component' && obj.visual?.title) label = obj.visual.title

      if (obj.type === 'equation') {
        role_hint = obj.latex
      } else if (obj.type === 'arrow') {
        role_hint = label ? `arrow indicating flow/direction: ${label}` : 'directional arrow'
      } else if (obj.type === 'highlight' && obj.target_id) {
        role_hint = `highlights ${obj.target_id}`
      } else if (obj.type === 'annotation' && obj.target_id) {
        role_hint = `annotates ${obj.target_id}`
      } else if (obj.type === 'visual_component' && obj.visual) {
        role_hint = `${obj.visual.visual_type}: ${obj.visual.accessible_description}`
      }
      return {
        id: obj.id,
        type: obj.type,
        label: label.slice(0, 100),
        role_hint: role_hint.slice(0, 140),
      }
    })

  const inlineVisual = params.state.objects.find((o) => o.type === 'visual_component')
  const focusVisual = params.activeRichVisual ?? (inlineVisual?.type === 'visual_component' ? inlineVisual.visual : null)

  return {
    scene_title: params.sceneTitle.slice(0, 160),
    step_number: Math.max(1, params.stepNumber),
    total_steps: Math.max(1, params.totalSteps),
    step_title: params.stepTitle.slice(0, 160),
    step_explanation: params.stepExplanation.slice(0, 480),
    visible_objects,
    highlighted_ids: Array.from(params.state.highlightedIds).slice(0, 12),
    equations: params.state.equations.map((eq) => `${eq.label || 'Equation'}: ${eq.latex}`).slice(0, 10),
    previous_equations: params.state.previousEquations
      .map((eq) => `${eq.label || 'Equation'}: ${eq.latex}`)
      .slice(0, 10),
    visual_type: focusVisual ? focusVisual.visual_type : 'whiteboard',
    active_component_title: focusVisual ? focusVisual.title.slice(0, 160) : '',
    grounding_mode: focusVisual ? focusVisual.grounding_mode ?? 'source_derived' : 'source_derived',
    visual_details: focusVisual ? summarizeVisualDetails(focusVisual) : [],
  }
}
