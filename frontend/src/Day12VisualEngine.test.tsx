import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { compileSafeMathExpression, samplePlotExpression } from './components/Visuals/safeMathExpr'
import { MathPlotRenderer } from './components/Visuals/MathPlotRenderer'
import { CircuitDiagramRenderer } from './components/Visuals/CircuitDiagramRenderer'
import { FlowchartRenderer, computeFlowchartLayout } from './components/Visuals/FlowchartRenderer'
import { VisualComponentRenderer } from './components/Visuals/VisualComponentRenderer'
import { KnowledgeExplorer } from './components/Knowledge/KnowledgeExplorer'
import { buildWhiteboardContextSnapshot, reconstructSceneAtStep } from './components/Classroom/whiteboardSceneReducer'
import type { DocumentDetail } from './types/document'
import type { DocumentKnowledgeResponse } from './types/knowledge'
import type { VisualComponentSpec } from './types/visuals'
import type { WhiteboardFrameScene } from './types/whiteboard'

describe('Day 12 Advanced Visual Learning Engine', () => {
  it('safely compiles and samples math AST expressions without eval/Function and handles domain discontinuities', () => {
    const fn = compileSafeMathExpression('2*x^2 - 3*x + 1')
    expect(fn.ok).toBe(true)
    if (fn.ok) expect(fn.fn(2)).toBeCloseTo(3, 6)

    // Unsafe code, assignments, arbitrary identifiers must fail safely
    expect(compileSafeMathExpression('eval(x)').ok).toBe(false)
    expect(compileSafeMathExpression('window.alert(1)').ok).toBe(false)
    expect(compileSafeMathExpression('x = 1').ok).toBe(false)

    // Discontinuous 1/x splits into clean segments without NaN crash
    const inv = samplePlotExpression('1/x', -2, 2, -5, 5, 40)
    expect(inv.error).toBeNull()
    expect(inv.segments.length).toBeGreaterThanOrEqual(2)
  })

  it('renders interactive MathPlotRenderer with curves, tangents, point inspection, zoom/reset, and invalid/empty states', async () => {
    const user = userEvent.setup()
    render(
      <MathPlotRenderer
        payload={{
          kind: 'math_plot',
          x_label: 'IB',
          x_unit: 'mA',
          y_label: 'IC',
          y_unit: 'mA',
          x_range: [0, 0.1],
          y_range: [0, 16],
          series: [
            { id: 's_b100', label: 'Gain 100', kind: 'function', expression: '100*x', latex: 'I_C = 100 I_B', color: 'pine' },
            { id: 's_pts', label: 'Measured', kind: 'bar', points: [{ x: 0.05, y: 5 }], color: 'terracotta' },
          ],
          annotations: [
            { id: 'a_q', kind: 'point', x: 0.05, y: 5.0, label: 'Q-point (0.05, 5)' },
            { id: 'a_tan', kind: 'tangent', x: 0.05, y: 5.0, slope: 100, label: 'Slope 100' },
          ],
          data_provenance_note: 'Illustrative active-region transfer curve.',
        }}
      />,
    )

    expect(screen.getByLabelText(/Cartesian plot of IC versus IB/i)).toBeInTheDocument()
    expect(screen.getByTestId('plot-inspect-readout').textContent).toContain('x ∈ [')
    expect(screen.getByText(/Illustrative active-region transfer curve/i)).toBeInTheDocument()

    // Click zoom in & reset view
    await user.click(screen.getByRole('button', { name: /Zoom in plot/i }))
    expect(screen.getByTestId('plot-inspect-readout').textContent).toContain('0.0125')
    await user.click(screen.getByRole('button', { name: /Reset plot view/i }))
    expect(screen.getByTestId('plot-inspect-readout').textContent).toContain('0.100')

    // Invalid bounds & empty series render honest recovery states
    render(
      <MathPlotRenderer
        payload={{
          kind: 'math_plot',
          x_label: 'x',
          y_label: 'y',
          x_range: [5, 1],
          y_range: [0, 10],
          series: [],
        }}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent(/Invalid axis bounds/i)
  })

  it('renders CircuitDiagramRenderer node-wire schematic cleanly and rejects dangling node references', async () => {
    const user = userEvent.setup()
    const { container } = render(
      <CircuitDiagramRenderer
        payload={{
          kind: 'circuit_diagram',
          is_conceptual_schematic: true,
          schematic_note: 'Conceptual schematic grounded to BJT PDF.',
          nodes: [
            { id: 'n_vcc', x: 300, y: 50, label: '+VCC', is_junction: true },
            { id: 'n_base', x: 160, y: 200, label: 'VB', is_junction: true },
            { id: 'n_col', x: 300, y: 160, label: 'VC' },
            { id: 'n_emit', x: 300, y: 240, label: 'VE' },
            { id: 'n_gnd', x: 300, y: 360, label: 'GND', is_reference_ground: true },
          ],
          components: [
            { id: 'c_r1', component_type: 'resistor', label: 'R1', from_node_id: 'n_vcc', to_node_id: 'n_base' },
            { id: 'c_re', component_type: 'resistor', label: 'RE', from_node_id: 'n_emit', to_node_id: 'n_gnd' },
            { id: 'c_q1', component_type: 'npn_bjt', label: 'Q1', from_node_id: 'n_col', to_node_id: 'n_emit', control_node_id: 'n_base' },
          ],
          wires: [
            { id: 'w_ib', from_node_id: 'n_base', to_node_id: 'n_col', current_arrow: true, current_label: 'IB' },
          ],
          voltage_markers: [
            { id: 'vm_vbe', pos_node_id: 'n_base', neg_node_id: 'n_emit', label: 'VBE = 0.7 V' },
          ],
        }}
      />,
    )

    expect(container.querySelector('[data-circuit-component="c_q1"]')).not.toBeNull()
    expect(container.querySelector('[data-circuit-wire="w_ib"]')).not.toBeNull()
    expect(container.querySelector('[data-circuit-voltage="vm_vbe"]')).not.toBeNull()

    // Click component to inspect connections
    await user.click(container.querySelector('[data-circuit-component="c_q1"]')!)
    expect(screen.getByText(/Q1 \(npn_bjt\) · Nodes n_col → n_emit/i)).toBeInTheDocument()

    // Dangling node wire fails safely
    render(
      <CircuitDiagramRenderer
        payload={{
          kind: 'circuit_diagram',
          nodes: [{ id: 'n1', x: 100, y: 100 }],
          components: [],
          wires: [{ id: 'w_bad', from_node_id: 'n1', to_node_id: 'missing_node' }],
        }}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent(/Invalid circuit topology/i)
  })

  it('computes non-overlapping deterministic FlowchartRenderer layout and renders decision/feedback branches', async () => {
    const user = userEvent.setup()
    const nodes = [
      { id: 'fn1', kind: 'start_end' as const, label: 'Start Bias Check' },
      { id: 'fn2', kind: 'decision' as const, label: 'Stiff Divider?', detail: 'Check (beta+1)RE >= 10 R2' },
      { id: 'fn3', kind: 'process' as const, label: 'Solve VTH & RTH' },
    ]
    const edges = [
      { id: 'e1', from_id: 'fn1', to_id: 'fn2' },
      { id: 'e2', from_id: 'fn2', to_id: 'fn3', label: 'Exact' },
      { id: 'e3', from_id: 'fn3', to_id: 'fn2', label: 'Recheck', is_feedback: true },
    ]
    const layout = computeFlowchartLayout(nodes, edges, 'top_to_bottom')
    expect(layout.positioned.get('fn2')!.layer).toBe(1)
    expect(layout.positioned.get('fn3')!.layer).toBe(2)

    const { container } = render(<FlowchartRenderer payload={{ kind: 'flowchart', nodes, edges }} />)
    await user.click(container.querySelector('[data-flowchart-node="fn2"]')!)
    expect(screen.getByText(/Check \(beta\+1\)RE >= 10 R2/i)).toBeInTheDocument()
  })

  it('renders comparison diagrams, labelled illustrations, progressive visual_component frames, and Knowledge Explorer Concept Map', async () => {
    const user = userEvent.setup()
    const onInspect = vi.fn()

    const compSpec: VisualComponentSpec = {
      id: 'vis_comp',
      visual_type: 'comparison_diagram',
      title: 'Fixed vs Voltage-Divider Bias',
      grounding_mode: 'source_derived',
      accessible_description: 'Comparison between fixed bias and voltage-divider bias stability.',
      source_refs: [{ document_id: 'doc_bjt', page_number: 5, section_id: null, quote_snippet: '' }],
      payload: {
        kind: 'comparison_diagram',
        columns: [
          { id: 'col1', title: 'Fixed Bias', badge: 'Simple', items: ['Sensitive to \\( \\beta \\)'], equation_latex: 'I_C = \\beta I_B' },
          { id: 'col2', title: 'Voltage-Divider Bias', badge: 'Stable', items: ['Stabilized by \\( R_E \\)'], equation_latex: 'V_{TH} = V_{CC}\\frac{R_2}{R_1+R_2}' },
        ],
      },
    }
    const illSpec: VisualComponentSpec = {
      id: 'vis_ill',
      visual_type: 'labelled_illustration',
      title: 'Transistor Junction Labels',
      grounding_mode: 'conceptual_model',
      accessible_description: 'BJT structure diagram.',
      payload: {
        kind: 'labelled_illustration',
        domain: 'Electronics',
        base_structure_title: 'npn Silicon BJT',
        callouts: [
          { id: 'c_b', part_name: 'Base Region', description: 'Thin lightly doped p-type layer.', anchor_x: 32, anchor_y: 50, label_x: 14, label_y: 30 },
          { id: 'c_c', part_name: 'Collector', description: 'Collects minority carriers.', anchor_x: 68, anchor_y: 35, label_x: 84, label_y: 25 },
        ],
      },
    }

    render(
      <div>
        <VisualComponentRenderer spec={compSpec} onInspectPage={onInspect} />
        <VisualComponentRenderer spec={illSpec} />
      </div>,
    )
    expect(screen.getByText('Source-Derived PDF Evidence')).toBeInTheDocument()
    expect(screen.getByText('Conceptual / Illustrative Model')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /p\. 5/i }))
    expect(onInspect).toHaveBeenCalledWith(5)

    // Progressive whiteboard reconstruction + context snapshot for Tutor awareness
    const frames: WhiteboardFrameScene[] = [
      {
        id: 'f1',
        step_number: 1,
        title: 'Bias Comparison',
        explanation: 'Show comparison on whiteboard.',
        events: [{ event_type: 'add_object', object: { id: 'obj_vis', type: 'visual_component', visual: compSpec } }],
        equation_refs: [],
        evidence_refs: [],
        duration_ms: 3500,
        checkpoint: null,
      },
    ]
    const state = reconstructSceneAtStep(frames, 0)
    expect(state.validationError).toBeNull()
    const snap = buildWhiteboardContextSnapshot({
      sceneTitle: 'BJT Topologies',
      stepNumber: 1,
      totalSteps: 1,
      stepTitle: 'Bias Comparison',
      stepExplanation: 'Comparing biasing circuits.',
      state,
    })
    expect(snap.visual_type).toBe('comparison_diagram')
    expect(snap.visual_details?.[0]).toContain('Fixed Bias vs Voltage-Divider Bias')

    // Knowledge Explorer reuses Day 6 knowledge graph to navigate via Concept Map
    const doc: DocumentDetail = {
      document_id: 'doc_bjt',
      filename: 'BJT_Biasing_Problems.pdf',
      file_size_bytes: 1024,
      page_count: 10,
      extracted_characters: 4000,
      section_count: 1,
      has_selectable_text: true,
      heading_source: 'toc',
      extraction_status: 'completed',
      created_at: '2026-01-01T00:00:00Z',
      metadata: { title: 'BJT Guide', author: 'Author', subject: 'Electronics', creator: 'LaTeX' },
      pages: [],
      sections: [],
    }
    const kg: DocumentKnowledgeResponse = {
      overview: {
        document_id: 'doc_bjt',
        title: 'BJT Guide',
        subject: 'Electronics',
        document_type: 'textbook',
        short_description: 'BJT DC biasing',
        learning_level: 'undergraduate',
        language: 'en',
        total_pages: 10,
        chapter_count: 1,
        topic_count: 2,
        concept_count: 0,
        equation_count: 1,
        dependency_count: 1,
        structural_authority: 'toc',
        understanding_status: 'completed',
        understanding_version: '1.0',
        extractor_version: '1.0',
        generated_at: '2026-01-01T00:00:00Z',
        provider: 'mock',
        model: 'mock-v1',
      },
      chapters: [
        {
          id: 'ch_1',
          title: 'BJT Biasing',
          description: 'Core concepts',
          order_index: 0,
          start_page: 1,
          end_page: 10,
          source_type: 'toc',
          source_section_id: null,
          topics: [
            {
              id: 't_basics',
              title: 'BJT Basics',
              description: 'Current gain',
              chapter_id: 'ch_1',
              start_page: 1,
              end_page: 3,
              order_index: 0,
              source_type: 'toc',
              source_pages: [1],
              learning_objectives: [],
              worked_examples: [],
              key_concepts: [],
              equations: [],
              prerequisites: [],
            },
            {
              id: 't_vdb',
              title: 'Voltage-divider Bias',
              description: 'Uses Thévenin equivalent',
              chapter_id: 'ch_1',
              start_page: 5,
              end_page: 6,
              order_index: 1,
              source_type: 'toc',
              source_pages: [5],
              learning_objectives: [],
              worked_examples: [],
              key_concepts: [],
              equations: [
                {
                  id: 'eq_vth',
                  name: 'Thévenin Voltage',
                  latex: 'V_{TH} = V_{CC}\\frac{R_2}{R_1+R_2}',
                  description: 'Divider voltage',
                  topic_id: 't_vdb',
                  source_pages: [5],
                  variables: [],
                },
              ],
              prerequisites: [
                {
                  source_topic_id: 't_vdb',
                  prerequisite_topic_id: 't_basics',
                  relationship_reason: 'Requires KCL & beta definition',
                  confidence: 0.9,
                },
              ],
            },
          ],
        },
      ],
      prerequisites: [
        {
          source_topic_id: 't_vdb',
          prerequisite_topic_id: 't_basics',
          relationship_reason: 'Requires KCL & beta definition',
          confidence: 0.9,
        },
      ],
      reused_cached: true,
    }

    const onInspectKg = vi.fn()
    const { container } = render(
      <KnowledgeExplorer
        document={doc}
        knowledge={kg}
        status={null}
        busy={false}
        error=""
        onAnalyze={async () => {}}
        onRetry={async () => {}}
        onInspectPage={onInspectKg}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: /Explore Concept Map/i }))
    expect(screen.getByLabelText('Concept map renderer')).toBeInTheDocument()
    const vdbNode = container.querySelector('[data-concept-node="t_vdb"]')
    expect(vdbNode).not.toBeNull()
    fireEvent.click(vdbNode!)
    expect(within(screen.getByLabelText('Selected Topic Knowledge Detail')).getByRole('heading', { name: 'Voltage-divider Bias' })).toBeInTheDocument()
  })
})
