"""Transactional SQLite repository for quizzes, questions, attempts, answers, and analytics."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from app.db.database import get_connection
from app.models.lesson import SourceReference
from app.models.quiz import (
    FillBlankSlot,
    QuestionExplanation,
    QuizAnswerKey,
    QuizAttemptSummary,
    QuizOption,
    QuizQuestionType,
    QuizSummary,
    SavedAnswerState,
    StoredQuizQuestion,
    StudentAnswerResponse,
)
from app.models.visuals import VisualComponentSpec


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return _utc_now().isoformat()


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def compute_remaining_seconds(
    *,
    status: str,
    expires_at: str | None,
    now: datetime | None = None,
) -> int | None:
    """Compute remaining server-authoritative countdown seconds."""
    if not expires_at:
        return None
    if status != "in_progress":
        return 0
    exp_dt = _parse_iso(expires_at)
    if exp_dt is None:
        return None
    current = now or _utc_now()
    delta = int((exp_dt - current).total_seconds())
    return max(0, delta)


class QuizRepository:
    """SQLite persistence layer for the Day 16 Quiz Engine."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def save_quiz(
        self,
        *,
        quiz: QuizSummary,
        questions: list[StoredQuizQuestion],
        source_signature: str,
    ) -> QuizSummary:
        """Persist a quiz and all validated questions inside a single SQLite transaction."""
        now = quiz.updated_at or _utc_now_iso()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO quizzes (
                    id, document_id, curriculum_id, lesson_id, lecture_id, topic_ids_json,
                    title, description, preset, scope, difficulty, default_mode,
                    question_count, total_points, time_limit_seconds,
                    negative_marking_enabled, negative_marking_fraction,
                    randomize_question_order, randomize_option_order,
                    question_types_json, focus_prompt, source_signature, status,
                    provider, model, generation_note, created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    description = excluded.description,
                    question_count = excluded.question_count,
                    total_points = excluded.total_points,
                    question_types_json = excluded.question_types_json,
                    status = excluded.status,
                    provider = excluded.provider,
                    model = excluded.model,
                    generation_note = excluded.generation_note,
                    updated_at = excluded.updated_at
                """,
                (
                    quiz.id,
                    quiz.document_id,
                    quiz.curriculum_id,
                    quiz.lesson_id,
                    quiz.lecture_id,
                    json.dumps(quiz.topic_ids),
                    quiz.title,
                    quiz.description,
                    quiz.preset,
                    quiz.scope,
                    quiz.difficulty,
                    quiz.default_mode,
                    len(questions),
                    round(sum(q.points for q in questions), 2),
                    quiz.time_limit_seconds,
                    int(quiz.negative_marking_enabled),
                    quiz.negative_marking_fraction,
                    int(quiz.randomize_question_order),
                    int(quiz.randomize_option_order),
                    json.dumps(quiz.question_types),
                    quiz.focus_prompt,
                    source_signature,
                    quiz.status,
                    quiz.provider,
                    quiz.model,
                    quiz.generation_note,
                    quiz.created_at or now,
                    now,
                ),
            )
            conn.execute("DELETE FROM quiz_questions WHERE quiz_id = ?", (quiz.id,))
            for idx, q in enumerate(questions):
                conn.execute(
                    """
                    INSERT INTO quiz_questions (
                        id, quiz_id, order_index, question_type, difficulty,
                        points, negative_points, prompt, prompt_latex,
                        visual_component_json, topic_id, topic_title,
                        concept_ids_json, equation_ids_json, options_json,
                        blanks_json, hint, answer_key_json, explanation_json,
                        source_refs_json, lecture_id, lecture_segment_id,
                        question_hash, created_at
                    ) VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                    """,
                    (
                        q.id,
                        quiz.id,
                        idx,
                        q.question_type,
                        q.difficulty,
                        q.points,
                        q.negative_points,
                        q.prompt,
                        q.prompt_latex,
                        q.visual_component.model_dump_json() if q.visual_component else None,
                        q.topic_id,
                        q.topic_title,
                        json.dumps(q.concept_ids),
                        json.dumps(q.equation_ids),
                        json.dumps([opt.model_dump() for opt in q.options]),
                        json.dumps([b.model_dump() for b in q.blanks]),
                        q.hint,
                        q.answer_key.model_dump_json(),
                        q.explanation.model_dump_json(),
                        json.dumps([sr.model_dump() for sr in q.source_refs]),
                        q.lecture_id,
                        q.lecture_segment_id,
                        q.question_hash,
                        q.created_at or now,
                    ),
                )
        return self.get_quiz_summary(quiz.id) or quiz

    def find_cached_quiz_by_signature(
        self, document_id: str, source_signature: str
    ) -> str | None:
        """Return existing ready quiz ID matching configuration & content signature."""
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT id FROM quizzes
                WHERE document_id = ? AND source_signature = ? AND status = 'ready'
                ORDER BY created_at DESC LIMIT 1
                """,
                (document_id, source_signature),
            ).fetchone()
            return str(row["id"]) if row else None

    def get_quiz_summary(self, quiz_id: str) -> QuizSummary | None:
        """Return one quiz summary with real attempt rollups."""
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
            if row is None:
                return None
            return self._row_to_quiz_summary(conn, row)

    def list_quizzes_for_document(self, document_id: str) -> list[QuizSummary]:
        """List all quizzes belonging to a document ordered newest-first."""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM quizzes
                WHERE document_id = ?
                ORDER BY created_at DESC
                """,
                (document_id,),
            ).fetchall()
            return [self._row_to_quiz_summary(conn, row) for row in rows]

    def get_quiz_with_questions(
        self, quiz_id: str
    ) -> tuple[QuizSummary, list[StoredQuizQuestion], list[QuizAttemptSummary]] | None:
        """Load full stored quiz, questions (internal), and attempt summaries."""
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
            if row is None:
                return None
            summary = self._row_to_quiz_summary(conn, row)
            q_rows = conn.execute(
                """
                SELECT * FROM quiz_questions
                WHERE quiz_id = ?
                ORDER BY order_index ASC
                """,
                (quiz_id,),
            ).fetchall()
            questions = [self._row_to_stored_question(r) for r in q_rows]
            a_rows = conn.execute(
                """
                SELECT * FROM quiz_attempts
                WHERE quiz_id = ?
                ORDER BY started_at DESC
                """,
                (quiz_id,),
            ).fetchall()
            attempts = [self._row_to_attempt_summary(conn, a) for a in a_rows]
            return summary, questions, attempts

    def delete_quiz(self, quiz_id: str) -> bool:
        """Delete a quiz cleanly (cascades questions, attempts, and answers)."""
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM quizzes WHERE id = ?", (quiz_id,))
            return cursor.rowcount > 0

    def create_attempt(
        self,
        *,
        attempt_id: str,
        quiz_id: str,
        document_id: str,
        mode: str,
        question_order: list[str],
        option_orders: dict[str, list[str]],
        time_limit_seconds: int | None,
        started_at: str,
        expires_at: str | None,
        max_score: float,
        parent_attempt_id: str | None = None,
        retry_filter: str = "all",
    ) -> QuizAttemptSummary:
        """Persist a newly started attempt."""
        now = started_at
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO quiz_attempts (
                    id, quiz_id, document_id, mode, status,
                    parent_attempt_id, retry_filter,
                    question_order_json, option_orders_json,
                    time_limit_seconds, started_at, expires_at,
                    submitted_at, elapsed_seconds, score, max_score,
                    accuracy_percent, correct_count, partial_count,
                    wrong_count, unanswered_count, negative_deductions,
                    auto_submitted, created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, 'in_progress', ?, ?, ?, ?, ?, ?, ?, NULL, 0,
                    NULL, ?, NULL, 0, 0, 0, ?, 0.0, 0, ?, ?
                )
                """,
                (
                    attempt_id,
                    quiz_id,
                    document_id,
                    mode,
                    parent_attempt_id,
                    retry_filter,
                    json.dumps(question_order),
                    json.dumps(option_orders),
                    time_limit_seconds,
                    started_at,
                    expires_at,
                    max_score,
                    len(question_order),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM quiz_attempts WHERE id = ?", (attempt_id,)).fetchone()
            assert row is not None
            return self._row_to_attempt_summary(conn, row)

    def get_attempt_bundle(
        self, attempt_id: str
    ) -> tuple[
        QuizSummary,
        QuizAttemptSummary,
        list[StoredQuizQuestion],
        dict[str, list[str]],
        dict[str, dict[str, Any]],
    ] | None:
        """Load attempt, owning quiz, ordered subset of stored questions, option orders, and saved answers."""
        with get_connection(self.db_path) as conn:
            a_row = conn.execute(
                "SELECT * FROM quiz_attempts WHERE id = ?", (attempt_id,)
            ).fetchone()
            if a_row is None:
                return None
            q_row = conn.execute(
                "SELECT * FROM quizzes WHERE id = ?", (a_row["quiz_id"],)
            ).fetchone()
            if q_row is None:
                return None

            quiz_summary = self._row_to_quiz_summary(conn, q_row)
            attempt_summary = self._row_to_attempt_summary(conn, a_row)

            qq_rows = conn.execute(
                "SELECT * FROM quiz_questions WHERE quiz_id = ? ORDER BY order_index ASC",
                (quiz_summary.id,),
            ).fetchall()
            all_by_id = {r["id"]: self._row_to_stored_question(r) for r in qq_rows}

            question_order = json.loads(a_row["question_order_json"] or "[]")
            if question_order:
                ordered_questions = [all_by_id[qid] for qid in question_order if qid in all_by_id]
            else:
                ordered_questions = list(all_by_id.values())

            option_orders = json.loads(a_row["option_orders_json"] or "{}")

            ans_rows = conn.execute(
                "SELECT * FROM quiz_answers WHERE attempt_id = ?",
                (attempt_id,),
            ).fetchall()
            saved_answers: dict[str, dict[str, Any]] = {}
            for r in ans_rows:
                saved_answers[str(r["question_id"])] = dict(r)
            return quiz_summary, attempt_summary, ordered_questions, option_orders, saved_answers

    def upsert_answer(
        self,
        *,
        answer_id: str,
        attempt_id: str,
        question_id: str,
        response: StudentAnswerResponse,
        flagged_for_review: bool,
        checked_in_practice: bool,
        is_correct: bool | None,
        is_partial: bool,
        earned_points: float | None,
        grading_method: str,
        grading_feedback: str,
        time_spent_seconds: int,
        answered_at: str | None,
    ) -> dict[str, Any]:
        """Insert or update a student answer row inside an active attempt."""
        now = _utc_now_iso()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO quiz_answers (
                    id, attempt_id, question_id, response_json,
                    flagged_for_review, checked_in_practice, is_correct,
                    is_partial, earned_points, grading_method, grading_feedback,
                    time_spent_seconds, answered_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(attempt_id, question_id) DO UPDATE SET
                    response_json = excluded.response_json,
                    flagged_for_review = excluded.flagged_for_review,
                    checked_in_practice = excluded.checked_in_practice,
                    is_correct = excluded.is_correct,
                    is_partial = excluded.is_partial,
                    earned_points = excluded.earned_points,
                    grading_method = excluded.grading_method,
                    grading_feedback = excluded.grading_feedback,
                    time_spent_seconds = excluded.time_spent_seconds,
                    answered_at = COALESCE(excluded.answered_at, quiz_answers.answered_at),
                    updated_at = excluded.updated_at
                """,
                (
                    answer_id,
                    attempt_id,
                    question_id,
                    response.model_dump_json(),
                    int(flagged_for_review),
                    int(checked_in_practice),
                    None if is_correct is None else int(is_correct),
                    int(is_partial),
                    earned_points,
                    grading_method,
                    grading_feedback,
                    time_spent_seconds,
                    answered_at,
                    now,
                ),
            )
            conn.execute(
                "UPDATE quiz_attempts SET updated_at = ? WHERE id = ?",
                (now, attempt_id),
            )
            row = conn.execute(
                "SELECT * FROM quiz_answers WHERE attempt_id = ? AND question_id = ?",
                (attempt_id, question_id),
            ).fetchone()
            assert row is not None
            return dict(row)

    def finalize_attempt_with_grades(
        self,
        *,
        attempt_id: str,
        status: str,
        submitted_at: str,
        elapsed_seconds: int,
        score: float,
        max_score: float,
        accuracy_percent: float,
        correct_count: int,
        partial_count: int,
        wrong_count: int,
        unanswered_count: int,
        negative_deductions: float,
        auto_submitted: bool,
        graded_answers: list[dict[str, Any]],
    ) -> QuizAttemptSummary:
        """Persist final per-question grades and finalized attempt rollup atomically."""
        with get_connection(self.db_path) as conn:
            for g in graded_answers:
                conn.execute(
                    """
                    INSERT INTO quiz_answers (
                        id, attempt_id, question_id, response_json,
                        flagged_for_review, checked_in_practice, is_correct,
                        is_partial, earned_points, grading_method, grading_feedback,
                        time_spent_seconds, answered_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(attempt_id, question_id) DO UPDATE SET
                        is_correct = excluded.is_correct,
                        is_partial = excluded.is_partial,
                        earned_points = excluded.earned_points,
                        grading_method = excluded.grading_method,
                        grading_feedback = excluded.grading_feedback,
                        updated_at = excluded.updated_at
                    """,
                    (
                        g["answer_id"],
                        attempt_id,
                        g["question_id"],
                        g["response_json"],
                        int(g["flagged_for_review"]),
                        int(g["checked_in_practice"]),
                        None if g["is_correct"] is None else int(g["is_correct"]),
                        int(g["is_partial"]),
                        g["earned_points"],
                        g["grading_method"],
                        g["grading_feedback"],
                        g["time_spent_seconds"],
                        g["answered_at"],
                        submitted_at,
                    ),
                )

            conn.execute(
                """
                UPDATE quiz_attempts SET
                    status = ?,
                    submitted_at = ?,
                    elapsed_seconds = ?,
                    score = ?,
                    max_score = ?,
                    accuracy_percent = ?,
                    correct_count = ?,
                    partial_count = ?,
                    wrong_count = ?,
                    unanswered_count = ?,
                    negative_deductions = ?,
                    auto_submitted = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    submitted_at,
                    elapsed_seconds,
                    score,
                    max_score,
                    accuracy_percent,
                    correct_count,
                    partial_count,
                    wrong_count,
                    unanswered_count,
                    negative_deductions,
                    int(auto_submitted),
                    submitted_at,
                    attempt_id,
                ),
            )
            row = conn.execute("SELECT * FROM quiz_attempts WHERE id = ?", (attempt_id,)).fetchone()
            assert row is not None
            return self._row_to_attempt_summary(conn, row)

    def get_document_analytics_rows(
        self, document_id: str
    ) -> tuple[int, list[QuizAttemptSummary], list[dict[str, Any]]]:
        """Return total quizzes, finalized attempts, and joined question+answer mastery rows."""
        with get_connection(self.db_path) as conn:
            quiz_count_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM quizzes WHERE document_id = ?",
                (document_id,),
            ).fetchone()
            total_quizzes = int(quiz_count_row["cnt"] if quiz_count_row else 0)

            attempt_rows = conn.execute(
                """
                SELECT * FROM quiz_attempts
                WHERE document_id = ? AND status IN ('submitted', 'expired')
                ORDER BY submitted_at DESC, started_at DESC
                """,
                (document_id,),
            ).fetchall()
            completed_attempts = [self._row_to_attempt_summary(conn, r) for r in attempt_rows]

            graded_rows = conn.execute(
                """
                SELECT
                    qa.id AS attempt_id,
                    qq.id AS question_id,
                    qq.topic_id,
                    qq.topic_title,
                    qq.difficulty,
                    qq.points AS max_points,
                    ans.is_correct,
                    ans.is_partial,
                    ans.earned_points,
                    ans.grading_method
                FROM quiz_attempts qa
                JOIN quiz_answers ans ON ans.attempt_id = qa.id
                JOIN quiz_questions qq ON qq.id = ans.question_id
                WHERE qa.document_id = ? AND qa.status IN ('submitted', 'expired')
                """,
                (document_id,),
            ).fetchall()
            return total_quizzes, completed_attempts, [dict(r) for r in graded_rows]

    def _row_to_quiz_summary(self, conn: Any, row: Any) -> QuizSummary:
        attempt_rows = conn.execute(
            """
            SELECT * FROM quiz_attempts
            WHERE quiz_id = ?
            ORDER BY started_at DESC
            """,
            (row["id"],),
        ).fetchall()
        attempts = [self._row_to_attempt_summary(conn, a) for a in attempt_rows]
        accuracies = [a.accuracy_percent for a in attempts if a.accuracy_percent is not None]
        raw_types: list[QuizQuestionType] = json.loads(row["question_types_json"] or "[]")
        return QuizSummary(
            id=str(row["id"]),
            document_id=str(row["document_id"]),
            curriculum_id=row["curriculum_id"],
            lesson_id=row["lesson_id"],
            lecture_id=row["lecture_id"],
            topic_ids=json.loads(row["topic_ids_json"] or "[]"),
            title=str(row["title"]),
            description=str(row["description"] or ""),
            preset=row["preset"],
            scope=row["scope"],
            difficulty=row["difficulty"],
            default_mode=row["default_mode"],
            question_count=int(row["question_count"]),
            total_points=float(row["total_points"]),
            time_limit_seconds=row["time_limit_seconds"],
            negative_marking_enabled=bool(row["negative_marking_enabled"]),
            negative_marking_fraction=float(row["negative_marking_fraction"]),
            randomize_question_order=bool(row["randomize_question_order"]),
            randomize_option_order=bool(row["randomize_option_order"]),
            question_types=raw_types,
            focus_prompt=str(row["focus_prompt"] or ""),
            status=row["status"],
            provider=str(row["provider"] or ""),
            model=str(row["model"] or ""),
            generation_note=str(row["generation_note"] or ""),
            attempt_count=len(attempts),
            latest_attempt=attempts[0] if attempts else None,
            best_accuracy_percent=max(accuracies) if accuracies else None,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def _row_to_stored_question(self, row: Any) -> StoredQuizQuestion:
        raw_visual = row["visual_component_json"]
        visual = VisualComponentSpec.model_validate_json(raw_visual) if raw_visual else None
        options = [QuizOption.model_validate(item) for item in json.loads(row["options_json"] or "[]")]
        blanks = [FillBlankSlot.model_validate(item) for item in json.loads(row["blanks_json"] or "[]")]
        answer_key = QuizAnswerKey.model_validate_json(row["answer_key_json"])
        explanation = QuestionExplanation.model_validate_json(row["explanation_json"])
        source_refs = [
            SourceReference.model_validate(sr) for sr in json.loads(row["source_refs_json"] or "[]")
        ]
        return StoredQuizQuestion(
            id=str(row["id"]),
            quiz_id=str(row["quiz_id"]),
            order_index=int(row["order_index"]),
            question_type=row["question_type"],
            difficulty=row["difficulty"],
            points=float(row["points"]),
            negative_points=float(row["negative_points"]),
            prompt=str(row["prompt"]),
            prompt_latex=row["prompt_latex"],
            visual_component=visual,
            topic_id=row["topic_id"],
            topic_title=str(row["topic_title"] or ""),
            concept_ids=json.loads(row["concept_ids_json"] or "[]"),
            equation_ids=json.loads(row["equation_ids_json"] or "[]"),
            options=options,
            blanks=blanks,
            hint=str(row["hint"] or ""),
            answer_key=answer_key,
            explanation=explanation,
            source_refs=source_refs,
            lecture_id=row["lecture_id"],
            lecture_segment_id=row["lecture_segment_id"],
            question_hash=str(row["question_hash"] or ""),
            created_at=str(row["created_at"]),
        )

    def _row_to_attempt_summary(self, conn: Any, row: Any) -> QuizAttemptSummary:
        question_ids = json.loads(row["question_order_json"] or "[]")
        ans_rows = conn.execute(
            "SELECT response_json, flagged_for_review FROM quiz_answers WHERE attempt_id = ?",
            (row["id"],),
        ).fetchall()
        answered_count = 0
        flagged_count = 0
        for a in ans_rows:
            if a["flagged_for_review"]:
                flagged_count += 1
            resp = StudentAnswerResponse.model_validate_json(a["response_json"] or "{}")
            if resp.has_content():
                answered_count += 1

        is_final = row["status"] in ("submitted", "expired")
        is_assessment_active = row["mode"] == "assessment" and not is_final
        return QuizAttemptSummary(
            id=str(row["id"]),
            quiz_id=str(row["quiz_id"]),
            document_id=str(row["document_id"]),
            mode=row["mode"],
            status=row["status"],
            parent_attempt_id=row["parent_attempt_id"],
            retry_filter=row["retry_filter"],
            question_ids=question_ids,
            time_limit_seconds=row["time_limit_seconds"],
            started_at=str(row["started_at"]),
            expires_at=row["expires_at"],
            remaining_seconds=compute_remaining_seconds(
                status=str(row["status"]),
                expires_at=row["expires_at"],
            ),
            submitted_at=row["submitted_at"],
            elapsed_seconds=int(row["elapsed_seconds"] or 0),
            score=None if is_assessment_active else row["score"],
            max_score=float(row["max_score"] or 0.0),
            accuracy_percent=None if is_assessment_active else row["accuracy_percent"],
            correct_count=0 if is_assessment_active else int(row["correct_count"] or 0),
            partial_count=0 if is_assessment_active else int(row["partial_count"] or 0),
            wrong_count=0 if is_assessment_active else int(row["wrong_count"] or 0),
            unanswered_count=len(question_ids)
            if is_assessment_active
            else int(row["unanswered_count"] or 0),
            negative_deductions=0.0
            if is_assessment_active
            else float(row["negative_deductions"] or 0.0),
            auto_submitted=bool(row["auto_submitted"]),
            answered_count=answered_count,
            flagged_count=flagged_count,
        )


def build_saved_answer_state(
    *,
    raw_row: dict[str, Any] | None,
    question: StoredQuizQuestion,
    mode: str,
    attempt_status: str,
) -> SavedAnswerState:
    """Project an answer DB row while strictly hiding grading & answers in active assessment."""
    if raw_row is None:
        return SavedAnswerState(
            question_id=question.id,
            response=StudentAnswerResponse(),
            flagged_for_review=False,
            checked_in_practice=False,
            has_answer=False,
            time_spent_seconds=0,
            answered_at=None,
            updated_at=_utc_now_iso(),
        )

    resp = StudentAnswerResponse.model_validate_json(raw_row["response_json"] or "{}")
    is_final = attempt_status in ("submitted", "expired")
    reveal_feedback = is_final or (mode == "practice" and bool(raw_row["checked_in_practice"]))

    if not reveal_feedback:
        return SavedAnswerState(
            question_id=question.id,
            response=resp,
            flagged_for_review=bool(raw_row["flagged_for_review"]),
            checked_in_practice=False,
            has_answer=resp.has_content(),
            time_spent_seconds=int(raw_row["time_spent_seconds"] or 0),
            answered_at=raw_row["answered_at"],
            updated_at=str(raw_row["updated_at"]),
        )

    return SavedAnswerState(
        question_id=question.id,
        response=resp,
        flagged_for_review=bool(raw_row["flagged_for_review"]),
        checked_in_practice=bool(raw_row["checked_in_practice"]),
        has_answer=resp.has_content(),
        time_spent_seconds=int(raw_row["time_spent_seconds"] or 0),
        answered_at=raw_row["answered_at"],
        updated_at=str(raw_row["updated_at"]),
        is_correct=None if raw_row["is_correct"] is None else bool(raw_row["is_correct"]),
        is_partial=bool(raw_row["is_partial"]),
        earned_points=raw_row["earned_points"],
        grading_method=raw_row["grading_method"] or None,
        grading_feedback=raw_row["grading_feedback"] or None,
        answer_key=question.answer_key,
        explanation=question.explanation,
    )
