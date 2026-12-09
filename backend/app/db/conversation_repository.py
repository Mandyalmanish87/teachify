"""SQLite repository for Day 8 persistent tutoring conversations and ordered message turns."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from app.db.database import get_connection
from app.models.conversation import (
    ConversationDetail,
    ConversationMessage,
    ConversationStatus,
    ConversationSummary,
    ConversationTurnResponse,
    TutorStructuredMessage,
)
from app.models.lesson import SourceReference
from app.models.qa import TeachingMode


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConversationRepository:
    """Data-access layer for multi-turn tutoring conversations and messages in SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create_conversation(
        self,
        *,
        document_id: str,
        curriculum_id: str | None = None,
        lesson_id: str | None = None,
        topic_id: str | None = None,
        title: str,
        teaching_mode: TeachingMode = "step_by_step",
    ) -> ConversationDetail:
        conv_id = f"conv_{uuid4().hex[:14]}"
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO conversations (
                    id, document_id, curriculum_id, lesson_id, topic_id,
                    title, teaching_mode, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
                """,
                (
                    conv_id,
                    document_id,
                    curriculum_id,
                    lesson_id,
                    topic_id,
                    title.strip(),
                    teaching_mode,
                    now,
                    now,
                ),
            )
        detail = self.get_conversation(conv_id)
        assert detail is not None
        return detail

    def list_for_document(self, document_id: str) -> list[ConversationSummary]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT
                    c.*,
                    COUNT(m.id) AS message_count,
                    COALESCE(
                        (SELECT content FROM conversation_messages cm
                         WHERE cm.conversation_id = c.id
                         ORDER BY cm.sequence_number DESC LIMIT 1),
                        ''
                    ) AS last_message_preview
                FROM conversations c
                LEFT JOIN conversation_messages m ON m.conversation_id = c.id
                WHERE c.document_id = ?
                GROUP BY c.id
                ORDER BY c.updated_at DESC
                """,
                (document_id,),
            ).fetchall()
        return [self._row_to_summary(row) for row in rows]

    def get_conversation(self, conversation_id: str) -> ConversationDetail | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT
                    c.*,
                    COUNT(m.id) AS message_count,
                    COALESCE(
                        (SELECT content FROM conversation_messages cm
                         WHERE cm.conversation_id = c.id
                         ORDER BY cm.sequence_number DESC LIMIT 1),
                        ''
                    ) AS last_message_preview
                FROM conversations c
                LEFT JOIN conversation_messages m ON m.conversation_id = c.id
                WHERE c.id = ?
                GROUP BY c.id
                """,
                (conversation_id,),
            ).fetchone()
            if row is None:
                return None

            msg_rows = conn.execute(
                """
                SELECT * FROM conversation_messages
                WHERE conversation_id = ?
                ORDER BY sequence_number ASC
                """,
                (conversation_id,),
            ).fetchall()

        summary = self._row_to_summary(row)
        messages = [self._row_to_message(m) for m in msg_rows]
        return ConversationDetail(**summary.model_dump(), messages=messages)

    def update_conversation(
        self,
        conversation_id: str,
        *,
        title: str | None = None,
        teaching_mode: TeachingMode | None = None,
        status: ConversationStatus | None = None,
    ) -> ConversationSummary | None:
        now = _utc_now()
        updates: list[str] = ["updated_at = ?"]
        params: list[object] = [now]

        if title is not None:
            updates.append("title = ?")
            params.append(title.strip())
        if teaching_mode is not None:
            updates.append("teaching_mode = ?")
            params.append(teaching_mode)
        if status is not None:
            updates.append("status = ?")
            params.append(status)

        params.append(conversation_id)
        with get_connection(self.db_path) as conn:
            cursor = conn.execute(
                f"UPDATE conversations SET {', '.join(updates)} WHERE id = ?",
                tuple(params),
            )
            if cursor.rowcount == 0:
                return None

        detail = self.get_conversation(conversation_id)
        return ConversationSummary(**detail.model_dump(exclude={"messages"})) if detail else None

    def delete_conversation(self, conversation_id: str) -> bool:
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            return cursor.rowcount > 0

    def find_turn_by_client_request_id(
        self, *, conversation_id: str, client_request_id: str
    ) -> ConversationTurnResponse | None:
        if not client_request_id.strip():
            return None
        with get_connection(self.db_path) as conn:
            user_row = conn.execute(
                """
                SELECT * FROM conversation_messages
                WHERE conversation_id = ? AND client_request_id = ? AND role = 'user'
                LIMIT 1
                """,
                (conversation_id, client_request_id),
            ).fetchone()
            if user_row is None:
                return None
            assistant_row = conn.execute(
                """
                SELECT * FROM conversation_messages
                WHERE conversation_id = ? AND sequence_number = ? AND role = 'assistant'
                LIMIT 1
                """,
                (conversation_id, int(user_row["sequence_number"]) + 1),
            ).fetchone()
            if assistant_row is None:
                return None

        detail = self.get_conversation(conversation_id)
        if detail is None:
            return None
        summary = ConversationSummary(**detail.model_dump(exclude={"messages"}))
        return ConversationTurnResponse(
            conversation=summary,
            user_message=self._row_to_message(user_row),
            assistant_message=self._row_to_message(assistant_row),
            reused_duplicate=True,
        )

    def append_turn_atomic(
        self,
        *,
        conversation_id: str,
        user_content: str,
        teaching_mode: TeachingMode,
        assistant_content: str,
        structured_response: TutorStructuredMessage,
        citations: list[SourceReference],
        client_request_id: str | None = None,
        auto_title: str | None = None,
        active_lesson_id: str | None = None,
        active_topic_id: str | None = None,
    ) -> ConversationTurnResponse:
        now = _utc_now()
        user_id = f"msg_{uuid4().hex[:14]}"
        asst_id = f"msg_{uuid4().hex[:14]}"
        citations_json = json.dumps([ref.model_dump() for ref in citations])
        structured_json = structured_response.model_dump_json()

        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(sequence_number), 0) AS max_seq FROM conversation_messages WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
            next_seq = int(row["max_seq"]) + 1 if row else 1

            conn.execute(
                """
                INSERT INTO conversation_messages (
                    id, conversation_id, sequence_number, role, content, teaching_mode,
                    structured_response_json, citations_json, client_request_id, created_at
                ) VALUES (?, ?, ?, 'user', ?, ?, NULL, '[]', ?, ?)
                """,
                (
                    user_id,
                    conversation_id,
                    next_seq,
                    user_content,
                    teaching_mode,
                    client_request_id,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO conversation_messages (
                    id, conversation_id, sequence_number, role, content, teaching_mode,
                    structured_response_json, citations_json, client_request_id, created_at
                ) VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?, NULL, ?)
                """,
                (
                    asst_id,
                    conversation_id,
                    next_seq + 1,
                    assistant_content,
                    teaching_mode,
                    structured_json,
                    citations_json,
                    now,
                ),
            )

            updates = ["teaching_mode = ?", "updated_at = ?"]
            params: list[object] = [teaching_mode, now]
            if auto_title:
                updates.append("title = ?")
                params.append(auto_title[:120].strip())
            if active_lesson_id is not None:
                updates.append("lesson_id = COALESCE(lesson_id, ?)")
                params.append(active_lesson_id)
            if active_topic_id is not None:
                updates.append("topic_id = COALESCE(topic_id, ?)")
                params.append(active_topic_id)
            params.append(conversation_id)

            conn.execute(
                f"UPDATE conversations SET {', '.join(updates)} WHERE id = ?",
                tuple(params),
            )

            u_row = conn.execute(
                "SELECT * FROM conversation_messages WHERE id = ?", (user_id,)
            ).fetchone()
            a_row = conn.execute(
                "SELECT * FROM conversation_messages WHERE id = ?", (asst_id,)
            ).fetchone()

        detail = self.get_conversation(conversation_id)
        assert detail is not None and u_row is not None and a_row is not None
        summary = ConversationSummary(**detail.model_dump(exclude={"messages"}))
        return ConversationTurnResponse(
            conversation=summary,
            user_message=self._row_to_message(u_row),
            assistant_message=self._row_to_message(a_row),
            reused_duplicate=False,
        )

    def replace_last_assistant_message(
        self,
        *,
        conversation_id: str,
        target_message_id: str,
        user_message: ConversationMessage,
        teaching_mode: TeachingMode,
        assistant_content: str,
        structured_response: TutorStructuredMessage,
        citations: list[SourceReference],
    ) -> ConversationTurnResponse:
        now = _utc_now()
        citations_json = json.dumps([ref.model_dump() for ref in citations])
        structured_json = structured_response.model_dump_json()

        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE conversation_messages
                SET content = ?, teaching_mode = ?, structured_response_json = ?,
                    citations_json = ?, created_at = ?
                WHERE id = ? AND conversation_id = ? AND role = 'assistant'
                """,
                (
                    assistant_content,
                    teaching_mode,
                    structured_json,
                    citations_json,
                    now,
                    target_message_id,
                    conversation_id,
                ),
            )
            conn.execute(
                "UPDATE conversations SET teaching_mode = ?, updated_at = ? WHERE id = ?",
                (teaching_mode, now, conversation_id),
            )
            a_row = conn.execute(
                "SELECT * FROM conversation_messages WHERE id = ?", (target_message_id,)
            ).fetchone()

        detail = self.get_conversation(conversation_id)
        assert detail is not None and a_row is not None
        summary = ConversationSummary(**detail.model_dump(exclude={"messages"}))
        return ConversationTurnResponse(
            conversation=summary,
            user_message=user_message,
            assistant_message=self._row_to_message(a_row),
            reused_duplicate=False,
        )

    # ------------------------------------------------------------------
    # Row hydration helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_summary(row: sqlite3.Row) -> ConversationSummary:
        preview = str(row["last_message_preview"] or "").strip()
        if len(preview) > 120:
            preview = preview[:117].rstrip() + "..."
        return ConversationSummary(
            id=str(row["id"]),
            document_id=str(row["document_id"]),
            curriculum_id=row["curriculum_id"],
            lesson_id=row["lesson_id"],
            topic_id=row["topic_id"],
            title=str(row["title"]),
            teaching_mode=row["teaching_mode"],
            status=row["status"],
            message_count=int(row["message_count"]),
            last_message_preview=preview,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    @staticmethod
    def _row_to_message(row: sqlite3.Row) -> ConversationMessage:
        structured_raw = row["structured_response_json"]
        structured = (
            TutorStructuredMessage.model_validate_json(structured_raw)
            if structured_raw
            else None
        )
        raw_cites = json.loads(row["citations_json"] or "[]")
        citations = [SourceReference.model_validate(c) for c in raw_cites]
        return ConversationMessage(
            id=str(row["id"]),
            conversation_id=str(row["conversation_id"]),
            role=row["role"],
            content=str(row["content"]),
            teaching_mode=row["teaching_mode"],
            structured_response=structured,
            citations=citations,
            sequence_number=int(row["sequence_number"]),
            created_at=str(row["created_at"]),
        )
