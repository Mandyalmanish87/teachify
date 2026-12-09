"""Pydantic schemas and strict geometry/safety/event-sequence validators for Day 10 Interactive Whiteboard."""

import re
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, model_validator

from app.models.lesson import SourceReference, assert_safe_latex, assert_safe_text
from app.models.visuals import VisualComponentSpec, VisualComponentType

CURRENT_WHITEBOARD_SCENE_VERSION = "1.0"

COORD_MIN = 0.0
COORD_MAX_X = 800.0
COORD_MAX_Y = 460.0
MAX_FRAMES_PER_SCENE = 16
MAX_OBJECTS_PER_SCENE = 60
MAX_EVENTS_PER_FRAME = 30
MAX_TEXT_LENGTH = 400
MAX_GROUP_CHILDREN = 12

_SAFE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_:-]{1,63}$")
_SAFE_COLOR_RE = re.compile(
    r"^(?:#[0-9A-Fa-f]{3}|#[0-9A-Fa-f]{6}|#[0-9A-Fa-f]{8}|none|transparent|ink|pine|terracotta|amber|sage|paper)$"
)
_UNTRUSTED_SVG_HTML_RE = re.compile(
    r"<\s*/?\s*(?:svg|path|foreignObject|script|iframe|object|embed|style|img|html|body|div)\b|javascript\s*:|on[a-z]+\s*=",
    re.IGNORECASE,
)


def assert_safe_whiteboard_text(value: str, field_name: str) -> str:
    """Reject arbitrary HTML, script handlers, or raw untrusted SVG markup inside board fields."""
    assert_safe_text(value, field_name)
    if _UNTRUSTED_SVG_HTML_RE.search(value):
        raise ValueError(f"Field '{field_name}' contains disallowed HTML or SVG markup.")
    if len(value) > MAX_TEXT_LENGTH:
        raise ValueError(f"Field '{field_name}' exceeds maximum length ({MAX_TEXT_LENGTH}).")
    return value


def assert_valid_object_id(value: str, field_name: str) -> str:
    if not _SAFE_ID_RE.fullmatch(value):
        raise ValueError(
            f"Field '{field_name}' has invalid object ID '{value}'; use 2-64 alphanumeric/_:- characters starting with a letter."
        )
    return value


def assert_safe_color(value: str | None, field_name: str) -> str | None:
    if value is None:
        return None
    if not _SAFE_COLOR_RE.fullmatch(value.strip()):
        raise ValueError(f"Field '{field_name}' uses unsupported color '{value}'.")
    return value.strip()


def assert_coord_x(val: float, field_name: str) -> float:
    if val < COORD_MIN or val > COORD_MAX_X:
        raise ValueError(
            f"Coordinate '{field_name}' ({val}) must be within [{COORD_MIN}, {COORD_MAX_X}]."
        )
    return val


def assert_coord_y(val: float, field_name: str) -> float:
    if val < COORD_MIN or val > COORD_MAX_Y:
        raise ValueError(
            f"Coordinate '{field_name}' ({val}) must be within [{COORD_MIN}, {COORD_MAX_Y}]."
        )
    return val


class Point2D(BaseModel):
    x: float
    y: float

    @model_validator(mode="after")
    def validate_bounds(self) -> "Point2D":
        assert_coord_x(self.x, "point.x")
        assert_coord_y(self.y, "point.y")
        return self


class _BaseWhiteboardObject(BaseModel):
    id: str
    z_index: int = Field(default=1, ge=-10, le=100)
    opacity: float = Field(default=1.0, ge=0.05, le=1.0)
    visible: bool = True

    @model_validator(mode="after")
    def validate_id(self) -> "_BaseWhiteboardObject":
        assert_valid_object_id(self.id, "object.id")
        return self


class TextObject(_BaseWhiteboardObject):
    type: Literal["text"] = "text"
    x: float
    y: float
    width: float = Field(default=260.0, ge=20.0, le=COORD_MAX_X)
    text: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    font_size: int = Field(default=14, ge=9, le=32)
    align: Literal["start", "middle", "end"] = "start"
    color: str = "ink"

    @model_validator(mode="after")
    def validate_fields(self) -> "TextObject":
        assert_coord_x(self.x, "text.x")
        assert_coord_y(self.y, "text.y")
        assert_safe_whiteboard_text(self.text, "text.text")
        assert_safe_color(self.color, "text.color")
        return self


class EquationObject(_BaseWhiteboardObject):
    type: Literal["equation"] = "equation"
    x: float
    y: float
    width: float = Field(default=260.0, ge=60.0, le=760.0)
    height: float = Field(default=62.0, ge=36.0, le=220.0)
    label: str = Field(default="", max_length=120)
    latex: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    description: str = Field(default="", max_length=MAX_TEXT_LENGTH)
    color: str = "pine"

    @model_validator(mode="after")
    def validate_fields(self) -> "EquationObject":
        assert_coord_x(self.x, "equation.x")
        assert_coord_y(self.y, "equation.y")
        assert_safe_whiteboard_text(self.label, "equation.label")
        assert_safe_latex(self.latex, "equation.latex", max_length=MAX_TEXT_LENGTH)
        assert_safe_whiteboard_text(self.description, "equation.description")
        assert_safe_color(self.color, "equation.color")
        return self


class LineObject(_BaseWhiteboardObject):
    type: Literal["line"] = "line"
    x1: float
    y1: float
    x2: float
    y2: float
    stroke: str = "ink"
    stroke_width: float = Field(default=2.0, ge=0.5, le=10.0)
    dashed: bool = False
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_fields(self) -> "LineObject":
        assert_coord_x(self.x1, "line.x1")
        assert_coord_y(self.y1, "line.y1")
        assert_coord_x(self.x2, "line.x2")
        assert_coord_y(self.y2, "line.y2")
        assert_safe_color(self.stroke, "line.stroke")
        assert_safe_whiteboard_text(self.label, "line.label")
        return self


class ArrowObject(_BaseWhiteboardObject):
    type: Literal["arrow"] = "arrow"
    x1: float
    y1: float
    x2: float
    y2: float
    stroke: str = "terracotta"
    stroke_width: float = Field(default=2.4, ge=0.5, le=10.0)
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_fields(self) -> "ArrowObject":
        assert_coord_x(self.x1, "arrow.x1")
        assert_coord_y(self.y1, "arrow.y1")
        assert_coord_x(self.x2, "arrow.x2")
        assert_coord_y(self.y2, "arrow.y2")
        assert_safe_color(self.stroke, "arrow.stroke")
        assert_safe_whiteboard_text(self.label, "arrow.label")
        return self


class RectObject(_BaseWhiteboardObject):
    type: Literal["rect"] = "rect"
    x: float
    y: float
    width: float = Field(ge=4.0, le=COORD_MAX_X)
    height: float = Field(ge=4.0, le=COORD_MAX_Y)
    rx: float = Field(default=8.0, ge=0.0, le=60.0)
    fill: str = "paper"
    stroke: str = "ink"
    label: str = Field(default="", max_length=120)

    @model_validator(mode="after")
    def validate_fields(self) -> "RectObject":
        assert_coord_x(self.x, "rect.x")
        assert_coord_y(self.y, "rect.y")
        assert_coord_x(self.x + self.width, "rect.x+width")
        assert_coord_y(self.y + self.height, "rect.y+height")
        assert_safe_color(self.fill, "rect.fill")
        assert_safe_color(self.stroke, "rect.stroke")
        assert_safe_whiteboard_text(self.label, "rect.label")
        return self


class CircleObject(_BaseWhiteboardObject):
    type: Literal["circle"] = "circle"
    cx: float
    cy: float
    r: float = Field(ge=2.0, le=220.0)
    fill: str = "paper"
    stroke: str = "pine"
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_fields(self) -> "CircleObject":
        assert_coord_x(self.cx, "circle.cx")
        assert_coord_y(self.cy, "circle.cy")
        assert_safe_color(self.fill, "circle.fill")
        assert_safe_color(self.stroke, "circle.stroke")
        assert_safe_whiteboard_text(self.label, "circle.label")
        return self


class EllipseObject(_BaseWhiteboardObject):
    type: Literal["ellipse"] = "ellipse"
    cx: float
    cy: float
    rx: float = Field(ge=4.0, le=380.0)
    ry: float = Field(ge=4.0, le=220.0)
    fill: str = "sage"
    stroke: str = "pine"
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_fields(self) -> "EllipseObject":
        assert_coord_x(self.cx, "ellipse.cx")
        assert_coord_y(self.cy, "ellipse.cy")
        assert_safe_color(self.fill, "ellipse.fill")
        assert_safe_color(self.stroke, "ellipse.stroke")
        assert_safe_whiteboard_text(self.label, "ellipse.label")
        return self


class PolygonObject(_BaseWhiteboardObject):
    type: Literal["polygon"] = "polygon"
    points: list[Point2D] = Field(min_length=3, max_length=12)
    fill: str = "sage"
    stroke: str = "pine"
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_fields(self) -> "PolygonObject":
        assert_safe_color(self.fill, "polygon.fill")
        assert_safe_color(self.stroke, "polygon.stroke")
        assert_safe_whiteboard_text(self.label, "polygon.label")
        return self


class ConnectorObject(_BaseWhiteboardObject):
    type: Literal["connector"] = "connector"
    from_x: float
    from_y: float
    to_x: float
    to_y: float
    from_id: str | None = None
    to_id: str | None = None
    curve: float = Field(default=0.0, ge=-160.0, le=160.0)
    arrow_end: bool = True
    stroke: str = "pine"
    stroke_width: float = Field(default=2.0, ge=0.5, le=8.0)
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_fields(self) -> "ConnectorObject":
        assert_coord_x(self.from_x, "connector.from_x")
        assert_coord_y(self.from_y, "connector.from_y")
        assert_coord_x(self.to_x, "connector.to_x")
        assert_coord_y(self.to_y, "connector.to_y")
        if self.from_id is not None:
            assert_valid_object_id(self.from_id, "connector.from_id")
        if self.to_id is not None:
            assert_valid_object_id(self.to_id, "connector.to_id")
        assert_safe_color(self.stroke, "connector.stroke")
        assert_safe_whiteboard_text(self.label, "connector.label")
        return self


class LabelObject(_BaseWhiteboardObject):
    type: Literal["label"] = "label"
    x: float
    y: float
    text: str = Field(min_length=1, max_length=120)
    tone: Literal["neutral", "pine", "terracotta", "amber"] = "neutral"
    anchor: Literal["start", "middle", "end"] = "middle"

    @model_validator(mode="after")
    def validate_fields(self) -> "LabelObject":
        assert_coord_x(self.x, "label.x")
        assert_coord_y(self.y, "label.y")
        assert_safe_whiteboard_text(self.text, "label.text")
        return self


class HighlightObject(_BaseWhiteboardObject):
    type: Literal["highlight"] = "highlight"
    target_id: str | None = None
    x: float
    y: float
    width: float = Field(ge=8.0, le=COORD_MAX_X)
    height: float = Field(ge=8.0, le=COORD_MAX_Y)
    tone: Literal["amber", "terracotta", "pine"] = "amber"
    pulse: bool = True

    @model_validator(mode="after")
    def validate_fields(self) -> "HighlightObject":
        if self.target_id is not None:
            assert_valid_object_id(self.target_id, "highlight.target_id")
        assert_coord_x(self.x, "highlight.x")
        assert_coord_y(self.y, "highlight.y")
        assert_coord_x(self.x + self.width, "highlight.x+width")
        assert_coord_y(self.y + self.height, "highlight.y+height")
        return self


class AnnotationObject(_BaseWhiteboardObject):
    type: Literal["annotation"] = "annotation"
    x: float
    y: float
    text: str = Field(min_length=1, max_length=240)
    target_id: str | None = None
    callout_dir: Literal["left", "right", "top", "bottom"] = "left"

    @model_validator(mode="after")
    def validate_fields(self) -> "AnnotationObject":
        assert_coord_x(self.x, "annotation.x")
        assert_coord_y(self.y, "annotation.y")
        if self.target_id is not None:
            assert_valid_object_id(self.target_id, "annotation.target_id")
        assert_safe_whiteboard_text(self.text, "annotation.text")
        return self


class _LocalGroupChildBase(BaseModel):
    """Base for group-relative child shapes; translated coordinates are checked by parent GroupObject."""

    id: str
    z_index: int = Field(default=1, ge=-10, le=100)
    opacity: float = Field(default=1.0, ge=0.05, le=1.0)
    visible: bool = True

    @model_validator(mode="after")
    def validate_id(self) -> "_LocalGroupChildBase":
        assert_valid_object_id(self.id, "group_child.id")
        return self


class GroupTextObject(_LocalGroupChildBase):
    type: Literal["text"] = "text"
    x: float = Field(ge=-240.0, le=240.0)
    y: float = Field(ge=-240.0, le=240.0)
    width: float = Field(default=180.0, ge=20.0, le=400.0)
    text: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    font_size: int = Field(default=13, ge=9, le=28)
    align: Literal["start", "middle", "end"] = "start"
    color: str = "ink"

    @model_validator(mode="after")
    def validate_safety(self) -> "GroupTextObject":
        assert_safe_whiteboard_text(self.text, "group.text")
        assert_safe_color(self.color, "group.text.color")
        return self


class GroupLineObject(_LocalGroupChildBase):
    type: Literal["line"] = "line"
    x1: float = Field(ge=-240.0, le=240.0)
    y1: float = Field(ge=-240.0, le=240.0)
    x2: float = Field(ge=-240.0, le=240.0)
    y2: float = Field(ge=-240.0, le=240.0)
    stroke: str = "ink"
    stroke_width: float = Field(default=2.0, ge=0.5, le=10.0)
    dashed: bool = False
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_safety(self) -> "GroupLineObject":
        assert_safe_color(self.stroke, "group.line.stroke")
        assert_safe_whiteboard_text(self.label, "group.line.label")
        return self


class GroupArrowObject(_LocalGroupChildBase):
    type: Literal["arrow"] = "arrow"
    x1: float = Field(ge=-240.0, le=240.0)
    y1: float = Field(ge=-240.0, le=240.0)
    x2: float = Field(ge=-240.0, le=240.0)
    y2: float = Field(ge=-240.0, le=240.0)
    stroke: str = "terracotta"
    stroke_width: float = Field(default=2.2, ge=0.5, le=10.0)
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_safety(self) -> "GroupArrowObject":
        assert_safe_color(self.stroke, "group.arrow.stroke")
        assert_safe_whiteboard_text(self.label, "group.arrow.label")
        return self


class GroupRectObject(_LocalGroupChildBase):
    type: Literal["rect"] = "rect"
    x: float = Field(ge=-240.0, le=240.0)
    y: float = Field(ge=-240.0, le=240.0)
    width: float = Field(ge=4.0, le=400.0)
    height: float = Field(ge=4.0, le=300.0)
    rx: float = Field(default=4.0, ge=0.0, le=40.0)
    fill: str = "paper"
    stroke: str = "ink"
    label: str = Field(default="", max_length=120)

    @model_validator(mode="after")
    def validate_safety(self) -> "GroupRectObject":
        assert_safe_color(self.fill, "group.rect.fill")
        assert_safe_color(self.stroke, "group.rect.stroke")
        assert_safe_whiteboard_text(self.label, "group.rect.label")
        return self


class GroupCircleObject(_LocalGroupChildBase):
    type: Literal["circle"] = "circle"
    cx: float = Field(ge=-200.0, le=200.0)
    cy: float = Field(ge=-200.0, le=200.0)
    r: float = Field(ge=2.0, le=140.0)
    fill: str = "paper"
    stroke: str = "pine"
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_safety(self) -> "GroupCircleObject":
        assert_safe_color(self.fill, "group.circle.fill")
        assert_safe_color(self.stroke, "group.circle.stroke")
        assert_safe_whiteboard_text(self.label, "group.circle.label")
        return self


class GroupPolygonObject(_LocalGroupChildBase):
    type: Literal["polygon"] = "polygon"
    points: list[dict[str, float]] = Field(min_length=3, max_length=12)
    fill: str = "sage"
    stroke: str = "pine"
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_safety(self) -> "GroupPolygonObject":
        for pt in self.points:
            px = pt.get("x", 9999.0)
            py = pt.get("y", 9999.0)
            if abs(px) > 200.0 or abs(py) > 200.0:
                raise ValueError("Group polygon point offset out of bounds.")
        assert_safe_color(self.fill, "group.polygon.fill")
        assert_safe_color(self.stroke, "group.polygon.stroke")
        assert_safe_whiteboard_text(self.label, "group.polygon.label")
        return self


class GroupLabelObject(_LocalGroupChildBase):
    type: Literal["label"] = "label"
    x: float = Field(ge=-240.0, le=240.0)
    y: float = Field(ge=-240.0, le=240.0)
    text: str = Field(min_length=1, max_length=120)
    tone: Literal["neutral", "pine", "terracotta", "amber"] = "neutral"
    anchor: Literal["start", "middle", "end"] = "middle"

    @model_validator(mode="after")
    def validate_safety(self) -> "GroupLabelObject":
        assert_safe_whiteboard_text(self.text, "group.label.text")
        return self


GroupChildObject = Annotated[
    Union[
        GroupTextObject,
        GroupLineObject,
        GroupArrowObject,
        GroupRectObject,
        GroupCircleObject,
        GroupPolygonObject,
        GroupLabelObject,
    ],
    Field(discriminator="type"),
]


class GroupObject(_BaseWhiteboardObject):
    type: Literal["group"] = "group"
    x: float
    y: float
    title: str = Field(default="", max_length=100)
    children: list[GroupChildObject] = Field(min_length=1, max_length=MAX_GROUP_CHILDREN)

    @model_validator(mode="after")
    def validate_fields(self) -> "GroupObject":
        assert_coord_x(self.x, "group.x")
        assert_coord_y(self.y, "group.y")
        assert_safe_whiteboard_text(self.title, "group.title")
        # Ensure every translated child point lands cleanly inside the [0..800, 0..460] canvas
        for ch in self.children:
            if isinstance(ch, (GroupLineObject, GroupArrowObject)):
                assert_coord_x(self.x + ch.x1, f"{ch.id}.x1")
                assert_coord_y(self.y + ch.y1, f"{ch.id}.y1")
                assert_coord_x(self.x + ch.x2, f"{ch.id}.x2")
                assert_coord_y(self.y + ch.y2, f"{ch.id}.y2")
            elif isinstance(ch, GroupCircleObject):
                assert_coord_x(self.x + ch.cx, f"{ch.id}.cx")
                assert_coord_y(self.y + ch.cy, f"{ch.id}.cy")
            elif isinstance(ch, GroupPolygonObject):
                for pt in ch.points:
                    assert_coord_x(self.x + pt["x"], f"{ch.id}.pt.x")
                    assert_coord_y(self.y + pt["y"], f"{ch.id}.pt.y")
            elif isinstance(ch, (GroupRectObject, GroupTextObject, GroupLabelObject)):
                assert_coord_x(self.x + ch.x, f"{ch.id}.x")
                assert_coord_y(self.y + ch.y, f"{ch.id}.y")
        return self


class VisualComponentObject(_BaseWhiteboardObject):
    """Structured Day 12 visual widget (plot, circuit schematic, flowchart, concept map) inside scene."""

    type: Literal["visual_component"] = "visual_component"
    visual: VisualComponentSpec


WhiteboardObject = Annotated[
    Union[
        TextObject,
        EquationObject,
        LineObject,
        ArrowObject,
        RectObject,
        CircleObject,
        EllipseObject,
        PolygonObject,
        ConnectorObject,
        LabelObject,
        HighlightObject,
        GroupObject,
        AnnotationObject,
        VisualComponentObject,
    ],
    Field(discriminator="type"),
]

WhiteboardEventType = Literal[
    "add_object",
    "remove_object",
    "update_object",
    "highlight_object",
    "draw_connection",
    "reveal_equation",
    "show_label",
    "show_checkpoint",
]


class WhiteboardObjectPatch(BaseModel):
    """Allowed partial mutations applied via update_object."""

    x: float | None = None
    y: float | None = None
    text: str | None = Field(default=None, max_length=MAX_TEXT_LENGTH)
    latex: str | None = Field(default=None, max_length=MAX_TEXT_LENGTH)
    label: str | None = Field(default=None, max_length=120)
    stroke: str | None = None
    fill: str | None = None
    color: str | None = None
    opacity: float | None = Field(default=None, ge=0.05, le=1.0)
    highlighted: bool | None = None
    z_index: int | None = Field(default=None, ge=-10, le=100)

    @model_validator(mode="after")
    def validate_fields(self) -> "WhiteboardObjectPatch":
        if self.x is not None:
            assert_coord_x(self.x, "patch.x")
        if self.y is not None:
            assert_coord_y(self.y, "patch.y")
        if self.text is not None:
            assert_safe_whiteboard_text(self.text, "patch.text")
        if self.latex is not None:
            assert_safe_latex(self.latex, "patch.latex", max_length=MAX_TEXT_LENGTH)
        if self.label is not None:
            assert_safe_whiteboard_text(self.label, "patch.label")
        assert_safe_color(self.stroke, "patch.stroke")
        assert_safe_color(self.fill, "patch.fill")
        assert_safe_color(self.color, "patch.color")
        return self


class WhiteboardCheckpoint(BaseModel):
    """Pedagogical check-understanding question anchored to a whiteboard step."""

    id: str = Field(min_length=1, max_length=80)
    prompt: str = Field(min_length=1, max_length=320)
    expected_answer: str = Field(min_length=1, max_length=320)
    hint: str = Field(default="", max_length=240)

    @model_validator(mode="after")
    def validate_fields(self) -> "WhiteboardCheckpoint":
        assert_valid_object_id(self.id, "checkpoint.id")
        assert_safe_whiteboard_text(self.prompt, "checkpoint.prompt")
        assert_safe_whiteboard_text(self.expected_answer, "checkpoint.expected_answer")
        assert_safe_whiteboard_text(self.hint, "checkpoint.hint")
        return self


class WhiteboardEvent(BaseModel):
    """Atomic validated event transforming whiteboard scene state from frame N-1 to frame N."""

    event_type: WhiteboardEventType
    object: WhiteboardObject | None = None
    target_id: str | None = None
    patch: WhiteboardObjectPatch | None = None
    highlight_tone: Literal["amber", "terracotta", "pine"] = "amber"
    note: str = Field(default="", max_length=240)
    checkpoint: WhiteboardCheckpoint | None = None

    @model_validator(mode="after")
    def validate_event_shape(self) -> "WhiteboardEvent":
        if self.target_id is not None:
            assert_valid_object_id(self.target_id, "event.target_id")
        if self.note:
            assert_safe_whiteboard_text(self.note, "event.note")

        et = self.event_type
        if et == "add_object":
            if self.object is None:
                raise ValueError("add_object event requires a valid 'object'.")
        elif et == "remove_object":
            if not self.target_id:
                raise ValueError("remove_object event requires 'target_id'.")
        elif et == "update_object":
            if not self.target_id or self.patch is None:
                raise ValueError("update_object event requires both 'target_id' and 'patch'.")
        elif et == "highlight_object":
            if not self.target_id and self.object is None:
                raise ValueError("highlight_object event requires 'target_id' or a highlight 'object'.")
        elif et == "draw_connection":
            if self.object is None or self.object.type not in {"connector", "arrow", "line"}:
                raise ValueError("draw_connection requires a 'connector', 'arrow', or 'line' object.")
        elif et == "reveal_equation":
            if self.object is None or self.object.type != "equation":
                raise ValueError("reveal_equation requires an 'equation' object.")
        elif et == "show_label":
            if self.object is None or self.object.type not in {"label", "annotation", "text"}:
                raise ValueError("show_label requires a 'label', 'annotation', or 'text' object.")
        elif et == "show_checkpoint":
            if self.checkpoint is None:
                raise ValueError("show_checkpoint requires a 'checkpoint' object.")
        return self


class WhiteboardFrame(BaseModel):
    """One progressive teaching step carrying ordered visual mutations and references."""

    id: str = Field(min_length=1, max_length=80)
    step_number: int = Field(ge=1, le=MAX_FRAMES_PER_SCENE)
    title: str = Field(min_length=1, max_length=160)
    explanation: str = Field(min_length=1, max_length=600)
    events: list[WhiteboardEvent] = Field(min_length=1, max_length=MAX_EVENTS_PER_FRAME)
    equation_refs: list[str] = Field(default_factory=list, max_length=12)
    evidence_refs: list[SourceReference] = Field(default_factory=list, max_length=12)
    duration_ms: int = Field(default=4000, ge=800, le=30000)
    checkpoint: WhiteboardCheckpoint | None = None

    @model_validator(mode="after")
    def validate_frame(self) -> "WhiteboardFrame":
        assert_valid_object_id(self.id, "frame.id")
        assert_safe_whiteboard_text(self.title, "frame.title")
        assert_safe_text(self.explanation, "frame.explanation")
        return self


class WhiteboardSceneSequence(BaseModel):
    """Complete deterministic progressive whiteboard visualization for a lesson, topic, or prompt."""

    id: str = Field(min_length=1, max_length=80)
    document_id: str = Field(min_length=1)
    curriculum_id: str | None = None
    lesson_id: str | None = None
    topic_id: str | None = None
    title: str = Field(min_length=1, max_length=180)
    subject: str = Field(default="", max_length=120)
    frames: list[WhiteboardFrame] = Field(min_length=1, max_length=MAX_FRAMES_PER_SCENE)
    source_pages: list[int] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    provider: str = "deterministic-board"
    model: str = "grounded-scene-v1"
    scene_version: str = CURRENT_WHITEBOARD_SCENE_VERSION
    reused_cached: bool = False
    rich_visuals: list[VisualComponentSpec] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def validate_event_sequence(self) -> "WhiteboardSceneSequence":
        assert_safe_whiteboard_text(self.title, "scene.title")
        if self.subject:
            assert_safe_whiteboard_text(self.subject, "scene.subject")

        active_ids: set[str] = set()
        for expected_step, frame in enumerate(self.frames, start=1):
            if frame.step_number != expected_step:
                raise ValueError(
                    f"Frames must have sequential step_number 1..N; got {frame.step_number} at index {expected_step - 1}."
                )
            for ev in frame.events:
                if ev.event_type in {"add_object", "draw_connection", "reveal_equation", "show_label"}:
                    assert ev.object is not None
                    if ev.object.id in active_ids:
                        raise ValueError(
                            f"Duplicate active whiteboard object ID '{ev.object.id}' at step {expected_step}."
                        )
                    active_ids.add(ev.object.id)
                    if len(active_ids) > MAX_OBJECTS_PER_SCENE:
                        raise ValueError(
                            f"Scene exceeds maximum active object limit ({MAX_OBJECTS_PER_SCENE})."
                        )
                elif ev.event_type == "remove_object":
                    assert ev.target_id is not None
                    if ev.target_id not in active_ids:
                        raise ValueError(
                            f"Cannot remove unknown/inactive object ID '{ev.target_id}' at step {expected_step}."
                        )
                    active_ids.remove(ev.target_id)
                elif ev.event_type == "update_object":
                    assert ev.target_id is not None
                    if ev.target_id not in active_ids:
                        raise ValueError(
                            f"Cannot update unknown/inactive object ID '{ev.target_id}' at step {expected_step}."
                        )
                elif ev.event_type == "highlight_object":
                    if ev.target_id is not None and ev.target_id not in active_ids:
                        raise ValueError(
                            f"Cannot highlight unknown/inactive object ID '{ev.target_id}' at step {expected_step}."
                        )
                    if ev.object is not None:
                        if ev.object.id in active_ids:
                            raise ValueError(
                                f"Duplicate active highlight ID '{ev.object.id}' at step {expected_step}."
                            )
                        active_ids.add(ev.object.id)
                        if len(active_ids) > MAX_OBJECTS_PER_SCENE:
                            raise ValueError(
                                f"Scene exceeds maximum active object limit ({MAX_OBJECTS_PER_SCENE})."
                            )
        return self


class WhiteboardVisibleObjectSummary(BaseModel):
    """Lightweight representation of a visible board object sent to Tutor QA context."""

    id: str
    type: str
    label: str = ""
    role_hint: str = ""


class WhiteboardContextSnapshot(BaseModel):
    """Active whiteboard state enabling tutor awareness of current arrows, shapes, equations, and Day 12 visuals."""

    scene_title: str = Field(default="", max_length=160)
    step_number: int = Field(default=1, ge=1, le=MAX_FRAMES_PER_SCENE)
    total_steps: int = Field(default=1, ge=1, le=MAX_FRAMES_PER_SCENE)
    step_title: str = Field(default="", max_length=160)
    step_explanation: str = Field(default="", max_length=500)
    visible_objects: list[WhiteboardVisibleObjectSummary] = Field(default_factory=list, max_length=30)
    highlighted_ids: list[str] = Field(default_factory=list, max_length=12)
    equations: list[str] = Field(default_factory=list, max_length=12)
    previous_equations: list[str] = Field(default_factory=list, max_length=12)
    visual_type: str = Field(default="whiteboard", max_length=60)
    active_component_title: str = Field(default="", max_length=160)
    grounding_mode: str = Field(default="source_derived", max_length=40)
    visual_details: list[str] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def validate_safety(self) -> "WhiteboardContextSnapshot":
        if self.scene_title:
            assert_safe_text(self.scene_title, "whiteboard.scene_title")
        if self.step_title:
            assert_safe_text(self.step_title, "whiteboard.step_title")
        if self.step_explanation:
            assert_safe_text(self.step_explanation, "whiteboard.step_explanation")
        if self.active_component_title:
            assert_safe_text(self.active_component_title, "whiteboard.active_component_title")
        for detail in self.visual_details:
            assert_safe_text(detail, "whiteboard.visual_details")
        return self


class WhiteboardGenerateRequest(BaseModel):
    """Request to retrieve, generate, or explain a progressive whiteboard scene."""

    document_id: str = Field(min_length=1)
    curriculum_id: str | None = None
    lesson_id: str | None = None
    topic_id: str | None = None
    focus_prompt: str = Field(default="", max_length=400)
    visual_type: VisualComponentType | Literal["auto"] | None = None
    force_regenerate: bool = False

    @model_validator(mode="after")
    def validate_safety(self) -> "WhiteboardGenerateRequest":
        if self.focus_prompt:
            assert_safe_text(self.focus_prompt, "whiteboard.focus_prompt")
        return self
