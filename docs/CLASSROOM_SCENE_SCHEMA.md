# Classroom Scene Specification (`v1.0`)

> **Version**: `1.0` (`CLASSROOM_SCENE_SCHEMA_VERSION = "1.0"`)
> **Implementations**:
> - Backend Pydantic v2: `backend/app/models/classroom_scene.py`
> - Frontend TypeScript: `frontend/src/types/classroomScene.ts`
> - Controlled Renderer: `frontend/src/components/Scenes/ClassroomSceneRenderer.tsx`

---

## 1. Design Principles

1. **Strongly Typed Discriminated Union**: Every scene binds its outer `scene_type` strictly to `content.kind`. A scene cannot claim to be a `quiz` while carrying slide bullets.
2. **Reuse First**:
   - All PDF grounding uses existing `SourceReference` (`app.models.lesson`).
   - All diagrams/plots reuse existing `VisualComponentSpec` (`app.models.visuals`).
   - Progressive whiteboards reuse existing `WhiteboardSceneSequence` (`app.models.whiteboard`).
   - Quiz choices reuse existing `QuizOption` (`app.models.quiz`).
   - Equations pass `assert_safe_latex` and math simulations pass AST `validate_safe_math_expression` / `compile_safe_parametric_expression`.
3. **Zero Untrusted Code Execution**: Scene JSON never stores executable JavaScript, raw `<script>` / `<iframe>` / `<svg>` tags, `on*=` handlers, or arbitrary HTML strings.
4. **Source Traceability**: Every scene records `source_refs[]` linking explanations, equations, and questions back to exact PDF pages, sections, and evidence passages.

---

## 2. Top-Level `ClassroomScene` Fields

| Field | Type | Description |
|---|---|---|
| `scene_id` | `string` (id pattern) | Stable scene identifier (`[A-Za-z][A-Za-z0-9_:-]{1,63}`) |
| `schema_version` | `"1.0"` | Contract version for safe forward migrations |
| `scene_type` | enum | `lecture_slide` \| `whiteboard_explanation` \| `derivation` \| `diagram` \| `interactive_simulation` \| `worked_example` \| `discussion` \| `quiz` \| `project_activity` |
| `order_index` | `integer >= 0` | Position within `ClassroomDeck.scenes` |
| `title` | `string` | Scene display heading |
| `learning_objective` | `string` | What the learner masters in this scene |
| `explanation` | `string` | Structured teacher framing & summary prose |
| `estimated_duration_seconds` | `integer (10..3600)` | Pacing budget for playback & study plans |
| `source_refs` | `SourceReference[]` | Supporting PDF pages, sections, evidence IDs & quote snippets |
| `related_topic_ids` / `concept_ids` / `equation_ids` | `string[]` | Links into Day 6 Knowledge Graph entities |
| `narration` | `NarrationScriptSpec` | Spoken narration text, teacher notes, misconception watches, ordered speech beats, optional `audio_asset_id` |
| `discussion_turns` | `DiscussionTurn[]` | Optional multi-persona teacher / classmate exchanges anchored to this scene |
| `interaction_controls` | `InteractionControl[]` | Allowed learner actions (interrupt tutor, re-explain simpler, adjust parameters, step board, inspect PDF) |
| `content` | discriminated union | Scene-type-specific typed payload (`content.kind == scene_type`) |

---

## 3. Supported Scene Types & Payload Contracts

| `scene_type` / `content.kind` | Core Structured Fields |
|---|---|
| `lecture_slide` | `subtitle`, `summary_bullets[]`, `callout_blocks[]` (`note`/`definition`/`pitfall`/`key_insight`), `key_equations[]` (`id`, `label`, `latex`, `meaning`), optional `visual_component` |
| `whiteboard_explanation` | `board_summary`, `whiteboard_scene` (`WhiteboardSceneSequence`), `focus_cues[]` (`spotlight`/`laser`/`highlight` over board `target_object_id`) |
| `derivation` | `goal_statement`, `steps[]` (`step_number`, `title`, `latex`, `justification`, `source_refs`) |
| `diagram` | `visual_component` (`VisualComponentSpec`), `inspection_callouts[]` |
| `interactive_simulation` | `simulation_kind` (`parametric_curve`/`circuit_operating_point`/`step_response`/`harmonic_wave`), `prediction_prompt`, `parameters[]` (sliders with `min`/`max`/`step`/`default_value`), `presets[]`, axis ranges & labels, `curves[]` (AST math over `x` + parameters), `metrics[]` (live scalar readouts), `insight_rules[]` |
| `worked_example` | `problem_statement`, `given_values[]`, `solution_steps[]`, `final_answer` |
| `discussion` | `prompt_question`, `participant_roles[]`, `turns[]`, `student_prompt_hint` |
| `quiz` | `question_id`, `question_type` (`single_choice`/`multiple_choice`/`true_false`/`numerical`/`short_answer`), `prompt`, `prompt_latex?`, `options[]`, expected answer spec, `hint`, `explanation`, `common_misconception`, optional `classmate_reaction` |
| `project_activity` | `scenario_title`, `brief`, `milestones[]` (`id`, `title`, `deliverable`, `guidance`) |

---

## 4. Validated JSON Examples (4 Scene Types)

All four examples below validate strictly against `ClassroomScene` in `backend/tests/test_classroom_scene_schema.py`.

### Example 1 — `lecture_slide` (BJT Voltage-Divider Bias & Thermal Stability)

```json
{
  "scene_id": "scene_bjt_slide_01",
  "schema_version": "1.0",
  "scene_type": "lecture_slide",
  "order_index": 0,
  "title": "Why Fixed Bias Drifts and Voltage-Divider Bias Stabilizes the Q-Point",
  "learning_objective": "Contrast fixed base-current biasing against stiff voltage-divider emitter-degenerated biasing.",
  "explanation": "A reliable amplifier must keep its quiescent collector current ICQ steady even when transistor beta varies with temperature or device substitution.",
  "estimated_duration_seconds": 95,
  "source_refs": [
    {
      "document_id": "6eb24171-230f-40de-ad1d-5e4c975a077e",
      "page_number": 12,
      "section_id": "sec_3_2",
      "quote_snippet": "The voltage-divider bias network establishes a nearly beta-independent base voltage when R2 is small compared to beta RE."
    }
  ],
  "related_topic_ids": ["topic_vd_bias"],
  "related_concept_ids": ["concept_q_point"],
  "related_equation_ids": ["eq_ic_beta_ib"],
  "narration": {
    "spoken_text": "Notice how fixed bias ties the collector current directly to beta. By adding an emitter resistor and a resistive divider at the base, emitter feedback stabilizes the quiescent operating point.",
    "teacher_notes": "Emphasize that beta can vary by 2x to 4x across transistor batches.",
    "misconception_watch": [
      "Learners often assume VB = VCC * R2 / (R1 + R2) stays exact even when base current loading is large."
    ],
    "beats": [
      {
        "beat_id": "beat_slide_1",
        "order_index": 0,
        "spoken_text": "Compare the sensitivity of fixed bias versus voltage-divider bias.",
        "focus_target_id": "callout_stability",
        "estimated_duration_ms": 4800
      }
    ]
  },
  "discussion_turns": [
    {
      "turn_id": "turn_curious_1",
      "role": "classmate_curious",
      "speaker_name": "Maya",
      "message": "If beta changes from 100 to 200, why doesn't IC double in voltage-divider bias?",
      "target_element_id": "eq_stiff_divider"
    }
  ],
  "interaction_controls": [
    {
      "control_id": "ctrl_interrupt_1",
      "control_type": "interrupt_tutor",
      "label": "Pause & ask teacher"
    },
    {
      "control_id": "ctrl_source_1",
      "control_type": "inspect_source",
      "label": "View PDF p. 12"
    }
  ],
  "content": {
    "kind": "lecture_slide",
    "subtitle": "Operating-point stability against transistor beta spread",
    "summary_bullets": [
      "Fixed bias makes I_CQ directly proportional to beta, causing thermal runaway risk.",
      "An emitter resistor R_E introduces negative DC feedback that opposes changes in I_E.",
      "Making R_TH << beta * R_E keeps base voltage V_B stiff across device variations."
    ],
    "callout_blocks": [
      {
        "id": "callout_stability",
        "label": "Design Rule of Thumb",
        "body": "Ensure beta * R_E >= 10 * R2 so the Thevenin base resistance loads the base minimally.",
        "tone": "key_insight",
        "equation_latex": "\\beta R_E \\ge 10 R_2"
      },
      {
        "id": "callout_pitfall",
        "label": "Common Trap",
        "body": "Never skip the Thevenin check before applying the ideal divider shortcut.",
        "tone": "pitfall"
      }
    ],
    "key_equations": [
      {
        "id": "eq_stiff_divider",
        "label": "Approximate Base Voltage",
        "latex": "V_B \\approx V_{CC} \\frac{R_2}{R_1 + R_2}",
        "meaning": "Holds when divider current dominates base current IB."
      },
      {
        "id": "eq_icq_approx",
        "label": "Emitter & Collector Current",
        "latex": "I_C \\approx I_E = \\frac{V_B - V_{BE}}{R_E}",
        "meaning": "Depends mainly on resistors and VBE rather than beta."
      }
    ]
  }
}
```

### Example 2 — `whiteboard_explanation` (Progressive BJT KVL Board Walkthrough)

```json
{
  "scene_id": "scene_bjt_wb_02",
  "schema_version": "1.0",
  "scene_type": "whiteboard_explanation",
  "order_index": 1,
  "title": "Step-by-Step Board Derivation: Exact Thevenin Base Loop",
  "learning_objective": "Derive the exact IB equation by reducing the bias divider to its Thevenin equivalent.",
  "explanation": "Watch the circuit reduction unfold progressively on the board: first compute VTH and RTH, then apply KVL around the base-emitter loop.",
  "estimated_duration_seconds": 110,
  "source_refs": [
    {
      "document_id": "6eb24171-230f-40de-ad1d-5e4c975a077e",
      "page_number": 14,
      "section_id": "sec_3_3",
      "quote_snippet": "Replacing R1 and R2 with Vth and Rth yields IB = (Vth - VBE) / (Rth + (beta + 1) RE)."
    }
  ],
  "related_topic_ids": ["topic_thevenin_bjt"],
  "related_concept_ids": ["concept_thevenin_equiv"],
  "related_equation_ids": ["eq_ib_exact"],
  "narration": {
    "spoken_text": "Step one removes the transistor to find the open-circuit Thevenin voltage Vth and resistance Rth. Step two writes KVL from Vth through the base-emitter junction and emitter resistor to ground.",
    "teacher_notes": "Pause on frame 2 to remind learners that emitter current equals (beta + 1) * IB.",
    "misconception_watch": ["Forgetting the (beta + 1) multiplier when reflecting RE into the base loop."],
    "beats": [
      {
        "beat_id": "beat_wb_1",
        "order_index": 0,
        "spoken_text": "First, replace R1 and R2 with Vth and Rth.",
        "focus_target_id": "wb_thevenin_box",
        "estimated_duration_ms": 4200
      },
      {
        "beat_id": "beat_wb_2",
        "order_index": 1,
        "spoken_text": "Next, apply KVL around the base-emitter loop to solve for IB.",
        "focus_target_id": "wb_eq_ib",
        "estimated_duration_ms": 5100
      }
    ]
  },
  "interaction_controls": [
    {
      "control_id": "ctrl_wb_step",
      "control_type": "step_whiteboard",
      "label": "Step through board frames"
    },
    {
      "control_id": "ctrl_wb_simpler",
      "control_type": "re_explain_simpler",
      "label": "Explain (beta + 1) reflection"
    }
  ],
  "content": {
    "kind": "whiteboard_explanation",
    "board_summary": "Progressive two-frame reduction from bias divider to exact base current.",
    "focus_cues": [
      {
        "id": "cue_spotlight_thevenin",
        "step_number": 1,
        "target_object_id": "wb_thevenin_box",
        "cue_kind": "spotlight",
        "caption": "Focus on open-circuit divider node voltage Vth"
      },
      {
        "id": "cue_laser_ib",
        "step_number": 2,
        "target_object_id": "wb_eq_ib",
        "cue_kind": "laser",
        "caption": "Notice (beta + 1) multiplying RE in the denominator"
      }
    ],
    "whiteboard_scene": {
      "id": "wb_scene_thevenin_01",
      "document_id": "6eb24171-230f-40de-ad1d-5e4c975a077e",
      "title": "Thevenin Reduction of Voltage-Divider Bias",
      "subject": "Analog Electronics",
      "source_pages": [14],
      "frames": [
        {
          "id": "frame_1",
          "step_number": 1,
          "title": "Compute Base Thevenin Equivalent",
          "explanation": "Disconnect the BJT base terminal to find V_th and R_th looking back into R1 and R2.",
          "events": [
            {
              "event_type": "add_object",
              "object": {
                "id": "wb_thevenin_box",
                "type": "rect",
                "x": 40,
                "y": 40,
                "width": 310,
                "height": 110,
                "label": "Thevenin Base Network",
                "fill": "paper",
                "stroke": "pine"
              }
            },
            {
              "event_type": "reveal_equation",
              "object": {
                "id": "wb_eq_vth",
                "type": "equation",
                "x": 60,
                "y": 180,
                "label": "Thevenin Voltage",
                "latex": "V_{th} = V_{CC} \\frac{R_2}{R_1 + R_2}, \\quad R_{th} = R_1 \\parallel R_2"
              }
            }
          ],
          "equation_refs": ["eq_vth"],
          "evidence_refs": [
            {
              "document_id": "6eb24171-230f-40de-ad1d-5e4c975a077e",
              "page_number": 14,
              "section_id": "sec_3_3",
              "quote_snippet": "Vth = VCC * R2 / (R1 + R2)"
            }
          ],
          "duration_ms": 4500
        },
        {
          "id": "frame_2",
          "step_number": 2,
          "title": "Apply Base-Emitter Loop KVL",
          "explanation": "Substitute IE = (beta + 1) * IB and solve for base current.",
          "events": [
            {
              "event_type": "reveal_equation",
              "object": {
                "id": "wb_eq_ib",
                "type": "equation",
                "x": 60,
                "y": 280,
                "label": "Exact Base Current",
                "latex": "I_B = \\frac{V_{th} - V_{BE}}{R_{th} + (\\beta + 1)R_E}"
              }
            },
            {
              "event_type": "highlight_object",
              "target_id": "wb_eq_ib",
              "highlight_tone": "terracotta",
              "note": "Denominator shows reflected emitter resistance."
            }
          ],
          "equation_refs": ["eq_ib_exact"],
          "evidence_refs": [
            {
              "document_id": "6eb24171-230f-40de-ad1d-5e4c975a077e",
              "page_number": 14,
              "section_id": "sec_3_3",
              "quote_snippet": "IB = (Vth - VBE) / (Rth + (beta + 1) RE)"
            }
          ],
          "duration_ms": 5000
        }
      ]
    }
  }
}
```

### Example 3 — `interactive_simulation` (Controlled Parametric DC Load-Line & Q-Point Lab)

```json
{
  "scene_id": "scene_bjt_sim_03",
  "schema_version": "1.0",
  "scene_type": "interactive_simulation",
  "order_index": 2,
  "title": "Interactive Lab: Tune R2 and VCC to Position the DC Load Line",
  "learning_objective": "Observe how varying supply voltage VCC, emitter resistance RE, and lower bias resistor R2 shifts ICQ and VCEQ along the DC load line.",
  "explanation": "Adjust the parameters below to compute the quiescent collector current, collector-emitter voltage, and DC load line curve live without risking saturation or cutoff.",
  "estimated_duration_seconds": 150,
  "source_refs": [
    {
      "document_id": "6eb24171-230f-40de-ad1d-5e4c975a077e",
      "page_number": 16,
      "section_id": "sec_3_4",
      "quote_snippet": "Plotting IC versus VCE = VCC - IC (RC + RE) locates the active-region Q-point."
    }
  ],
  "related_topic_ids": ["topic_dc_load_line"],
  "related_concept_ids": ["concept_q_point", "concept_saturation"],
  "related_equation_ids": ["eq_dc_load_line"],
  "narration": {
    "spoken_text": "First predict what happens to VCEQ when you increase R2. Then move the R2 slider upward and watch collector current climb down the load line toward saturation.",
    "teacher_notes": "All calculations run locally via our constrained safe math evaluator.",
    "misconception_watch": ["Increasing base current indefinitely cannot push IC beyond VCC / (RC + RE)."],
    "beats": [
      {
        "beat_id": "beat_sim_1",
        "order_index": 0,
        "spoken_text": "Inspect the default centered Q-point first, then try the Near-Saturation preset.",
        "estimated_duration_ms": 5000
      }
    ]
  },
  "interaction_controls": [
    {
      "control_id": "ctrl_sim_run",
      "control_type": "run_simulation",
      "label": "Adjust circuit parameters"
    },
    {
      "control_id": "ctrl_sim_ask",
      "control_type": "ask_question",
      "label": "Ask why Q-point saturated"
    }
  ],
  "content": {
    "kind": "interactive_simulation",
    "simulation_kind": "circuit_operating_point",
    "prediction_prompt": "Predict before moving the sliders: if R2 increases while R1 stays fixed, does VCEQ increase toward cutoff or drop toward saturation?",
    "parameters": [
      {
        "id": "VCC",
        "label": "Supply Voltage VCC",
        "unit": "V",
        "min_value": 6.0,
        "max_value": 24.0,
        "step": 0.5,
        "default_value": 12.0
      },
      {
        "id": "R1",
        "label": "Upper Divider R1",
        "unit": "kOhm",
        "min_value": 10.0,
        "max_value": 100.0,
        "step": 2.0,
        "default_value": 39.0
      },
      {
        "id": "R2",
        "label": "Lower Divider R2",
        "unit": "kOhm",
        "min_value": 2.0,
        "max_value": 30.0,
        "step": 0.5,
        "default_value": 8.2
      },
      {
        "id": "RC",
        "label": "Collector Resistor RC",
        "unit": "kOhm",
        "min_value": 0.5,
        "max_value": 5.0,
        "step": 0.1,
        "default_value": 2.2
      },
      {
        "id": "RE",
        "label": "Emitter Resistor RE",
        "unit": "kOhm",
        "min_value": 0.2,
        "max_value": 3.0,
        "step": 0.1,
        "default_value": 1.0
      }
    ],
    "presets": [
      {
        "id": "preset_midband",
        "label": "Centered Active Q-Point",
        "description": "Balanced headroom across active swing",
        "values": { "VCC": 12.0, "R1": 39.0, "R2": 8.2, "RC": 2.2, "RE": 1.0 }
      },
      {
        "id": "preset_high_vb",
        "label": "Near-Saturation Warning",
        "description": "Higher R2 raises VB and drives VCEQ down",
        "values": { "VCC": 12.0, "R1": 39.0, "R2": 22.0, "RC": 2.2, "RE": 1.0 }
      }
    ],
    "x_axis_label": "Collector-Emitter Voltage VCE",
    "y_axis_label": "Collector Current IC",
    "x_unit": "V",
    "y_unit": "mA",
    "x_range": [0.0, 24.0],
    "y_range": [0.0, 8.0],
    "curves": [
      {
        "id": "curve_load_line",
        "label": "DC Load Line IC(VCE)",
        "expression": "max(0, (VCC - x) / (RC + RE))",
        "color": "pine",
        "dashed": false
      }
    ],
    "metrics": [
      {
        "id": "metric_vb",
        "label": "Approx. Base Voltage VB",
        "expression": "VCC * R2 / (R1 + R2)",
        "unit": "V",
        "format_precision": 2
      },
      {
        "id": "metric_icq",
        "label": "Approx. Collector Current ICQ",
        "expression": "min(VCC / (RC + RE), max(0, (VCC * R2 / (R1 + R2) - 0.7) / RE))",
        "unit": "mA",
        "format_precision": 2
      },
      {
        "id": "metric_vceq",
        "label": "Collector-Emitter Voltage VCEQ",
        "expression": "max(0.2, VCC - min(VCC / (RC + RE), max(0, (VCC * R2 / (R1 + R2) - 0.7) / RE)) * (RC + RE))",
        "unit": "V",
        "format_precision": 2
      }
    ],
    "insight_rules": [
      "Increasing R2 raises V_B, which increases I_CQ and slides the Q-point upward/left toward V_CE(sat).",
      "Increasing V_CC shifts the horizontal x-intercept of the DC load line rightward, expanding output voltage swing."
    ]
  }
}
```

### Example 4 — `quiz` (Inline Formative Classroom Checkpoint with Classmate Reaction)

```json
{
  "scene_id": "scene_bjt_quiz_04",
  "schema_version": "1.0",
  "scene_type": "quiz",
  "order_index": 3,
  "title": "Quick Classroom Check: Predicting Q-Point Shift",
  "learning_objective": "Diagnose how emitter resistance RE stabilizes collector current against beta spread.",
  "explanation": "Check your understanding before advancing to small-signal AC modeling.",
  "estimated_duration_seconds": 75,
  "source_refs": [
    {
      "document_id": "6eb24171-230f-40de-ad1d-5e4c975a077e",
      "page_number": 15,
      "section_id": "sec_3_3",
      "quote_snippet": "When Rth is much smaller than (beta + 1) RE, IC becomes nearly independent of current gain beta."
    }
  ],
  "related_topic_ids": ["topic_vd_bias"],
  "related_concept_ids": ["concept_q_point"],
  "related_equation_ids": ["eq_ib_exact"],
  "narration": {
    "spoken_text": "Take a moment to reason through what happens if a replacement transistor has twice the beta in a stiff voltage-divider circuit.",
    "teacher_notes": "If learner picks option A, contrast fixed bias vs emitter feedback.",
    "misconception_watch": ["Confusing fixed-bias proportionality IC = beta * IB with stiff voltage-divider stability."],
    "beats": [
      {
        "beat_id": "beat_quiz_1",
        "order_index": 0,
        "spoken_text": "Read the prompt carefully and choose the best prediction.",
        "estimated_duration_ms": 4000
      }
    ]
  },
  "interaction_controls": [
    {
      "control_id": "ctrl_quiz_submit",
      "control_type": "submit_quiz",
      "label": "Check Answer"
    }
  ],
  "content": {
    "kind": "quiz",
    "question_id": "q_bjt_stability_check",
    "question_type": "single_choice",
    "prompt": "In a stiff voltage-divider bias circuit where beta * R_E >= 10 * R_2, if the transistor is replaced by one with double the current gain beta, what happens to I_CQ?",
    "prompt_latex": "\\beta R_E \\ge 10 R_2 \\implies \\Delta I_{CQ}\\text{ when }\\beta \\to 2\\beta",
    "options": [
      { "id": "opt_a", "text": "ICQ approximately doubles along with beta." },
      { "id": "opt_b", "text": "ICQ stays nearly constant because VB and RE set emitter current." },
      { "id": "opt_c", "text": "ICQ drops to half because base current decreases to zero." },
      { "id": "opt_d", "text": "VCEQ immediately collapses to 0 V regardless of VCC." }
    ],
    "correct_option_id": "opt_b",
    "hint": "Look at IE = (Vth - VBE) / (RE + Rth / (beta + 1)). When the second denominator term is tiny, how sensitive is IE to beta?",
    "explanation": "Because V_th is fixed by the divider and R_th / (beta + 1) << R_E, doubling beta cuts the small correction term in half, leaving I_E and I_CQ nearly unchanged.",
    "common_misconception": "In fixed bias, I_B is constant so I_C doubles with beta; with emitter feedback and a stiff divider, I_B automatically drops so I_C remains regulated.",
    "classmate_reaction": {
      "turn_id": "turn_peer_react",
      "role": "classmate_pragmatic",
      "speaker_name": "Arjun",
      "message": "Oh! So the emitter resistor acts like negative feedback—if IC tries to rise, VE rises, shrinking Vth - VE and pulling IB back down."
    }
  }
}
```
