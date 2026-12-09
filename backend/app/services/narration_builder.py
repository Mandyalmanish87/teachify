"""Conservative spoken narration translator for Day 14 lecture audio.

Converts Day 13 structured lecture segments (headings, prose, KaTeX equations,
derivations, worked examples, visuals, and checkpoints) into natural spoken script
while keeping original visual `display_text` untouched and preserving mathematical meaning.
"""

from __future__ import annotations

import hashlib
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.core.exceptions import AudioGenerationError
from app.models.lecture import LectureSegment

AudioSegmentPart = Literal["main", "explanation"]

_UNIT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:kΩ|kohm|kohms|k\\Omega)\b", re.IGNORECASE), r"\1 kilo-ohms"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:MΩ|Mohm|Mohms|M\\Omega)\b"), r"\1 mega-ohms"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:Ω|ohm|ohms|\\Omega)\b", re.IGNORECASE), r"\1 ohms"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:mA)\b"), r"\1 milliamperes"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:µA|uA|\\mu\s*A)\b"), r"\1 microamperes"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:A)\b"), r"\1 amperes"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:mV)\b"), r"\1 millivolts"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:V)\b"), r"\1 volts"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:µF|uF)\b"), r"\1 microfarads"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:nF)\b"), r"\1 nanofarads"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:pF)\b"), r"\1 picofarads"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:kHz)\b", re.IGNORECASE), r"\1 kilohertz"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:MHz)\b"), r"\1 megahertz"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:Hz)\b", re.IGNORECASE), r"\1 hertz"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:mW)\b"), r"\1 milliwatts"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:W)\b"), r"\1 watts"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:ms)\b"), r"\1 milliseconds"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:µs|us)\b"), r"\1 microseconds"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:dB)\b"), r"\1 decibels"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*%"), r"\1 percent"),
]

_GREEK_AND_SYMBOLS: list[tuple[str, str]] = [
    (r"\approx", " approximately equals "),
    (r"\simeq", " is approximately equal to "),
    (r"\equiv", " is equivalent to "),
    (r"\neq", " is not equal to "),
    (r"\leq", " is less than or equal to "),
    (r"\le", " is less than or equal to "),
    (r"\geq", " is greater than or equal to "),
    (r"\ge", " is greater than or equal to "),
    (r"\times", " times "),
    (r"\cdot", " times "),
    (r"\pm", " plus or minus "),
    (r"\mp", " minus or plus "),
    (r"\to", " approaches "),
    (r"\rightarrow", " leads to "),
    (r"\Rightarrow", " implies "),
    (r"\infty", " infinity "),
    (r"\partial", " partial "),
    (r"\nabla", " del "),
    (r"\sum", " the sum of "),
    (r"\prod", " the product of "),
    (r"\int", " the integral of "),
    (r"\alpha", " alpha "),
    (r"\beta", " beta "),
    (r"\gamma", " gamma "),
    (r"\delta", " delta "),
    (r"\Delta", " delta "),
    (r"\theta", " theta "),
    (r"\lambda", " lambda "),
    (r"\mu", " mu "),
    (r"\pi", " pi "),
    (r"\rho", " rho "),
    (r"\sigma", " sigma "),
    (r"\phi", " phi "),
    (r"\omega", " omega "),
    (r"\Omega", " ohms "),
    (r"\sin", " sine "),
    (r"\cos", " cosine "),
    (r"\tan", " tangent "),
    (r"\log", " log "),
    (r"\ln", " natural log "),
    (r"\exp", " exponential "),
]

_UNICODE_SYMBOLS: dict[str, str] = {
    "≈": " approximately equals ",
    "≠": " is not equal to ",
    "≤": " is less than or equal to ",
    "≥": " is greater than or equal to ",
    "±": " plus or minus ",
    "×": " times ",
    "·": " times ",
    "÷": " divided by ",
    "→": " leads to ",
    "⇒": " implies ",
    "∞": " infinity ",
    "Δ": " delta ",
    "β": " beta ",
    "α": " alpha ",
    "θ": " theta ",
    "μ": " micro ",
    "π": " pi ",
    "Ω": " ohms ",
    "√": " square root of ",
}

_ABBREVIATIONS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bKVL\b"), "Kirchhoff's voltage law"),
    (re.compile(r"\bKCL\b"), "Kirchhoff's current law"),
    (re.compile(r"\bBJT\b"), "B J T"),
    (re.compile(r"\bMOSFET\b"), "MOSFET"),
    (re.compile(r"\bNPN\b"), "N P N"),
    (re.compile(r"\bPNP\b"), "P N P"),
    (re.compile(r"\bnpn\b"), "N P N"),
    (re.compile(r"\bpnp\b"), "P N P"),
    (re.compile(r"\bDC\b"), "D C"),
    (re.compile(r"\bAC\b"), "A C"),
    (re.compile(r"\bQ-point\b", re.IGNORECASE), "Q point"),
    (re.compile(r"\be\.g\.\b", re.IGNORECASE), "for example"),
    (re.compile(r"\bi\.e\.\b", re.IGNORECASE), "that is"),
    (re.compile(r"\bvs\.\b", re.IGNORECASE), "versus"),
]

_TEXT_WRAPPER_RE = re.compile(r"\\(?:text|mathrm|mathbf|mathit|operatorname)\{([^{}]*)\}")
_DISPLAY_MATH_SPLIT_RE = re.compile(
    r"(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|(?<!\\)\$(?!\s)([^\n$]+?)(?<!\s)\$)"
)
_SUBSCRIPT_VAR_RE = re.compile(r"\b([A-Za-z])_(?:\{([A-Za-z0-9,+]+)\}|([A-Za-z0-9]+))")


def _extract_brace_group(text: str, start_idx: int) -> tuple[str, int] | None:
    """Parse a balanced `{...}` group starting at `start_idx`."""
    if start_idx >= len(text) or text[start_idx] != "{":
        return None
    depth = 0
    for idx in range(start_idx, len(text)):
        if text[idx] == "{":
            depth += 1
        elif text[idx] == "}":
            depth -= 1
            if depth == 0:
                return text[start_idx + 1 : idx], idx + 1
    return None


def _replace_balanced_macro(expr: str, macro: str, fmt) -> str:
    """Replace `\\macro{arg1}` or `\\macro{arg1}{arg2}` cleanly using balanced braces."""
    idx = 0
    out: list[str] = []
    arg_count = 2 if macro in {"\\frac", "\\dfrac", "\\tfrac"} else 1

    while idx < len(expr):
        pos = expr.find(macro, idx)
        if pos == -1:
            out.append(expr[idx:])
            break
        # Ensure we didn't match a longer macro prefix
        after_macro = pos + len(macro)
        if after_macro < len(expr) and expr[after_macro].isalpha():
            out.append(expr[idx : after_macro])
            idx = after_macro
            continue

        out.append(expr[idx:pos])
        cursor = after_macro
        while cursor < len(expr) and expr[cursor].isspace():
            cursor += 1

        args: list[str] = []
        ok = True
        for _ in range(arg_count):
            while cursor < len(expr) and expr[cursor].isspace():
                cursor += 1
            parsed = _extract_brace_group(expr, cursor)
            if parsed is None:
                ok = False
                break
            arg_text, cursor = parsed
            args.append(arg_text)

        if ok and len(args) == arg_count:
            out.append(fmt(*args))
            idx = cursor
        else:
            out.append(macro)
            idx = after_macro

    return "".join(out)


def _format_subscript_token(base: str, sub: str) -> str:
    clean_sub = sub.strip()
    lower_sub = clean_sub.lower()
    if lower_sub == "th":
        return f"{base} Thevenin"
    if len(clean_sub) >= 2 and clean_sub.isalpha() and clean_sub.isupper():
        spelled = " ".join(list(clean_sub))
        return f"{base} {spelled}"
    if clean_sub.isdigit():
        return f"{base} {clean_sub}"
    if len(clean_sub) <= 3 and clean_sub.isalnum():
        if any(c.isdigit() for c in clean_sub):
            return f"{base} {' '.join(list(clean_sub.upper()))}"
        return f"{base} {clean_sub}"
    return f"{base} sub {clean_sub}"


def _expand_subscripts(text: str) -> str:
    return _SUBSCRIPT_VAR_RE.sub(
        lambda m: _format_subscript_token(m.group(1), m.group(2) or m.group(3)),
        text,
    )


def _expand_units(text: str) -> str:
    result = text
    for pattern, repl in _UNIT_PATTERNS:
        result = pattern.sub(repl, result)
    return result


def latex_to_spoken(expr: str) -> str:
    """Convert a KaTeX/LaTeX math expression into clear spoken mathematical English."""
    cleaned = expr.strip()
    if not cleaned:
        return ""

    # Unwrap display/inline delimiters if caller passed them
    for left, right in (("$$", "$$"), (r"\[", r"\]"), (r"\(", r"\)"), ("$", "$")):
        if cleaned.startswith(left) and cleaned.endswith(right) and len(cleaned) > len(left) + len(right):
            cleaned = cleaned[len(left) : -len(right)].strip()
            break

    cleaned = _expand_units(cleaned)

    # Strip \begin{aligned}...\end{aligned} / alignment markers safely
    cleaned = re.sub(r"\\(?:begin|end)\{[^}]+\}", " ", cleaned)
    cleaned = cleaned.replace("\\\\", ", ").replace("&", " ")
    cleaned = re.sub(r"\\(?:left|right|big|Big|bigg|Bigg)\s*", "", cleaned)
    cleaned = re.sub(r"\\(?:quad|qquad|,|;|!)\s*", " ", cleaned)

    # Unwrap \text{...}, \mathrm{...} iteratively
    for _ in range(4):
        next_cleaned = _TEXT_WRAPPER_RE.sub(lambda m: f" {m.group(1)} ", cleaned)
        if next_cleaned == cleaned:
            break
        cleaned = next_cleaned

    # Expand nested \frac, \sqrt recursively
    for _ in range(5):
        updated = _replace_balanced_macro(
            cleaned,
            r"\frac",
            lambda a, b: f"({latex_to_spoken(a)}) divided by ({latex_to_spoken(b)})"
            if "+" in a or "-" in a or "+" in b or "-" in b
            else f"{latex_to_spoken(a)} divided by {latex_to_spoken(b)}",
        )
        updated = _replace_balanced_macro(
            updated,
            r"\dfrac",
            lambda a, b: f"{latex_to_spoken(a)} divided by {latex_to_spoken(b)}",
        )
        updated = _replace_balanced_macro(
            updated,
            r"\tfrac",
            lambda a, b: f"{latex_to_spoken(a)} divided by {latex_to_spoken(b)}",
        )
        updated = _replace_balanced_macro(
            updated,
            r"\sqrt",
            lambda a: f"the square root of {latex_to_spoken(a)}",
        )
        if updated == cleaned:
            break
        cleaned = updated

    # Expand subscripts before stripping braces
    cleaned = _expand_subscripts(cleaned)

    # Handle simple superscripts cleanly
    cleaned = re.sub(r"\^\{2\}|\^2\b", " squared", cleaned)
    cleaned = re.sub(r"\^\{3\}|\^3\b", " cubed", cleaned)
    cleaned = re.sub(r"\^\{([^}]+)\}", lambda m: f" to the power of {m.group(1)}", cleaned)
    cleaned = re.sub(r"\^([A-Za-z0-9-]+)", lambda m: f" to the power of {m.group(1)}", cleaned)

    # Replace symbolic LaTeX tokens longest-first
    for token, spoken in _GREEK_AND_SYMBOLS:
        cleaned = re.sub(re.escape(token) + r"(?![A-Za-z])", spoken, cleaned)

    for sym, spoken in _UNICODE_SYMBOLS.items():
        cleaned = cleaned.replace(sym, spoken)

    # Operators in math expressions
    cleaned = cleaned.replace("=", " equals ")
    # Speak `A/B` division cleanly inside math mode while keeping numeric dates/words unaffected
    cleaned = re.sub(r"\s*/\s*", " divided by ", cleaned)
    cleaned = re.sub(r"\s*\+\s*", " plus ", cleaned)
    # Binary minus surrounded by tokens or spaces (preserve leading negative numbers)
    cleaned = re.sub(r"(?<=[A-Za-z0-9\)\]}])\s*-\s*(?=[A-Za-z0-9\(\[\{])", " minus ", cleaned)
    cleaned = re.sub(r"(?:^|(?<=equals )|(?<=to the power of ))\s*-\s*([A-Za-z0-9]+)", r" negative \1", cleaned)

    # Remove any leftover LaTeX commands & braces safely
    cleaned = re.sub(r"\\[A-Za-z]+", " ", cleaned)
    cleaned = cleaned.replace("{", "").replace("}", "")
    cleaned = re.sub(r"\(([^()]+)\)", r" \1 ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def prose_to_spoken(text: str) -> str:
    """Transform mixed editorial prose and embedded `$...$` math into spoken English."""
    raw = text.strip()
    if not raw:
        return ""

    parts: list[str] = []
    last_idx = 0
    for match in _DISPLAY_MATH_SPLIT_RE.finditer(raw):
        prose_chunk = raw[last_idx : match.start()]
        if prose_chunk:
            parts.append(_normalize_plain_prose(prose_chunk))
        math_spoken = latex_to_spoken(match.group(0))
        if math_spoken:
            parts.append(f" {math_spoken} ")
        last_idx = match.end()

    tail = raw[last_idx:]
    if tail:
        parts.append(_normalize_plain_prose(tail))

    combined = " ".join(part.strip() for part in parts if part.strip())
    combined = re.sub(r"\s+([,.;:?!])", r"\1", combined)
    combined = re.sub(r"\s+", " ", combined).strip()
    return combined


def _normalize_plain_prose(chunk: str) -> str:
    cleaned = _expand_units(chunk)
    cleaned = _expand_subscripts(cleaned)
    for sym, spoken in _UNICODE_SYMBOLS.items():
        cleaned = cleaned.replace(sym, spoken)
    for pattern, repl in _ABBREVIATIONS:
        cleaned = pattern.sub(repl, cleaned)
    # Strip markdown bold/code formatting gently without removing content
    cleaned = cleaned.replace("**", "").replace("`", "")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


class PreparedNarration(BaseModel):
    """Prepared display and spoken narration text plus deterministic content hash."""

    segment_id: str = Field(..., min_length=1)
    part: AudioSegmentPart = "main"
    display_text: str = Field(..., min_length=1)
    narration_text: str = Field(..., min_length=1)
    narration_hash: str = Field(..., min_length=16, max_length=64)
    char_count: int = Field(..., ge=1)


def _clamp_spoken_script(script: str, max_chars: int) -> str:
    if len(script) <= max_chars:
        return script
    cutoff = script[: max_chars - 3]
    sentence_end = max(cutoff.rfind(". "), cutoff.rfind("? "), cutoff.rfind("! "))
    if sentence_end > max_chars // 2:
        return cutoff[: sentence_end + 1].strip()
    return cutoff.rstrip() + "..."


def prepare_segment_narration(
    segment: LectureSegment,
    *,
    part: AudioSegmentPart = "main",
    max_text_chars: int = 4000,
) -> PreparedNarration:
    """Build safe spoken narration for a lecture segment while keeping display text intact.

    CRITICAL PEDAGOGICAL RULE FOR CHECKPOINTS:
    - `part == "main"` narrates ONLY the question/choices prompt (never expected_answer or explanation).
    - `part == "explanation"` is only valid for checkpoint segments and narrates the revealed answer & explanation.
    """
    if part == "explanation" and (segment.segment_type != "checkpoint" or segment.checkpoint is None):
        raise AudioGenerationError(
            "Explanation audio is only supported for checkpoint segments.",
            status_code=400,
        )

    display_chunks: list[str] = [segment.heading, segment.body]
    spoken_chunks: list[str] = []

    if segment.segment_type == "checkpoint" and segment.checkpoint is not None:
        cp = segment.checkpoint
        if part == "main":
            spoken_chunks.append(f"Checkpoint: {prose_to_spoken(segment.heading)}.")
            if segment.body and segment.body.strip():
                spoken_chunks.append(prose_to_spoken(segment.body))
            spoken_chunks.append(f"Question: {prose_to_spoken(cp.question)}")
            if cp.choices:
                option_lines = []
                for idx, choice in enumerate(cp.choices):
                    label = chr(ord("A") + idx) if idx < 26 else str(idx + 1)
                    option_lines.append(f"Option {label}: {prose_to_spoken(choice)}")
                spoken_chunks.append(" ".join(option_lines))
            spoken_chunks.append("Take a moment to think through your answer before revealing the explanation.")
            display_chunks = [cp.question, *cp.choices]
        else:
            spoken_chunks.append(f"Checkpoint explanation for {prose_to_spoken(segment.heading)}.")
            spoken_chunks.append(f"Expected answer: {prose_to_spoken(cp.expected_answer)}.")
            spoken_chunks.append(prose_to_spoken(cp.explanation))
            display_chunks = [cp.expected_answer, cp.explanation]
    else:
        spoken_chunks.append(f"{prose_to_spoken(segment.heading)}.")
        spoken_chunks.append(prose_to_spoken(segment.body))

        if segment.equations:
            for idx, eq in enumerate(segment.equations, start=1):
                eq_title = prose_to_spoken(eq.label) if eq.label else f"Equation {idx}"
                prefix = f"Equation {eq.number}, {eq_title}" if eq.number else eq_title
                eq_spoken = latex_to_spoken(eq.latex)
                sentence = f"{prefix}: {eq_spoken}."
                if eq.variables:
                    var_parts = [
                        f"{prose_to_spoken(v.symbol)} is {prose_to_spoken(v.name or v.meaning)}"
                        for v in eq.variables[:5]
                    ]
                    sentence += f" Here, {', '.join(var_parts)}."
                if eq.interpretation:
                    sentence += f" {prose_to_spoken(eq.interpretation)}"
                spoken_chunks.append(sentence)
                display_chunks.append(f"{eq.label}: {eq.latex}")

        if segment.derivation_steps:
            for step in segment.derivation_steps:
                step_line = f"Step {step.step_number}, {prose_to_spoken(step.title)}."
                if step.latex:
                    step_line += f" {latex_to_spoken(step.latex)}."
                step_line += f" {prose_to_spoken(step.explanation)}"
                spoken_chunks.append(step_line)
                display_chunks.append(f"{step.title}: {step.explanation}")

        if segment.worked_example is not None:
            ex = segment.worked_example
            ex_prefix = "Illustrative example" if ex.is_illustrative else "Worked example"
            spoken_chunks.append(f"{ex_prefix}: {prose_to_spoken(ex.title)}. {prose_to_spoken(ex.problem_statement)}")
            for idx, step_text in enumerate(ex.solution_steps, start=1):
                spoken_chunks.append(f"Step {idx}: {prose_to_spoken(step_text)}")
            if ex.final_result:
                spoken_chunks.append(f"Result: {prose_to_spoken(ex.final_result)}.")
            display_chunks.append(ex.problem_statement)

        if segment.visual_demonstration is not None:
            vis = segment.visual_demonstration
            spoken_chunks.append(
                f"On the board, look at {prose_to_spoken(vis.title)}. {prose_to_spoken(vis.what_to_observe)}"
            )
            display_chunks.append(f"{vis.title}: {vis.what_to_observe}")

        if segment.key_points:
            spoken_points = " ".join(prose_to_spoken(pt) for pt in segment.key_points[:4])
            spoken_chunks.append(f"Key points to remember: {spoken_points}")

    narration_text = re.sub(r"\s+", " ", " ".join(chunk for chunk in spoken_chunks if chunk)).strip()
    narration_text = _clamp_spoken_script(narration_text, max_text_chars)
    display_text = "\n\n".join(c.strip() for c in display_chunks if c and c.strip()) or segment.body
    narration_hash = hashlib.sha256(
        f"{segment.id}|{part}|{narration_text}".encode("utf-8")
    ).hexdigest()[:32]

    return PreparedNarration(
        segment_id=segment.id,
        part=part,
        display_text=display_text,
        narration_text=narration_text,
        narration_hash=narration_hash,
        char_count=len(narration_text),
    )
