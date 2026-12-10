"""Deterministic synchronization engine linking Day 14 audio, Day 12 visuals, and Day 13 lecture segments."""

from __future__ import annotations

import hashlib
import json
import re
import uuid

from app.core.config import Settings
from app.core.exceptions import (
    AudioNotFoundError,
    LectureNotFoundError,
    TimelineNotFoundError,
    TimelineValidationError,
)
from app.db.audio_repository import AudioRepository
from app.db.lecture_repository import LectureRepository
from app.db.timeline_repository import TimelineRepository
from app.db.whiteboard_repository import WhiteboardRepository
from app.models.audio import SegmentAudioMetadata, compute_voice_config_hash
from app.models.lecture import Lecture, LectureSegment
from app.models.lesson import SourceReference
from app.models.timeline import (
    OVERLAY_HIGHLIGHT_CUES,
    PRIMARY_SEQUENCE_CUES,
    CueContentReference,
    LectureTimelineBundleResponse,
    SyncProgressState,
    SyncProgressUpdateRequest,
    TeachingCue,
    TeachingCueType,
    TeachingTimeline,
    TimelineAlignmentMethod,
    TimelineConfidence,
    TimelineGenerateRequest,
    TimelineGenerationJobStatus,
    TimelineJobItemResult,
    TimelineSyncStatus,
)
from app.providers.tts_base import TTSBoundaryEvent

TIMELINE_VERSION = "1.0"
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def _extract_visual_element_catalog(
    segment: LectureSegment,
) -> tuple[str | None, list[tuple[str, str]]]:
    """Collect valid visual_id and clickable/highlightable `(id, searchable_label)` entries."""
    vis = segment.visual_demonstration
    if vis is None:
        return None, []
    if vis.visual_spec is None:
        return vis.visual_id, []

    payload = vis.visual_spec.payload
    catalog: list[tuple[str, str]] = []
    kind = getattr(payload, "kind", "")
    if kind == "circuit_diagram":
        for comp in payload.components:
            catalog.append((comp.id, f"{comp.label} {comp.value} {comp.component_type}".strip()))
    elif kind in ("flowchart", "process_diagram", "concept_map"):
        for node in payload.nodes:
            catalog.append((node.id, f"{node.label} {getattr(node, 'description', '')}".strip()))
    elif kind == "math_plot":
        for ann in payload.annotations:
            catalog.append((ann.id, ann.label))
        for series in payload.series:
            catalog.append((series.id, series.label))
    elif kind == "comparison_diagram":
        for col in payload.columns:
            catalog.append((col.id, col.title))
    elif kind == "labelled_illustration":
        for region in payload.regions:
            catalog.append((region.id, f"{region.label} {region.description}".strip()))
    return vis.visual_id, catalog


def _build_structural_beats(
    segment: LectureSegment, is_last_segment_in_section: bool
) -> list[tuple[TeachingCueType, CueContentReference, str | None, SourceReference | None]]:
    """Build ordered, reference-validated teaching beats derived directly from the segment."""
    beats: list[tuple[TeachingCueType, CueContentReference, str | None, SourceReference | None]] = []
    default_ref = segment.source_refs[0] if segment.source_refs else None

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", segment.body) if p.strip()]
    if not paragraphs and segment.body.strip():
        paragraphs = [segment.body.strip()]

    # Checkpoint segments get prompt narration + mandatory pause boundary (never spoiler answer!)
    if segment.segment_type == "checkpoint" and segment.checkpoint is not None:
        cp = segment.checkpoint
        prompt_summary = f"{segment.heading}: {cp.question}"[:1800]
        beats.append(
            (
                "narration",
                CueContentReference(target_kind="checkpoint", target_id=cp.checkpoint_id),
                prompt_summary,
                cp.source_refs[0] if cp.source_refs else default_ref,
            )
        )
        beats.append(
            (
                "checkpoint_pause",
                CueContentReference(
                    target_kind="checkpoint",
                    target_id=cp.checkpoint_id,
                    annotation_text="Paused at checkpoint — review choices and reveal reasoning when ready.",
                ),
                None,
                cp.source_refs[0] if cp.source_refs else default_ref,
            )
        )
        return beats

    # Reveal prose paragraphs progressively
    for p_idx, para in enumerate(paragraphs):
        cue_type: TeachingCueType = "narration" if p_idx == 0 else "reveal_text"
        beats.append(
            (
                cue_type,
                CueContentReference(target_kind="paragraph", target_index=p_idx),
                para[:1800],
                default_ref,
            )
        )

    # Reveal mathematical equations + focus highlight annotations
    for e_idx, eq in enumerate(segment.equations):
        eq_id = eq.equation_id or f"eq_idx_{e_idx}"
        eq_ref = eq.source_refs[0] if eq.source_refs else default_ref
        beats.append(
            (
                "show_equation",
                CueContentReference(
                    target_kind="equation",
                    target_id=eq_id,
                    target_index=e_idx,
                    annotation_text=eq.label[:280],
                ),
                f"{eq.label}: {eq.interpretation}".strip()[:1800] or eq.label,
                eq_ref,
            )
        )

    # Reveal derivation steps sequentially
    for d_idx, step in enumerate(segment.derivation_steps):
        d_ref = step.source_refs[0] if step.source_refs else default_ref
        beats.append(
            (
                "reveal_derivation_step",
                CueContentReference(
                    target_kind="derivation_step",
                    target_index=d_idx,
                    annotation_text=step.title[:280],
                ),
                f"Step {step.step_number}: {step.title}. {step.explanation}"[:1800],
                d_ref,
            )
        )

    # Worked example steps sequentially
    if segment.worked_example is not None:
        ex = segment.worked_example
        ex_ref = ex.source_refs[0] if ex.source_refs else default_ref
        for s_idx, step_txt in enumerate(ex.solution_steps):
            beats.append(
                (
                    "reveal_derivation_step",
                    CueContentReference(
                        target_kind="worked_example_step",
                        target_index=s_idx,
                        annotation_text=f"Step {s_idx + 1}",
                    ),
                    step_txt[:1800],
                    ex_ref,
                )
            )

    # Visual demonstration reveal
    vis_id, _catalog = _extract_visual_element_catalog(segment)
    if vis_id and segment.visual_demonstration is not None:
        vis = segment.visual_demonstration
        v_ref = vis.source_refs[0] if vis.source_refs else default_ref
        beats.append(
            (
                "show_visual",
                CueContentReference(
                    target_kind="visual",
                    target_id=vis.visual_id,
                    visual_id=vis.visual_id,
                    annotation_text=vis.title[:280],
                ),
                vis.what_to_observe[:1800],
                v_ref,
            )
        )

    # Key points reveal / summary
    for k_idx, kp in enumerate(segment.key_points):
        is_summary = segment.segment_type == "summary" and k_idx == len(segment.key_points) - 1
        beats.append(
            (
                "summary" if is_summary else "reveal_text",
                CueContentReference(target_kind="key_point", target_index=k_idx),
                kp[:1800],
                default_ref,
            )
        )

    if segment.segment_type == "summary" and not any(b[0] == "summary" for b in beats):
        beats.append(
            (
                "summary",
                CueContentReference(
                    target_kind="summary",
                    annotation_text=segment.heading[:280],
                ),
                segment.heading,
                default_ref,
            )
        )
    elif is_last_segment_in_section:
        beats.append(
            (
                "section_transition",
                CueContentReference(
                    target_kind="segment",
                    target_id=segment.id,
                    annotation_text="Section complete — ready for next stage.",
                ),
                None,
                default_ref,
            )
        )

    return beats


def _match_overlay_cues(
    *,
    segment: LectureSegment,
    beats_with_windows: list[tuple[int, int, int, TeachingCueType, CueContentReference]],
    boundaries: list[TTSBoundaryEvent],
) -> list[tuple[int, int, TeachingCueType, CueContentReference, str | None, SourceReference | None]]:
    """Produce non-conflicting overlay highlight/focus/annotation cues anchored to valid targets."""
    overlays: list[
        tuple[int, int, TeachingCueType, CueContentReference, str | None, SourceReference | None]
    ] = []
    default_ref = segment.source_refs[0] if segment.source_refs else None
    vis_id, catalog = _extract_visual_element_catalog(segment)

    # 1. Highlight each equation cleanly alongside its show/explain window or corresponding sentence
    for e_idx, eq in enumerate(segment.equations):
        eq_id = eq.equation_id or f"eq_idx_{e_idx}"
        eq_ref = eq.source_refs[0] if eq.source_refs else default_ref
        matching = [
            b for b in beats_with_windows
            if b[4].target_kind == "equation" and b[4].target_index == e_idx
        ]
        if matching:
            _seq, st, en, _ct, _cr = matching[0]
            hl_start = min(en - 100, st + max(60, (en - st) // 4)) if en - st > 240 else st
            overlays.append(
                (
                    hl_start,
                    en,
                    "highlight_equation",
                    CueContentReference(
                        target_kind="equation",
                        target_id=eq_id,
                        target_index=e_idx,
                        annotation_text=f"Highlighting {eq.label}"[:280],
                    ),
                    eq.interpretation[:1800] or eq.label,
                    eq_ref,
                )
            )

    # 2. Focus valid visual components sequentially when visual_demonstration exists
    if vis_id and catalog:
        vis_beats = [b for b in beats_with_windows if b[4].target_kind == "visual"]
        if vis_beats:
            _seq, vis_st, vis_en, _ct, _cr = vis_beats[0]
            window_start = vis_st
            window_end = max(vis_en, beats_with_windows[-1][2])
        else:
            window_start = beats_with_windows[0][1]
            window_end = beats_with_windows[-1][2]

        total_span = max(300, window_end - window_start)
        subset = catalog[:8]
        # Try matching sentence boundaries first when available so focus follows spoken concepts
        if boundaries and len(boundaries) >= 2:
            for cid, label_words in subset:
                tokens = [tok.lower() for tok in re.split(r"\W+", label_words) if len(tok) >= 2]
                matched_b: TTSBoundaryEvent | None = None
                for b in boundaries:
                    b_low = b.text.lower()
                    if any(tok in b_low for tok in tokens):
                        matched_b = b
                        break
                if matched_b is not None:
                    overlays.append(
                        (
                            max(window_start, matched_b.start_ms),
                            min(window_end, max(matched_b.start_ms + 120, matched_b.end_ms)),
                            "focus_component",
                            CueContentReference(
                                target_kind="visual_component",
                                target_id=cid,
                                visual_id=vis_id,
                                component_ids=[cid],
                                annotation_text=f"Inspect {label_words}"[:280],
                            ),
                            matched_b.text[:1800],
                            default_ref,
                        )
                    )

        # Guarantee deterministic sequential visual component focus if no boundary matched
        has_focus = any(ov[2] == "focus_component" for ov in overlays)
        if not has_focus:
            per = max(120, total_span // max(1, len(subset)))
            for idx, (cid, label_words) in enumerate(subset):
                s_ms = min(window_end - 80, window_start + idx * per)
                e_ms = min(window_end, max(s_ms + 80, s_ms + per - 20))
                if e_ms > s_ms:
                    overlays.append(
                        (
                            s_ms,
                            e_ms,
                            "focus_component",
                            CueContentReference(
                                target_kind="visual_component",
                                target_id=cid,
                                visual_id=vis_id,
                                component_ids=[cid],
                                annotation_text=f"Focus: {label_words}"[:280],
                            ),
                            None,
                            default_ref,
                        )
                    )

        # Show concise board annotation callout if visual has key_points
        if segment.visual_demonstration and segment.visual_demonstration.key_points:
            kp = segment.visual_demonstration.key_points[0]
            mid_st = min(window_end - 120, window_start + total_span // 5)
            mid_en = min(window_end, mid_st + max(120, total_span // 2))
            if mid_en > mid_st:
                overlays.append(
                    (
                        mid_st,
                        mid_en,
                        "show_annotation",
                        CueContentReference(
                            target_kind="visual",
                            target_id=vis_id,
                            visual_id=vis_id,
                            annotation_text=kp[:280],
                        ),
                        kp[:1800],
                        default_ref,
                    )
                )

    return overlays


def _validate_content_references(segment: LectureSegment, cues: list[TeachingCue]) -> None:
    """Strictly reject any cue referencing nonexistent equations, derivation steps, visuals, or components."""
    valid_eq_ids = {
        eq.equation_id or f"eq_idx_{idx}"
        for idx, eq in enumerate(segment.equations)
    }
    vis_id, catalog = _extract_visual_element_catalog(segment)
    valid_comp_ids = {cid for cid, _lbl in catalog}

    for cue in cues:
        ref = cue.content_ref
        if ref.target_kind == "equation":
            if ref.target_index is not None and ref.target_index >= len(segment.equations):
                raise TimelineValidationError(
                    f"Cue '{cue.cue_id}' references nonexistent equation index {ref.target_index}."
                )
            if ref.target_id and ref.target_id not in valid_eq_ids:
                raise TimelineValidationError(
                    f"Cue '{cue.cue_id}' references unknown equation '{ref.target_id}'."
                )
        elif ref.target_kind == "derivation_step":
            if ref.target_index is None or ref.target_index >= len(segment.derivation_steps):
                raise TimelineValidationError(
                    f"Cue '{cue.cue_id}' references nonexistent derivation step {ref.target_index}."
                )
        elif ref.target_kind == "worked_example_step":
            total = len(segment.worked_example.solution_steps) if segment.worked_example else 0
            if ref.target_index is None or ref.target_index >= total:
                raise TimelineValidationError(
                    f"Cue '{cue.cue_id}' references nonexistent worked example step {ref.target_index}."
                )
        elif ref.target_kind in ("visual", "visual_component"):
            if not vis_id or (ref.visual_id and ref.visual_id != vis_id):
                raise TimelineValidationError(
                    f"Cue '{cue.cue_id}' references nonexistent visual '{ref.visual_id}'."
                )
            for cid in ref.component_ids:
                if cid not in valid_comp_ids:
                    raise TimelineValidationError(
                        f"Cue '{cue.cue_id}' references unknown visual component '{cid}'."
                    )
        elif ref.target_kind == "checkpoint" and segment.checkpoint is None:
            raise TimelineValidationError(
                f"Cue '{cue.cue_id}' references checkpoint on non-checkpoint segment '{segment.id}'."
            )


class SyncTimelineService:
    """Generates, validates, caches, and tracks synchronized lecture timelines."""

    def __init__(
        self,
        *,
        settings: Settings,
        lecture_repository: LectureRepository,
        audio_repository: AudioRepository,
        whiteboard_repository: WhiteboardRepository,
        timeline_repository: TimelineRepository,
    ) -> None:
        self._settings = settings
        self._lecture_repository = lecture_repository
        self._audio_repository = audio_repository
        self._whiteboard_repository = whiteboard_repository
        self._timeline_repository = timeline_repository

    def _find_segment_with_section(
        self, lecture: Lecture, segment_id: str
    ) -> tuple[LectureSegment, bool]:
        for sec in lecture.sections:
            for idx, seg in enumerate(sec.segments):
                if seg.id == segment_id:
                    return seg, idx == len(sec.segments) - 1
        raise AudioNotFoundError(segment_id)

    def _resolve_audio_asset(
        self,
        *,
        segment_id: str,
        voice: str | None,
        style: str | None,
        speaking_rate: float | None,
    ) -> SegmentAudioMetadata | None:
        resolved_voice = (voice or self._settings.tts_default_voice).strip()
        resolved_style = (style or self._settings.tts_default_style).strip()
        resolved_rate = (
            float(speaking_rate)
            if speaking_rate is not None
            else float(self._settings.tts_default_rate)
        )
        cfg_hash = compute_voice_config_hash(
            voice=resolved_voice,
            style=resolved_style,
            speaking_rate=resolved_rate,
        )
        exact = self._audio_repository.find_cached_asset(
            segment_id=segment_id,
            part="main",
            voice_config_hash=cfg_hash,
        )
        if exact is not None:
            meta, storage_key = exact
            if self._audio_repository.is_file_valid(storage_key, meta.byte_size):
                return meta

        all_assets = self._audio_repository.list_segment_assets(segment_id)
        for meta, storage_key in all_assets:
            if meta.part == "main" and self._audio_repository.is_file_valid(storage_key, meta.byte_size):
                return meta
        return None

    def _compute_source_signature(
        self,
        *,
        lecture_id: str,
        segment: LectureSegment,
        audio_asset: SegmentAudioMetadata | None,
    ) -> str:
        payload = {
            "version": TIMELINE_VERSION,
            "lecture_id": lecture_id,
            "segment_id": segment.id,
            "body_hash": hashlib.sha256(segment.body.encode("utf-8")).hexdigest()[:16],
            "eq_count": len(segment.equations),
            "deriv_count": len(segment.derivation_steps),
            "visual_id": segment.visual_demonstration.visual_id if segment.visual_demonstration else None,
            "audio_asset_id": audio_asset.audio_id if audio_asset else "none",
            "audio_boundaries_count": len(audio_asset.boundaries) if audio_asset else 0,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:32]

    def _build_timeline_for_segment(
        self,
        *,
        lecture: Lecture,
        segment: LectureSegment,
        is_last_in_sec: bool,
        audio_asset: SegmentAudioMetadata | None,
    ) -> TeachingTimeline:
        beats = _build_structural_beats(segment, is_last_in_sec)
        if not beats:
            beats = [
                (
                    "narration",
                    CueContentReference(target_kind="segment", target_id=segment.id),
                    segment.heading,
                    segment.source_refs[0] if segment.source_refs else None,
                )
            ]

        boundaries: list[TTSBoundaryEvent] = []
        if audio_asset is not None:
            duration_ms = max(800, round(audio_asset.duration_seconds * 1000))
            boundaries = [b for b in audio_asset.boundaries if b.start_ms < duration_ms]
            if boundaries:
                alignment_method: TimelineAlignmentMethod = (
                    "provider_word_boundary"
                    if any(b.kind == "word" for b in boundaries)
                    else "provider_sentence_boundary"
                )
                alignment_confidence: TimelineConfidence = "high"
                sync_status: TimelineSyncStatus = "synced"
                alignment_note = (
                    f"Aligned using {len(boundaries)} provider-supplied "
                    f"{'word' if alignment_method == 'provider_word_boundary' else 'sentence'} boundaries."
                )
            else:
                alignment_method = "estimated_proportional"
                alignment_confidence = "estimated"
                sync_status = "estimated"
                alignment_note = (
                    "Estimated timing distributed proportionally by spoken segment duration; "
                    "word-level timestamps were unavailable on cached audio."
                )
        else:
            duration_ms = max(2000, int(segment.estimated_duration_seconds * 1000))
            alignment_method = "static_fallback"
            alignment_confidence = "estimated"
            sync_status = "missing_audio"
            alignment_note = (
                "No synthesized audio found for this segment; using fallback pacing estimate until audio is generated."
            )

        # Partition duration cleanly across primary structural beats
        raw_weights: list[int] = []
        for ctype, _cref, text_val, _sref in beats:
            if ctype in ("checkpoint_pause", "section_transition"):
                raw_weights.append(0)  # handled as short fixed tail window
            else:
                raw_weights.append(max(24, len(text_val or segment.heading)))

        has_tail_marker = beats[-1][0] in ("checkpoint_pause", "section_transition")
        tail_ms = min(650, max(250, duration_ms // 10)) if has_tail_marker else 0
        main_budget_ms = max(400, duration_ms - tail_ms)
        total_weight = max(1, sum(raw_weights))

        # Assign start/end times cleanly; refine with real sentence boundaries if available
        beats_with_windows: list[
            tuple[int, int, int, TeachingCueType, CueContentReference, str | None, SourceReference | None]
        ] = []
        cursor_ms = 0
        boundary_cursor = 0
        primary_indices = [i for i, b in enumerate(beats) if b[0] not in ("checkpoint_pause", "section_transition")]

        for b_pos, idx in enumerate(primary_indices):
            ctype, cref, text_val, sref = beats[idx]
            is_last_primary = b_pos == len(primary_indices) - 1

            if (
                boundaries
                and boundary_cursor < len(boundaries)
                and not is_last_primary
            ):
                # Allocate proportional block of real sentence boundaries to this structural beat
                remaining_beats = len(primary_indices) - b_pos
                remaining_boundaries = len(boundaries) - boundary_cursor
                take = max(1, round(remaining_boundaries / remaining_beats))
                chunk_boundaries = boundaries[boundary_cursor : boundary_cursor + take]
                boundary_cursor += len(chunk_boundaries)
                end_ms = min(main_budget_ms - (remaining_beats - 1) * 150, chunk_boundaries[-1].end_ms)
                end_ms = max(cursor_ms + 150, end_ms)
            elif is_last_primary:
                end_ms = main_budget_ms
            else:
                share = round((raw_weights[idx] / total_weight) * main_budget_ms)
                remaining_beats = len(primary_indices) - b_pos - 1
                end_ms = min(main_budget_ms - remaining_beats * 120, cursor_ms + max(120, share))
                end_ms = max(cursor_ms + 100, end_ms)

            beats_with_windows.append((idx, cursor_ms, end_ms, ctype, cref, text_val, sref))
            cursor_ms = end_ms

        if has_tail_marker:
            ctype, cref, text_val, sref = beats[-1]
            tail_start = min(duration_ms - 80, max(cursor_ms, duration_ms - tail_ms))
            beats_with_windows.append(
                (len(beats) - 1, tail_start, duration_ms, ctype, cref, text_val, sref)
            )

        # Build matching overlay highlights cleanly anchored to valid content targets
        overlay_tuples = _match_overlay_cues(
            segment=segment,
            beats_with_windows=[(i, st, en, ct, cr) for i, st, en, ct, cr, _t, _s in beats_with_windows],
            boundaries=boundaries,
        )

        # Merge primary and overlay events, sorting monotonically by start_ms while preserving primary order
        combined: list[
            tuple[int, int, int, TeachingCueType, CueContentReference, str | None, SourceReference | None]
        ] = []
        for idx, st, en, ct, cr, txt, sr in beats_with_windows:
            combined.append((st, 0, en, ct, cr, txt, sr))
        for st, en, ct, cr, txt, sr in overlay_tuples:
            bounded_st = max(0, min(duration_ms - 60, st))
            bounded_en = min(duration_ms, max(bounded_st + 60, en))
            combined.append((bounded_st, 1, bounded_en, ct, cr, txt, sr))

        combined.sort(key=lambda item: (item[0], item[1]))

        signature = self._compute_source_signature(
            lecture_id=lecture.id,
            segment=segment,
            audio_asset=audio_asset,
        )
        timeline_id = f"tl_{hashlib.sha1(f'{lecture.id}|{segment.id}|{TIMELINE_VERSION}'.encode()).hexdigest()[:16]}"

        ordered_cues: list[TeachingCue] = []
        for seq, (st, _prio, en, ctype, cref, txt, sr) in enumerate(combined):
            ordered_cues.append(
                TeachingCue(
                    cue_id=f"{timeline_id}_cue_{seq:03d}",
                    segment_id=segment.id,
                    sequence_number=seq,
                    start_ms=st,
                    end_ms=en,
                    cue_type=ctype,
                    content_ref=cref,
                    narration_text=txt,
                    source_ref=sr,
                )
            )

        _validate_content_references(segment, ordered_cues)

        return TeachingTimeline(
            timeline_id=timeline_id,
            lecture_id=lecture.id,
            segment_id=segment.id,
            audio_asset_id=audio_asset.audio_id if audio_asset else None,
            duration_ms=duration_ms,
            timeline_version=TIMELINE_VERSION,
            synchronization_status=sync_status,
            alignment_method=alignment_method,
            alignment_confidence=alignment_confidence,
            alignment_note=alignment_note,
            source_signature=signature,
            ordered_cues=ordered_cues,
            cached=False,
        )

    def generate_segment_timeline(
        self,
        *,
        lecture_id: str,
        segment_id: str,
        request: TimelineGenerateRequest | None = None,
    ) -> TeachingTimeline:
        req = request or TimelineGenerateRequest()
        lecture = self._lecture_repository.get_lecture(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)

        segment, is_last_in_sec = self._find_segment_with_section(lecture, segment_id)
        audio_asset = self._resolve_audio_asset(
            segment_id=segment.id,
            voice=req.voice,
            style=req.style,
            speaking_rate=req.speaking_rate,
        )
        target_signature = self._compute_source_signature(
            lecture_id=lecture.id,
            segment=segment,
            audio_asset=audio_asset,
        )

        if not req.force_regenerate:
            existing = self._timeline_repository.get_segment_timeline(lecture.id, segment.id)
            if existing is not None and existing.source_signature == target_signature:
                return existing

        built = self._build_timeline_for_segment(
            lecture=lecture,
            segment=segment,
            is_last_in_sec=is_last_in_sec,
            audio_asset=audio_asset,
        )
        return self._timeline_repository.save_timeline(built)

    def get_segment_timeline(self, *, lecture_id: str, segment_id: str) -> TeachingTimeline:
        lecture = self._lecture_repository.get_lecture(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)
        self._find_segment_with_section(lecture, segment_id)

        existing = self._timeline_repository.get_segment_timeline(lecture.id, segment_id)
        if existing is None:
            # Auto-build deterministically on demand so classroom sync always works smoothly
            return self.generate_segment_timeline(
                lecture_id=lecture.id,
                segment_id=segment_id,
                request=TimelineGenerateRequest(),
            )
        return existing

    def generate_lecture_timelines(
        self,
        *,
        lecture_id: str,
        request: TimelineGenerateRequest | None = None,
    ) -> LectureTimelineBundleResponse:
        req = request or TimelineGenerateRequest()
        lecture = self._lecture_repository.get_lecture(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)

        timelines: list[TeachingTimeline] = []
        results: list[TimelineJobItemResult] = []
        completed = 0
        failed = 0
        last_err: str | None = None

        segments = [seg for sec in lecture.sections for seg in sec.segments]
        for seg in segments:
            try:
                tl = self.generate_segment_timeline(
                    lecture_id=lecture.id,
                    segment_id=seg.id,
                    request=req,
                )
                timelines.append(tl)
                completed += 1
                results.append(
                    TimelineJobItemResult(
                        segment_id=seg.id,
                        timeline_id=tl.timeline_id,
                        status="cached" if tl.cached else "completed",
                        alignment_method=tl.alignment_method,
                    )
                )
            except Exception as exc:
                failed += 1
                err_msg = getattr(exc, "detail", None) or str(exc) or "Timeline generation failed"
                last_err = err_msg[:240]
                results.append(
                    TimelineJobItemResult(
                        segment_id=seg.id,
                        status="failed",
                        error_message=last_err,
                    )
                )

        job_status = (
            "completed"
            if failed == 0
            else ("partially_completed" if completed > 0 else "failed")
        )
        job = self._timeline_repository.save_job(
            job_id=f"tljob_{uuid.uuid4().hex[:16]}",
            lecture_id=lecture.id,
            document_id=lecture.document_id,
            status=job_status,
            total_segments=len(segments),
            completed_segments=completed,
            failed_segments=failed,
            error_message=last_err,
            results=results,
        )
        sync_progress = self._timeline_repository.get_sync_progress(lecture.id)
        return LectureTimelineBundleResponse(
            lecture_id=lecture.id,
            document_id=lecture.document_id,
            timelines=timelines,
            sync_progress=sync_progress,
            latest_job=job,
        )

    def get_lecture_timeline_bundle(self, lecture_id: str) -> LectureTimelineBundleResponse:
        lecture = self._lecture_repository.get_lecture(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)

        existing = {
            tl.segment_id: tl
            for tl in self._timeline_repository.list_lecture_timelines(lecture.id)
        }
        segments = [seg for sec in lecture.sections for seg in sec.segments]
        if len(existing) < len(segments):
            return self.generate_lecture_timelines(
                lecture_id=lecture.id,
                request=TimelineGenerateRequest(force_regenerate=False),
            )

        sync_progress = self._timeline_repository.get_sync_progress(lecture.id)
        latest_job = self._timeline_repository.get_latest_job(lecture.id)
        return LectureTimelineBundleResponse(
            lecture_id=lecture.id,
            document_id=lecture.document_id,
            timelines=[existing[s.id] for s in segments if s.id in existing],
            sync_progress=sync_progress,
            latest_job=latest_job,
        )

    def update_sync_progress(
        self, *, lecture_id: str, update: SyncProgressUpdateRequest
    ) -> SyncProgressState:
        lecture = self._lecture_repository.get_lecture(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)
        if update.current_segment_id:
            self._find_segment_with_section(lecture, update.current_segment_id)
        return self._timeline_repository.upsert_sync_progress(lecture.id, update)
