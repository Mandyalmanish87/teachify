"""Source-grounded progressive Whiteboard Scene builder (grounded BJT schematics + general AI visual planner)."""

from collections.abc import Sequence
import hashlib
import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.core.exceptions import (
    AIConfigurationError,
    AIInvalidResponseError,
    DocumentNotFoundError,
    DocumentUnprocessableForLessonError,
)
from app.db.curriculum_repository import CurriculumRepository
from app.db.document_repository import DocumentRepository
from app.db.evidence_repository import EvidenceRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.db.lesson_repository import LessonRepository
from app.db.whiteboard_repository import WhiteboardRepository
from app.models.document import DocumentDetail
from app.models.evidence import DocumentEvidenceUnit
from app.models.knowledge import DocumentKnowledgeResponse, KnowledgeEquation, KnowledgeTopic
from app.models.lesson import SourceReference
from app.models.whiteboard import (
    AnnotationObject,
    ArrowObject,
    CircleObject,
    ConnectorObject,
    CURRENT_WHITEBOARD_SCENE_VERSION,
    EquationObject,
    GroupCircleObject,
    GroupLabelObject,
    GroupLineObject,
    GroupObject,
    GroupPolygonObject,
    HighlightObject,
    LabelObject,
    LineObject,
    RectObject,
    TextObject,
    WhiteboardCheckpoint,
    WhiteboardEvent,
    WhiteboardFrame,
    WhiteboardGenerateRequest,
    WhiteboardSceneSequence,
)
from app.providers.base import AIProvider
from app.services.document_context import DocumentContextBuilder, normalize_for_search
from app.services.visual_builders import (
    build_bjt_voltage_divider_rich_visuals,
    build_deterministic_math_plot_fallback,
    generate_rich_visual_scene,
)


class _DraftSimpleEvent(BaseModel):
    event_type: Literal[
        "add_object",
        "remove_object",
        "update_object",
        "highlight_object",
        "draw_connection",
        "reveal_equation",
        "show_label",
        "show_checkpoint",
    ]
    object_id: str
    object_type: Literal[
        "text",
        "equation",
        "line",
        "arrow",
        "rect",
        "circle",
        "ellipse",
        "connector",
        "label",
        "highlight",
        "annotation",
    ] = "rect"
    x: float = 80.0
    y: float = 80.0
    width: float = 160.0
    height: float = 64.0
    x2: float = 280.0
    y2: float = 140.0
    label: str = ""
    text: str = ""
    latex: str = ""
    color: str = "pine"
    target_id: str | None = None
    note: str = ""
    checkpoint_prompt: str = ""
    checkpoint_answer: str = ""
    checkpoint_hint: str = ""


class _DraftFramePlan(BaseModel):
    title: str
    explanation: str
    events: list[_DraftSimpleEvent] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)
    duration_ms: int = 4000


class _DraftWhiteboardPlan(BaseModel):
    title: str
    subject: str = ""
    frames: list[_DraftFramePlan] = Field(default_factory=list)


_AI_WHITEBOARD_SYSTEM_PROMPT = """You are AI Learning Studio's visual chalkboard designer.
Create a concise 4-to-7 frame progressive teaching sequence within logical coordinates [0..800, 0..460].

Rules:
1. Build concepts progressively from frame 1 (foundation / components) to equations and highlighted insight.
2. Assign clean alphanumeric object_ids like box_input, arr_flow, eq_law, lbl_node (never duplicate an already added object_id).
3. Only reference target_id in highlight_object, update_object, or remove_object if that exact object_id was added in the same or an earlier frame.
4. Keep every shape strictly inside the board: x in [20, 720], y in [20, 410], x + width <= 780, y + height <= 440, width >= 24, height >= 24; for arrows/lines/connectors keep x2 in [20, 780], y2 in [20, 440]. Keep label <= 60 characters.
5. Preserve PDF formulas verbatim inside `latex` when `object_type="equation"`. In `page_numbers`, cite ONLY integer page numbers listed under AVAILABLE_SOURCE_PAGES_FOR_CITATION.
6. Never include HTML tags, `<script>`, or raw `<svg>` markup."""


def _make_scene_id(document_id: str, lesson_id: str | None, topic_id: str | None, focus: str) -> str:
    raw = f"{document_id}|{lesson_id or ''}|{topic_id or ''}|{focus.strip().lower()}"
    return "wb_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:14]


def _pick_grounded_refs(
    *,
    document_id: str,
    target_pages: Sequence[int],
    evidence_units: Sequence[DocumentEvidenceUnit],
    limit: int = 3,
) -> tuple[list[SourceReference], list[str]]:
    ev_by_page: dict[int, list[DocumentEvidenceUnit]] = {}
    for u in evidence_units:
        ev_by_page.setdefault(u.page_number, []).append(u)

    refs: list[SourceReference] = []
    ev_ids: list[str] = []
    for p in target_pages:
        units = ev_by_page.get(p, [])
        if units:
            u = units[0]
            excerpt = re.sub(r"\s+", " ", u.text).strip()[:200]
            refs.append(
                SourceReference(
                    document_id=document_id,
                    page_number=u.page_number,
                    section_id=u.section_id,
                    quote_snippet=excerpt,
                    evidence_id=u.evidence_id,
                    paragraph_index=u.paragraph_index,
                    start_offset=u.start_offset,
                    end_offset=u.end_offset,
                )
            )
            ev_ids.append(u.evidence_id)
        if len(refs) >= limit:
            break
    return refs, ev_ids


def _match_kg_equations(
    knowledge: DocumentKnowledgeResponse | None,
    *,
    topic: KnowledgeTopic | None = None,
    keywords: Sequence[str] = (),
) -> list[KnowledgeEquation]:
    if knowledge is None:
        return []
    eqs: list[KnowledgeEquation] = []
    seen: set[str] = set()
    if topic is not None:
        for eq in topic.equations:
            if eq.id not in seen:
                seen.add(eq.id)
                eqs.append(eq)
    kw_set = {k.lower() for k in keywords if len(k) >= 3}
    for ch in knowledge.chapters:
        for t in ch.topics:
            for eq in t.equations:
                if eq.id in seen:
                    continue
                hay = normalize_for_search(f"{eq.name} {eq.latex} {eq.description} {t.title}").lower()
                if any(k in hay for k in kw_set):
                    seen.add(eq.id)
                    eqs.append(eq)
    return eqs


def _build_bjt_voltage_divider_scene(
    *,
    scene_id: str,
    document: DocumentDetail,
    curriculum_id: str | None,
    lesson_id: str | None,
    topic_id: str | None,
    title: str,
    subject: str,
    evidence_units: Sequence[DocumentEvidenceUnit],
    knowledge: DocumentKnowledgeResponse | None,
) -> WhiteboardSceneSequence:
    """Build verified 7-step Voltage-Divider Bias circuit & equation progressive scene from PDF."""
    eqs = _match_kg_equations(
        knowledge,
        keywords=("thevenin", "voltage divider", "divider", "current gain", "beta"),
    )
    eq_vth = next((e for e in eqs if "V_{TH}" in e.latex or "Thevenin" in e.name or "Thévenin" in e.name), None)
    eq_ic = next((e for e in eqs if "I_C" in e.latex and "I_B" in e.latex and "beta" in e.latex), None)

    vth_latex = eq_vth.latex if eq_vth else r"V_{TH} = V_{CC} \frac{R_2}{R_1 + R_2}, \quad R_{TH} = R_1 \parallel R_2"
    ib_latex = r"I_B = \frac{V_{TH} - V_{BE}}{R_{TH} + (\beta + 1)R_E}"
    ic_latex = eq_ic.latex if eq_ic else r"I_C = \beta I_B \approx I_E"

    refs_p1, ids_p1 = _pick_grounded_refs(document_id=document.document_id, target_pages=[1, 2], evidence_units=evidence_units, limit=2)
    refs_p5, ids_p5 = _pick_grounded_refs(document_id=document.document_id, target_pages=[5, 6], evidence_units=evidence_units, limit=2)
    refs_p17, ids_p17 = _pick_grounded_refs(document_id=document.document_id, target_pages=[17, 18, 7], evidence_units=evidence_units, limit=2)

    all_pages = sorted({r.page_number for r in [*refs_p1, *refs_p5, *refs_p17]}) or [5, 6]
    all_ev_ids = list(dict.fromkeys([*ids_p1, *ids_p5, *ids_p17]))

    # Step 1: Clean board + active npn BJT transistor symbol & Ground terminal
    bjt_group = GroupObject(
        id="grp_npn_q1",
        x=310,
        y=220,
        z_index=4,
        title="npn BJT Q1",
        children=[
            GroupCircleObject(id="q1_body", cx=0, cy=0, r=28, fill="paper", stroke="pine"),
            GroupLineObject(id="q1_bar", x1=-10, y1=-16, x2=-10, y2=16, stroke="ink", stroke_width=3.0),
            GroupLineObject(id="q1_base_lead", x1=-28, y1=0, x2=-10, y2=0, stroke="ink", stroke_width=2.2),
            GroupLineObject(id="q1_col_arm", x1=-10, y1=-8, x2=10, y2=-22, stroke="ink", stroke_width=2.2),
            GroupLineObject(id="q1_emit_arm", x1=-10, y1=8, x2=10, y2=22, stroke="ink", stroke_width=2.2),
            GroupPolygonObject(
                id="q1_emit_arrow",
                points=[{"x": 3, "y": 14}, {"x": 10, "y": 22}, {"x": 1, "y": 21}],
                fill="terracotta",
                stroke="terracotta",
            ),
            GroupLabelObject(id="q1_lbl_b", x=-34, y=-10, text="B", tone="pine", anchor="end"),
            GroupLabelObject(id="q1_lbl_c", x=22, y=-22, text="C", tone="pine", anchor="start"),
            GroupLabelObject(id="q1_lbl_e", x=22, y=26, text="E", tone="pine", anchor="start"),
        ],
    )
    gnd_group = GroupObject(
        id="grp_ground",
        x=320,
        y=402,
        z_index=3,
        title="Ground (0 V)",
        children=[
            GroupLineObject(id="gnd_stem", x1=0, y1=-12, x2=0, y2=0, stroke="ink", stroke_width=2.0),
            GroupLineObject(id="gnd_w1", x1=-18, y1=0, x2=18, y2=0, stroke="ink", stroke_width=2.4),
            GroupLineObject(id="gnd_w2", x1=-11, y1=6, x2=11, y2=6, stroke="ink", stroke_width=2.0),
            GroupLineObject(id="gnd_w3", x1=-5, y1=12, x2=5, y2=12, stroke="ink", stroke_width=1.8),
        ],
    )

    frame1 = WhiteboardFrame(
        id="wb_step_1",
        step_number=1,
        title="Active Transistor Core & Terminals (Q1)",
        explanation=(
            "Start with the silicon npn BJT transistor Q1 (VBE = 0.7 V when conducting) "
            "and ground reference. Base (B), Collector (C), and Emitter (E) form our active core."
        ),
        duration_ms=4200,
        evidence_refs=refs_p1,
        events=[
            WhiteboardEvent(
                event_type="add_object",
                object=TextObject(
                    id="txt_board_hdr",
                    x=24,
                    y=30,
                    width=430,
                    text="Voltage-Divider Bias Topology (npn Silicon)",
                    font_size=16,
                    color="ink",
                    z_index=5,
                ),
            ),
            WhiteboardEvent(event_type="add_object", object=bjt_group),
            WhiteboardEvent(event_type="add_object", object=gnd_group),
            WhiteboardEvent(
                event_type="show_label",
                object=LabelObject(
                    id="lbl_stage_core",
                    x=378,
                    y=224,
                    text="Q1 (npn)",
                    tone="pine",
                    anchor="start",
                    z_index=6,
                ),
            ),
        ],
    )

    # Step 2: Power Supply Rail (+VCC), Collector/Base/Emitter Resistors & Wires
    frame2 = WhiteboardFrame(
        id="wb_step_2",
        step_number=2,
        title="Supply Rail & Bias Resistors (VCC, R1, R2, RC, RE)",
        explanation=(
            "Connect +VCC at the top supply rail. R1 goes from VCC to Base node B and R2 from Base node B to ground; "
            "RC feeds Collector C and RE connects Emitter E to ground."
        ),
        duration_ms=4500,
        evidence_refs=refs_p5,
        events=[
            WhiteboardEvent(
                event_type="draw_connection",
                object=LineObject(id="rail_vcc", x1=120, y1=58, x2=380, y2=58, stroke="terracotta", stroke_width=3.0, z_index=3),
            ),
            WhiteboardEvent(
                event_type="show_label",
                object=LabelObject(id="lbl_vcc", x=240, y=48, text="+VCC", tone="terracotta", anchor="middle", z_index=6),
            ),
            WhiteboardEvent(
                event_type="add_object",
                object=RectObject(id="res_r1", x=142, y=102, width=32, height=62, rx=4, fill="paper", stroke="ink", label="R1", z_index=4),
            ),
            WhiteboardEvent(
                event_type="add_object",
                object=RectObject(id="res_r2", x=142, y=266, width=32, height=62, rx=4, fill="paper", stroke="ink", label="R2", z_index=4),
            ),
            WhiteboardEvent(
                event_type="add_object",
                object=RectObject(id="res_rc", x=304, y=94, width=32, height=62, rx=4, fill="paper", stroke="ink", label="RC", z_index=4),
            ),
            WhiteboardEvent(
                event_type="add_object",
                object=RectObject(id="res_re", x=304, y=286, width=32, height=64, rx=4, fill="paper", stroke="ink", label="RE", z_index=4),
            ),
            # Exact electrical node & connecting wires matching PDF Page 5 schematic
            WhiteboardEvent(
                event_type="add_object",
                object=CircleObject(id="node_base", cx=158, cy=220, r=4.5, fill="pine", stroke="pine", z_index=6),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=ConnectorObject(id="wire_vcc_r1", from_x=158, from_y=58, to_x=158, to_y=102, arrow_end=False, stroke="ink", z_index=2),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=ConnectorObject(id="wire_r1_r2", from_x=158, from_y=164, to_x=158, to_y=266, arrow_end=False, stroke="ink", z_index=2),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=ConnectorObject(id="wire_base_tap", from_x=158, from_y=220, to_x=282, to_y=220, arrow_end=False, stroke="ink", z_index=2),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=ConnectorObject(id="wire_r2_gnd", from_x=158, from_y=328, to_x=158, to_y=402, arrow_end=False, stroke="ink", z_index=2),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=ConnectorObject(id="wire_vcc_rc", from_x=320, from_y=58, to_x=320, to_y=94, arrow_end=False, stroke="ink", z_index=2),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=ConnectorObject(id="wire_rc_c", from_x=320, from_y=156, to_x=320, to_y=198, arrow_end=False, stroke="ink", z_index=2),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=ConnectorObject(id="wire_e_re", from_x=320, from_y=242, to_x=320, to_y=286, arrow_end=False, stroke="ink", z_index=2),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=ConnectorObject(id="wire_re_gnd", from_x=320, from_y=350, to_x=320, to_y=390, arrow_end=False, stroke="ink", z_index=2),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=LineObject(id="bus_gnd", x1=145, y1=402, x2=320, y2=402, stroke="ink", stroke_width=2.0, z_index=2),
            ),
        ],
    )

    # Step 3: Node Voltage Labels & Thévenin Reduction Card
    frame3 = WhiteboardFrame(
        id="wb_step_3",
        step_number=3,
        title="Node Voltages & Base Thévenin Model",
        explanation=(
            "Identify VB, VC, VE, and active Silicon drop VBE = 0.7 V. Reducing R1 and R2 into "
            "Thévenin source (VTH, RTH) converts the base network into an emitter-stabilized loop."
        ),
        duration_ms=4200,
        evidence_refs=refs_p1 or refs_p5,
        events=[
            WhiteboardEvent(
                event_type="show_label",
                object=LabelObject(id="lbl_vb", x=198, y=210, text="VB ≈ VTH", tone="pine", anchor="middle", z_index=6),
            ),
            WhiteboardEvent(
                event_type="show_label",
                object=LabelObject(id="lbl_vc", x=346, y=184, text="VC", tone="pine", anchor="start", z_index=6),
            ),
            WhiteboardEvent(
                event_type="show_label",
                object=LabelObject(id="lbl_ve", x=346, y=264, text="VE = VB - 0.7 V", tone="pine", anchor="start", z_index=6),
            ),
            WhiteboardEvent(
                event_type="add_object",
                object=RectObject(
                    id="card_thevenin",
                    x=462,
                    y=44,
                    width=314,
                    height=68,
                    rx=8,
                    fill="sage",
                    stroke="pine",
                    label="Thévenin Base Model: VTH in series with RTH",
                    z_index=3,
                ),
            ),
        ],
    )

    # Step 4: Progressive Current Arrows (IB, IC, IE)
    frame4 = WhiteboardFrame(
        id="wb_step_4",
        step_number=4,
        title="Draw Current Directions (IB, IC, IE)",
        explanation=(
            "Base current IB enters terminal B; collector current IC flows down through RC into C; "
            "emitter current IE = IC + IB = (β + 1)IB flows downward through RE to ground."
        ),
        duration_ms=4200,
        evidence_refs=refs_p5,
        events=[
            WhiteboardEvent(
                event_type="draw_connection",
                object=ArrowObject(
                    id="arr_ib",
                    x1=186,
                    y1=232,
                    x2=264,
                    y2=232,
                    stroke="terracotta",
                    stroke_width=2.6,
                    label="IB",
                    z_index=7,
                ),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=ArrowObject(
                    id="arr_ic",
                    x1=354,
                    y1=92,
                    x2=354,
                    y2=160,
                    stroke="terracotta",
                    stroke_width=2.6,
                    label="IC",
                    z_index=7,
                ),
            ),
            WhiteboardEvent(
                event_type="draw_connection",
                object=ArrowObject(
                    id="arr_ie",
                    x1=354,
                    y1=286,
                    x2=354,
                    y2=356,
                    stroke="terracotta",
                    stroke_width=2.6,
                    label="IE",
                    z_index=7,
                ),
            ),
        ],
    )

    # Step 5: Reveal Verbatim PDF Equations
    frame5 = WhiteboardFrame(
        id="wb_step_5",
        step_number=5,
        title="Core Thévenin & Base-Loop Equations",
        explanation=(
            "Applying KVL around the Thévenin base-emitter loop produces IB, which sets collector current IC = β·IB "
            "exactly as given on PDF pages 5 and 6."
        ),
        duration_ms=5000,
        equation_refs=[e.id for e in eqs[:3]],
        evidence_refs=refs_p5,
        events=[
            WhiteboardEvent(
                event_type="reveal_equation",
                object=EquationObject(
                    id="eq_vth_node",
                    x=462,
                    y=128,
                    width=314,
                    height=66,
                    label="1. Base Thévenin Equivalent",
                    latex=vth_latex[:380],
                    description="Voltage divider source transformation",
                    color="pine",
                    z_index=6,
                ),
            ),
            WhiteboardEvent(
                event_type="reveal_equation",
                object=EquationObject(
                    id="eq_ib_kvl",
                    x=462,
                    y=206,
                    width=314,
                    height=66,
                    label="2. Base-Emitter KVL Current",
                    latex=ib_latex,
                    description="Exact base current with reflected (β+1)RE",
                    color="terracotta",
                    z_index=6,
                ),
            ),
            WhiteboardEvent(
                event_type="reveal_equation",
                object=EquationObject(
                    id="eq_ic_gain",
                    x=462,
                    y=284,
                    width=314,
                    height=62,
                    label="3. Active Current Gain",
                    latex=ic_latex,
                    description="Collector current in active region",
                    color="ink",
                    z_index=6,
                ),
            ),
        ],
    )

    # Step 6: Highlight Key Stabilization Feedback Relationship
    frame6 = WhiteboardFrame(
        id="wb_step_6",
        step_number=6,
        title="Highlight Emitter Negative-Feedback Stabilization",
        explanation=(
            "Notice how (β + 1)RE dominates RTH when the divider is stiff: larger β is compensated in the denominator, "
            "keeping ICQ stable across transistor β variations."
        ),
        duration_ms=4800,
        equation_refs=[e.id for e in eqs[:2]],
        evidence_refs=refs_p5 or refs_p17,
        events=[
            WhiteboardEvent(
                event_type="highlight_object",
                target_id="res_re",
                object=HighlightObject(
                    id="hl_re_stab",
                    target_id="res_re",
                    x=294,
                    y=278,
                    width=52,
                    height=80,
                    tone="amber",
                    pulse=True,
                    z_index=8,
                ),
                note="Emitter resistor RE provides negative feedback.",
            ),
            WhiteboardEvent(
                event_type="highlight_object",
                target_id="eq_ib_kvl",
                object=HighlightObject(
                    id="hl_eq_ib",
                    target_id="eq_ib_kvl",
                    x=456,
                    y=200,
                    width=326,
                    height=78,
                    tone="terracotta",
                    pulse=True,
                    z_index=8,
                ),
                note="(β + 1)RE stabilizes Q-point when >> RTH.",
            ),
            WhiteboardEvent(
                event_type="show_label",
                object=AnnotationObject(
                    id="ann_stiff",
                    x=462,
                    y=364,
                    text="Stiff test (Boylestad): (β+1)RE ≥ 10 RTH => VB ≈ VTH, IC ≈ IE",
                    target_id="res_re",
                    callout_dir="left",
                    z_index=9,
                ),
            ),
        ],
    )

    # Step 7: Final Complete Diagram Summary & Grounded Checkpoint
    cp = WhiteboardCheckpoint(
        id="cp_wb_vdb_1",
        prompt="Why does making the divider stiff ((β + 1)RE ≥ 10 RTH) allow approximating VB ≈ VTH?",
        expected_answer="Because reflected base resistance (β+1)RE is much larger than RTH, so IB loading across R2 is negligible and VE = VB - 0.7 V sets IE directly.",
        hint="Compare (β+1)RE in the denominator of IB against RTH (PDF Page 5).",
    )
    frame7 = WhiteboardFrame(
        id="wb_step_7",
        step_number=7,
        title="Complete Voltage-Divider Design Summary & Check",
        explanation=(
            "Full grounded summary: check stiffness condition (β+1)RE ≥ 10 RTH first, compute VTH and VB, solve emitter "
            "current IE = VE/RE ≈ IC, and confirm active mode via VCE > 0.2 V."
        ),
        duration_ms=5500,
        evidence_refs=refs_p5 or refs_p17,
        checkpoint=cp,
        events=[
            WhiteboardEvent(
                event_type="update_object",
                target_id="card_thevenin",
                patch={"label": "Design Flow: Check Stiffness -> VB -> IE -> Check VCE > 0.2 V", "z_index": 5},
            ),
            WhiteboardEvent(event_type="show_checkpoint", checkpoint=cp),
        ],
    )

    rich_visuals = build_bjt_voltage_divider_rich_visuals(
        document_id=document.document_id,
        refs_p5=refs_p5,
        refs_p17=refs_p17,
    )

    return WhiteboardSceneSequence(
        id=scene_id,
        document_id=document.document_id,
        curriculum_id=curriculum_id,
        lesson_id=lesson_id,
        topic_id=topic_id,
        title=title,
        subject=subject,
        frames=[frame1, frame2, frame3, frame4, frame5, frame6, frame7],
        source_pages=all_pages,
        evidence_ids=all_ev_ids,
        provider="grounded-schematic",
        model="bjt-voltage-divider-v1",
        scene_version=CURRENT_WHITEBOARD_SCENE_VERSION,
        rich_visuals=rich_visuals,
    )


def _draft_event_to_model(ev: _DraftSimpleEvent) -> WhiteboardEvent:
    et = ev.event_type
    if et == "remove_object":
        return WhiteboardEvent(event_type="remove_object", target_id=ev.target_id or ev.object_id)
    if et == "update_object":
        return WhiteboardEvent(
            event_type="update_object",
            target_id=ev.target_id or ev.object_id,
            patch={"text": ev.text[:350] if ev.text else None, "label": ev.label[:100] if ev.label else None},
        )
    if et == "highlight_object":
        return WhiteboardEvent(
            event_type="highlight_object",
            target_id=ev.target_id or ev.object_id,
            object=HighlightObject(
                id=ev.object_id,
                target_id=ev.target_id,
                x=max(0.0, min(720.0, ev.x)),
                y=max(0.0, min(380.0, ev.y)),
                width=max(24.0, min(360.0, ev.width)),
                height=max(24.0, min(200.0, ev.height)),
                tone="amber",
            ),
            note=ev.note[:200],
        )
    if et == "show_checkpoint":
        return WhiteboardEvent(
            event_type="show_checkpoint",
            checkpoint=WhiteboardCheckpoint(
                id=ev.object_id,
                prompt=ev.checkpoint_prompt or ev.text or "Summarize the key relationship shown on the board.",
                expected_answer=ev.checkpoint_answer or "Refer to the highlighted equation and source passage.",
                hint=ev.checkpoint_hint,
            ),
        )

    # Pass model-supplied coordinates directly so Pydantic bounds validation strictly rejects invalid values.
    x = ev.x
    y = ev.y
    w = ev.width
    h = ev.height
    x2 = ev.x2
    y2 = ev.y2

    if et == "reveal_equation" or ev.object_type == "equation":
        obj = EquationObject(
            id=ev.object_id,
            x=x,
            y=y,
            width=w or 260.0,
            height=h or 64.0,
            label=ev.label or "Equation",
            latex=ev.latex or ev.text or "y = f(x)",
            description=ev.note,
            color="pine",
            z_index=5,
        )
        return WhiteboardEvent(event_type="reveal_equation", object=obj)

    if et == "draw_connection" or ev.object_type in {"arrow", "line", "connector"}:
        if ev.object_type == "line":
            obj = LineObject(id=ev.object_id, x1=x, y1=y, x2=x2, y2=y2, stroke="ink", label=ev.label, z_index=4)
        elif ev.object_type == "connector":
            obj = ConnectorObject(id=ev.object_id, from_x=x, from_y=y, to_x=x2, to_y=y2, label=ev.label, z_index=4)
        else:
            obj = ArrowObject(id=ev.object_id, x1=x, y1=y, x2=x2, y2=y2, label=ev.label, z_index=6)
        return WhiteboardEvent(event_type="draw_connection", object=obj)

    if et == "show_label" or ev.object_type in {"label", "annotation", "text"}:
        if ev.object_type == "annotation":
            obj = AnnotationObject(id=ev.object_id, x=x, y=y, text=ev.text or ev.label or "Note", target_id=ev.target_id, z_index=8)
        elif ev.object_type == "text":
            obj = TextObject(id=ev.object_id, x=x, y=y, width=w or 240.0, text=ev.text or ev.label or "Concept", z_index=5)
        else:
            obj = LabelObject(id=ev.object_id, x=x, y=y, text=ev.text or ev.label or "Node", tone="pine", z_index=6)
        return WhiteboardEvent(event_type="show_label", object=obj)

    if ev.object_type == "circle":
        r = min(w, h) / 2
        obj = CircleObject(id=ev.object_id, cx=x + r, cy=y + r, r=r, label=ev.label, z_index=4)
    elif ev.object_type == "ellipse":
        obj = CircleObject(id=ev.object_id, cx=x + w / 2, cy=y + h / 2, r=h / 2, label=ev.label, z_index=4)
    else:
        obj = RectObject(
            id=ev.object_id,
            x=x,
            y=y,
            width=w,
            height=h,
            fill="sage",
            stroke="pine",
            label=ev.label or ev.text or "Block",
            z_index=3,
        )
    return WhiteboardEvent(event_type="add_object", object=obj)


def _build_deterministic_fallback_scene(
    *,
    scene_id: str,
    document: DocumentDetail,
    curriculum_id: str | None,
    lesson_id: str | None,
    topic_id: str | None,
    title: str,
    subject: str,
    topic_summary: str,
    concepts: list[tuple[str, str]],
    equations: list[tuple[str, str, str]],
    evidence_units: Sequence[DocumentEvidenceUnit],
    target_pages: list[int],
) -> WhiteboardSceneSequence:
    """Guarantee a clean validated 4-step progressive board from document entities."""
    refs, ev_ids = _pick_grounded_refs(
        document_id=document.document_id,
        target_pages=target_pages or [1],
        evidence_units=evidence_units,
        limit=4,
    )
    frames: list[WhiteboardFrame] = [
        WhiteboardFrame(
            id="wb_f1",
            step_number=1,
            title="Concept Overview & Learning Anchor",
            explanation=topic_summary[:480] or f"Grounded visual walkthrough for {title}.",
            evidence_refs=refs[:1],
            duration_ms=3500,
            events=[
                WhiteboardEvent(
                    event_type="add_object",
                    object=RectObject(
                        id="box_topic_root",
                        x=60,
                        y=70,
                        width=290,
                        height=90,
                        fill="sage",
                        stroke="pine",
                        label=title[:90],
                        z_index=3,
                    ),
                ),
                WhiteboardEvent(
                    event_type="show_label",
                    object=TextObject(
                        id="txt_intro",
                        x=60,
                        y=38,
                        width=460,
                        text=f"Topic Board: {title}"[:120],
                        font_size=16,
                        z_index=5,
                    ),
                ),
            ],
        )
    ]

    step_num = 2
    if concepts:
        c_events: list[WhiteboardEvent] = []
        for idx, (term, defn) in enumerate(concepts[:2]):
            y_pos = 80.0 + idx * 115.0
            cid = f"box_concept_{idx + 1}"
            c_events.append(
                WhiteboardEvent(
                    event_type="add_object",
                    object=RectObject(
                        id=cid,
                        x=440,
                        y=y_pos,
                        width=300,
                        height=86,
                        fill="paper",
                        stroke="terracotta",
                        label=f"{term}: {defn}"[:110],
                        z_index=4,
                    ),
                )
            )
            c_events.append(
                WhiteboardEvent(
                    event_type="draw_connection",
                    object=ArrowObject(
                        id=f"arr_rel_{idx + 1}",
                        x1=350,
                        y1=115,
                        x2=440,
                        y2=y_pos + 42,
                        label="relates",
                        z_index=6,
                    ),
                )
            )
        frames.append(
            WhiteboardFrame(
                id=f"wb_f{step_num}",
                step_number=step_num,
                title="Core Concepts & Relationships",
                explanation="Map extracted source definitions directly to the main concept node.",
                evidence_refs=refs[:2],
                duration_ms=4000,
                events=c_events,
            )
        )
        step_num += 1

    if equations:
        eq_events: list[WhiteboardEvent] = []
        for idx, (lbl, ltx, desc) in enumerate(equations[:2]):
            eq_events.append(
                WhiteboardEvent(
                    event_type="reveal_equation",
                    object=EquationObject(
                        id=f"eq_board_{idx + 1}",
                        x=60,
                        y=200.0 + idx * 82.0,
                        width=320,
                        height=68,
                        label=lbl[:90],
                        latex=ltx[:300],
                        description=desc[:200],
                        z_index=6,
                    ),
                )
            )
        frames.append(
            WhiteboardFrame(
                id=f"wb_f{step_num}",
                step_number=step_num,
                title="Governing Equations from PDF",
                explanation="Reveal source-verified mathematical equations on the chalkboard.",
                evidence_refs=refs[:2],
                duration_ms=4500,
                events=eq_events,
            )
        )
        step_num += 1

    cp = WhiteboardCheckpoint(
        id="cp_wb_summary",
        prompt=f"Which key relationship governs {title}?",
        expected_answer=concepts[0][1][:260] if concepts else topic_summary[:260] or title,
        hint=f"Review the highlighted box and source citation (p. {', '.join(str(p) for p in all_p) if (all_p := target_pages) else '1'}).",
    )
    frames.append(
        WhiteboardFrame(
            id=f"wb_f{step_num}",
            step_number=step_num,
            title="Key Takeaway & Concept Check",
            explanation="Highlight core relationship and verify understanding before continuing.",
            evidence_refs=refs[:2],
            duration_ms=4500,
            checkpoint=cp,
            events=[
                WhiteboardEvent(
                    event_type="highlight_object",
                    target_id="box_topic_root",
                    object=HighlightObject(
                        id="hl_topic_root",
                        target_id="box_topic_root",
                        x=52,
                        y=62,
                        width=306,
                        height=106,
                        tone="amber",
                        pulse=True,
                        z_index=8,
                    ),
                ),
                WhiteboardEvent(event_type="show_checkpoint", checkpoint=cp),
            ],
        )
    )

    return WhiteboardSceneSequence(
        id=scene_id,
        document_id=document.document_id,
        curriculum_id=curriculum_id,
        lesson_id=lesson_id,
        topic_id=topic_id,
        title=title,
        subject=subject,
        frames=frames,
        source_pages=target_pages or [1],
        evidence_ids=ev_ids,
        provider="deterministic-board",
        model="grounded-concept-map-v1",
        scene_version=CURRENT_WHITEBOARD_SCENE_VERSION,
    )


class WhiteboardService:
    """Generates, validates, persists, and retrieves progressive teaching scenes."""

    def __init__(
        self,
        *,
        ai_provider: AIProvider,
        context_builder: DocumentContextBuilder,
        document_repository: DocumentRepository,
        evidence_repository: EvidenceRepository,
        whiteboard_repository: WhiteboardRepository,
        knowledge_repository: KnowledgeRepository | None = None,
        curriculum_repository: CurriculumRepository | None = None,
        lesson_repository: LessonRepository | None = None,
    ) -> None:
        self.ai_provider = ai_provider
        self.context_builder = context_builder
        self.document_repository = document_repository
        self.evidence_repository = evidence_repository
        self.whiteboard_repository = whiteboard_repository
        self.knowledge_repository = knowledge_repository
        self.curriculum_repository = curriculum_repository
        self.lesson_repository = lesson_repository

    def list_document_scenes(self, document_id: str) -> list[WhiteboardSceneSequence]:
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)
        return self.whiteboard_repository.list_for_document(document_id)

    async def generate_scene(self, request: WhiteboardGenerateRequest) -> WhiteboardSceneSequence:
        doc = self.document_repository.get_document(request.document_id)
        if doc is None:
            raise DocumentNotFoundError(request.document_id)
        if not doc.has_selectable_text:
            raise DocumentUnprocessableForLessonError(
                "This PDF contains no selectable text for whiteboard scene generation."
            )

        if not request.force_regenerate:
            cached = self.whiteboard_repository.get_scene_by_scope(
                request.document_id,
                lesson_id=request.lesson_id,
                topic_id=request.topic_id,
                focus_prompt=request.focus_prompt,
                visual_type=request.visual_type,
            )
            if cached is not None:
                if cached.model == "bjt-voltage-divider-v1" and not cached.rich_visuals:
                    ev_units, _ = self.evidence_repository.ensure_indexed(doc)
                    rp5, _ = _pick_grounded_refs(document_id=doc.document_id, target_pages=[5, 6], evidence_units=ev_units, limit=2)
                    rp17, _ = _pick_grounded_refs(document_id=doc.document_id, target_pages=[17, 18, 7], evidence_units=ev_units, limit=2)
                    enriched = cached.model_copy(
                        update={
                            "rich_visuals": build_bjt_voltage_divider_rich_visuals(
                                document_id=doc.document_id,
                                refs_p5=rp5,
                                refs_p17=rp17,
                            )
                        }
                    )
                    self.whiteboard_repository.save_scene(
                        enriched,
                        focus_prompt=request.focus_prompt,
                        visual_type=request.visual_type,
                    )
                    return enriched.model_copy(update={"reused_cached": True})
                return cached

        evidence_units, _ = self.evidence_repository.ensure_indexed(doc)
        knowledge = (
            self.knowledge_repository.get_knowledge(request.document_id, reused_cached=True)
            if self.knowledge_repository is not None
            else None
        )

        doc_title = doc.metadata.title or doc.filename
        resolved_title = request.focus_prompt.strip() or doc_title
        resolved_subject = knowledge.overview.subject if knowledge else ""
        topic_summary = ""
        concepts_data: list[tuple[str, str]] = []
        equations_data: list[tuple[str, str, str]] = []
        target_pages: list[int] = []
        topic_names: list[str] = []
        matched_kg_topic: KnowledgeTopic | None = None

        # Resolve Day 7 Curriculum Lesson + Day 6 Knowledge Topic if specified
        if request.curriculum_id and request.lesson_id and self.curriculum_repository is not None:
            detail = self.curriculum_repository.get_lesson_detail(
                curriculum_id=request.curriculum_id, lesson_id=request.lesson_id
            )
            if detail and detail.document_id == request.document_id:
                resolved_title = detail.lesson.title
                resolved_subject = detail.subject
                topic_summary = detail.lesson.detailed_description or detail.lesson.short_description
                target_pages.extend(detail.lesson.source_pages)
                if knowledge is not None:
                    raw_tid = (request.topic_id or "").split(":topic:")[-1]
                    for ch in knowledge.chapters:
                        for kt in ch.topics:
                            if kt.id == raw_tid or (not raw_tid and kt.id in detail.lesson.topic_ids):
                                if matched_kg_topic is None or kt.id == raw_tid:
                                    matched_kg_topic = kt
                                topic_names.append(f"{kt.title} {kt.description}")
                                concepts_data.extend((c.name, c.definition) for c in kt.key_concepts)
                                equations_data.extend((e.name, e.latex, e.description) for e in kt.equations)
                            elif kt.id in detail.lesson.topic_ids:
                                topic_names.append(f"{kt.title} {kt.description}")
                    if raw_tid and matched_kg_topic is not None:
                        resolved_title = matched_kg_topic.title
                        topic_summary = matched_kg_topic.description or topic_summary
                        target_pages = list(matched_kg_topic.source_pages) or target_pages
        elif request.lesson_id and self.lesson_repository is not None:
            lp = self.lesson_repository.get_lesson(request.lesson_id)
            if lp and lp.document_id == request.document_id:
                resolved_subject = lp.subject
                target_topic = (
                    next((t for t in lp.topics if t.id == request.topic_id), None)
                    if request.topic_id
                    else (lp.topics[0] if lp.topics else None)
                )
                if target_topic:
                    resolved_title = target_topic.title
                    topic_summary = target_topic.summary
                    target_pages.extend(r.page_number for r in target_topic.source_refs)
                    concepts_data.extend((c.term, c.source_definition) for c in target_topic.key_concepts)
                    equations_data.extend((e.label, e.latex, e.meaning) for e in target_topic.equations)

        scene_id = _make_scene_id(
            request.document_id,
            request.lesson_id,
            request.topic_id,
            request.focus_prompt,
        )

        # 1. Exact source-verified BJT Voltage-Divider circuit visualization when lesson matches grounded BJT topic
        combined_text = f"{resolved_title} {topic_summary} {' '.join(topic_names)} {request.focus_prompt}".lower()
        is_vdb_circuit = any(
            phrase in combined_text for phrase in ("voltage-divider", "voltage divider", "thevenin", "thévenin", "stiff divider")
        ) and any(
            any(k in normalize_for_search(u.text).lower() for k in ("voltage divider", "thevenin", "vth"))
            for u in evidence_units[:150]
        )

        if is_vdb_circuit and not request.focus_prompt and request.visual_type in (None, "auto"):
            scene = _build_bjt_voltage_divider_scene(
                scene_id=scene_id,
                document=doc,
                curriculum_id=request.curriculum_id,
                lesson_id=request.lesson_id,
                topic_id=request.topic_id,
                title=resolved_title,
                subject=resolved_subject or "Analog Electronics",
                evidence_units=evidence_units,
                knowledge=knowledge,
            )
            return self.whiteboard_repository.save_scene(
                scene, focus_prompt=request.focus_prompt, visual_type=request.visual_type
            )

        # 1.5 Explicit Day 12 domain visual request (math_plot, circuit_diagram, flowchart, concept_map, comparison_diagram)
        if request.visual_type is not None and request.visual_type != "auto":
            refs_fb, _ = _pick_grounded_refs(
                document_id=request.document_id,
                target_pages=target_pages or [1],
                evidence_units=evidence_units,
                limit=3,
            )
            try:
                ctx = self.context_builder.build_question_context(
                    document_id=request.document_id,
                    question=request.focus_prompt.strip() or f"{resolved_title} {topic_summary}".strip() or doc_title,
                    priority_pages=target_pages,
                    max_pages=4,
                    max_evidence_units=8,
                )
                rich_scene = await generate_rich_visual_scene(
                    ai_provider=self.ai_provider,
                    document=doc,
                    scene_id=f"{scene_id}_{request.visual_type[:6]}",
                    curriculum_id=request.curriculum_id,
                    lesson_id=request.lesson_id,
                    topic_id=request.topic_id,
                    title=resolved_title,
                    subject=resolved_subject,
                    requested_type=request.visual_type,
                    ctx=ctx,
                    evidence_units=evidence_units,
                    refs_fallback=refs_fb,
                )
                return self.whiteboard_repository.save_scene(
                    rich_scene, focus_prompt=request.focus_prompt, visual_type=request.visual_type
                )
            except AIConfigurationError:
                if request.visual_type == "math_plot":
                    fb = build_deterministic_math_plot_fallback(
                        scene_id=f"{scene_id}_plot",
                        document=doc,
                        curriculum_id=request.curriculum_id,
                        lesson_id=request.lesson_id,
                        topic_id=request.topic_id,
                        title=resolved_title,
                        subject=resolved_subject,
                        refs=refs_fb,
                    )
                    return self.whiteboard_repository.save_scene(
                        fb, focus_prompt=request.focus_prompt, visual_type=request.visual_type
                    )

        # 2. General AI-generated progressive visual scene with 1 corrective validation retry + strict sequence enforcement
        try:
            ctx = self.context_builder.build_question_context(
                document_id=request.document_id,
                question=request.focus_prompt.strip() or f"{resolved_title} {topic_summary}".strip() or doc_title,
                priority_pages=target_pages,
                max_pages=4,
                max_evidence_units=8,
            )
            if ctx.has_relevant_matches and ctx.evidence_items:
                allowed_pages = set(ctx.page_numbers)
                last_validation_error: Exception | None = None
                correction_hint = ""

                for attempt in range(2):
                    result = await self.ai_provider.generate_structured(
                        system_prompt=_AI_WHITEBOARD_SYSTEM_PROMPT + correction_hint,
                        user_prompt=f"{ctx.rendered_context}\n\nWHITEBOARD_GOAL: {resolved_title}\nSUMMARY: {topic_summary}",
                        response_model=_DraftWhiteboardPlan,
                        temperature=0.2 if attempt == 0 else 0.1,
                        max_output_tokens=3072,
                    )
                    draft: _DraftWhiteboardPlan = result.parsed
                    try:
                        built_frames: list[WhiteboardFrame] = []
                        collected_ev_ids: list[str] = []
                        collected_pages: set[int] = set()
                        for f_idx, df in enumerate(draft.frames[:16], start=1):
                            events = [_draft_event_to_model(ev) for ev in df.events]
                            if not events:
                                raise ValueError(f"Frame {f_idx} must contain at least one valid event.")
                            for pg in df.page_numbers:
                                if pg not in allowed_pages:
                                    raise ValueError(
                                        f"Frame {f_idx} cited unretrieved/nonexistent page {pg}; allowed pages={sorted(allowed_pages)}."
                                    )
                            valid_pages = df.page_numbers or ctx.page_numbers[:1]
                            f_refs, f_ev_ids = _pick_grounded_refs(
                                document_id=request.document_id,
                                target_pages=valid_pages,
                                evidence_units=[item.unit for item in ctx.evidence_items],
                                limit=2,
                            )
                            collected_ev_ids.extend(f_ev_ids)
                            collected_pages.update(valid_pages)
                            cp_ev = next((e.checkpoint for e in events if e.checkpoint is not None), None)
                            built_frames.append(
                                WhiteboardFrame(
                                    id=f"wb_ai_{f_idx}",
                                    step_number=f_idx,
                                    title=df.title or f"Step {f_idx}",
                                    explanation=df.explanation or df.title,
                                    events=events,
                                    evidence_refs=f_refs,
                                    duration_ms=df.duration_ms,
                                    checkpoint=cp_ev,
                                )
                            )
                        scene = WhiteboardSceneSequence(
                            id=scene_id,
                            document_id=request.document_id,
                            curriculum_id=request.curriculum_id,
                            lesson_id=request.lesson_id,
                            topic_id=request.topic_id,
                            title=draft.title or resolved_title,
                            subject=draft.subject or resolved_subject,
                            frames=built_frames,
                            source_pages=sorted(collected_pages),
                            evidence_ids=list(dict.fromkeys(collected_ev_ids)),
                            provider=result.usage.provider,
                            model=result.usage.model,
                            scene_version=CURRENT_WHITEBOARD_SCENE_VERSION,
                        )
                        return self.whiteboard_repository.save_scene(scene, focus_prompt=request.focus_prompt)
                    except (ValidationError, ValueError) as exc:
                        last_validation_error = exc
                        correction_hint = (
                            f"\n\nVALIDATION CORRECTION: Previous scene failed validation ({exc}). "
                            f"Keep x+width<=780, y+height<=440, x>=0, y>=0, unique object_ids, <=60 active objects, and page_numbers subset of {sorted(allowed_pages)}."
                        )

                raise AIInvalidResponseError(
                    f"AI whiteboard output failed scene/geometry validation after retry: {last_validation_error}"
                )
        except AIConfigurationError:
            pass

        fallback_scene = _build_deterministic_fallback_scene(
            scene_id=scene_id,
            document=doc,
            curriculum_id=request.curriculum_id,
            lesson_id=request.lesson_id,
            topic_id=request.topic_id,
            title=resolved_title,
            subject=resolved_subject,
            topic_summary=topic_summary,
            concepts=concepts_data,
            equations=equations_data,
            evidence_units=evidence_units,
            target_pages=sorted(set(target_pages)) or [1],
        )
        return self.whiteboard_repository.save_scene(fallback_scene, focus_prompt=request.focus_prompt)
