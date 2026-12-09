"""Day 8 Interactive Classroom Tutor service coordinating multi-turn context and persistence."""

import asyncio
from collections.abc import Sequence

from app.core.exceptions import (
    ConversationNotFoundError,
    DocumentNotFoundError,
    EmptyConversationRegenerateError,
)
from app.db.conversation_repository import ConversationRepository
from app.db.curriculum_repository import CurriculumRepository
from app.db.document_repository import DocumentRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.db.lesson_repository import LessonRepository
from app.models.conversation import (
    ConversationCreateRequest,
    ConversationDeleteResponse,
    ConversationDetail,
    ConversationMessage,
    ConversationMessageCreateRequest,
    ConversationSummary,
    ConversationTurnResponse,
    ConversationUpdateRequest,
    TutorStructuredMessage,
)
from app.models.qa import (
    ConversationTurn,
    GroundedAnswerRequest,
    GroundedAnswerResponse,
    TeachingMode,
)
from app.services.grounded_qa import GroundedQAService


def _default_conversation_title(doc_title: str, lesson_title: str = "") -> str:
    if lesson_title:
        return f"{lesson_title[:70]}"
    return f"{doc_title[:60]} · Tutor Chat"


def _summarize_assistant_turn(msg: ConversationMessage) -> str:
    """Render concise assistant turn (steps, equations, and verified evidence IDs) for follow-up context."""
    parts = [msg.content.strip()]
    if msg.structured_response:
        st = msg.structured_response
        if st.steps:
            numbered = " ".join(f"Step {i + 1}: {step}" for i, step in enumerate(st.steps[:5]))
            parts.append(f"[Previous Steps: {numbered}]")
        if st.equations:
            eq_str = "; ".join(f"{e.label}: {e.latex}" for e in st.equations[:3])
            parts.append(f"[Equations: {eq_str}]")
        if st.claims:
            ev_notes = "; ".join(
                f"{','.join(cl.evidence_ids)}: {cl.claim_text[:90]}"
                for cl in st.claims[:3]
                if cl.evidence_ids
            )
            if ev_notes:
                parts.append(f"[Cited Passages: {ev_notes}]")
    return "\n".join(p for p in parts if p)


def _to_structured_tutor_message(answer: GroundedAnswerResponse) -> TutorStructuredMessage:
    return TutorStructuredMessage(
        grounding_status=answer.grounding_status,
        evidence_status=answer.evidence_status,
        evidence_status_explanation=answer.evidence_status_explanation,
        teaching_mode=answer.teaching_mode,
        main_explanation=answer.main_explanation,
        claims=answer.claims,
        steps=answer.steps,
        supplementary_explanation=answer.supplementary_explanation,
        document_evidence_summary=answer.document_evidence_summary,
        key_concepts=answer.key_concepts,
        equations=answer.equations,
        examples=answer.examples,
        key_takeaways=answer.key_takeaways,
        check_question=answer.check_question,
        follow_up_resolution=answer.follow_up_resolution,
        follow_up_suggestions=answer.follow_up_suggestions,
        retrieval=answer.retrieval,
        provider=answer.provider,
        model=answer.model,
        latency_ms=answer.latency_ms,
        fallback_used=answer.fallback_used,
    )


class ConversationTutorService:
    """Orchestrates persistent multi-turn conversations anchored to documents, curricula, and topics."""

    def __init__(
        self,
        *,
        document_repository: DocumentRepository,
        conversation_repository: ConversationRepository,
        grounded_qa_service: GroundedQAService,
        curriculum_repository: CurriculumRepository | None = None,
        knowledge_repository: KnowledgeRepository | None = None,
        lesson_repository: LessonRepository | None = None,
    ) -> None:
        self.document_repository = document_repository
        self.conversation_repository = conversation_repository
        self.grounded_qa_service = grounded_qa_service
        self.curriculum_repository = curriculum_repository
        self.knowledge_repository = knowledge_repository
        self.lesson_repository = lesson_repository
        self._locks: dict[str, asyncio.Lock] = {}

    def _get_lock(self, conversation_id: str) -> asyncio.Lock:
        lock = self._locks.get(conversation_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[conversation_id] = lock
        return lock

    def create_conversation(self, request: ConversationCreateRequest) -> ConversationDetail:
        doc = self.document_repository.get_document(request.document_id)
        if doc is None:
            raise DocumentNotFoundError(request.document_id)

        doc_title = doc.metadata.title or doc.filename
        lesson_title = ""
        if request.lesson_id and request.curriculum_id and self.curriculum_repository is not None:
            detail = self.curriculum_repository.get_lesson_detail(
                curriculum_id=request.curriculum_id, lesson_id=request.lesson_id
            )
            if detail and detail.document_id == request.document_id:
                lesson_title = detail.lesson.title
        elif request.lesson_id and self.lesson_repository is not None:
            lp = self.lesson_repository.get_lesson(request.lesson_id)
            if lp and lp.document_id == request.document_id:
                lesson_title = lp.subject

        title = request.title.strip() or _default_conversation_title(doc_title, lesson_title)
        return self.conversation_repository.create_conversation(
            document_id=request.document_id,
            curriculum_id=request.curriculum_id,
            lesson_id=request.lesson_id,
            topic_id=request.topic_id,
            title=title,
            teaching_mode=request.teaching_mode,
        )

    def list_document_conversations(self, document_id: str) -> list[ConversationSummary]:
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)
        return self.conversation_repository.list_for_document(document_id)

    def get_conversation(self, conversation_id: str) -> ConversationDetail:
        conv = self.conversation_repository.get_conversation(conversation_id)
        if conv is None:
            raise ConversationNotFoundError(conversation_id)
        return conv

    def update_conversation(
        self, conversation_id: str, request: ConversationUpdateRequest
    ) -> ConversationSummary:
        updated = self.conversation_repository.update_conversation(
            conversation_id,
            title=request.title,
            teaching_mode=request.teaching_mode,
            status=request.status,
        )
        if updated is None:
            raise ConversationNotFoundError(conversation_id)
        return updated

    def delete_conversation(self, conversation_id: str) -> ConversationDeleteResponse:
        deleted = self.conversation_repository.delete_conversation(conversation_id)
        if not deleted:
            raise ConversationNotFoundError(conversation_id)
        return ConversationDeleteResponse(conversation_id=conversation_id, deleted=True)

    async def send_message(
        self,
        conversation_id: str,
        request: ConversationMessageCreateRequest,
    ) -> ConversationTurnResponse:
        lock = self._get_lock(conversation_id)
        async with lock:
            conv = self.conversation_repository.get_conversation(conversation_id)
            if conv is None:
                raise ConversationNotFoundError(conversation_id)

            # Duplicate-submission protection: return previously completed turn cleanly.
            if request.client_request_id:
                existing_turn = self.conversation_repository.find_turn_by_client_request_id(
                    conversation_id=conversation_id,
                    client_request_id=request.client_request_id,
                )
                if existing_turn is not None:
                    return existing_turn

            effective_mode: TeachingMode = request.teaching_mode or conv.teaching_mode
            lesson_ctx, priority_pages = self._resolve_pedagogical_context(
                conv=conv,
                override_lesson_id=request.lesson_id,
                override_topic_id=request.topic_id,
                prior_messages=conv.messages,
            )
            history = self._build_history_turns(conv.messages)

            merged_priority_pages = list(priority_pages)
            if request.lecture_context and request.lecture_context.source_pages:
                for p in request.lecture_context.source_pages:
                    if p not in merged_priority_pages:
                        merged_priority_pages.insert(0, p)

            qa_req = GroundedAnswerRequest(
                document_id=conv.document_id,
                question=request.content,
                lesson_id=request.lesson_id or conv.lesson_id,
                topic_id=request.topic_id or conv.topic_id,
                teaching_mode=effective_mode,
                page_constraints=request.page_constraints,
                conversation_history=history,
                whiteboard_context=request.whiteboard_context,
                lecture_context=request.lecture_context,
            )
            answer = await self.grounded_qa_service.answer_question(
                qa_req,
                lesson_context_override=lesson_ctx,
                priority_pages=merged_priority_pages,
            )

            # Generate a clean semantic title from the first question if still using a generic name.
            auto_title: str | None = None
            if len(conv.messages) == 0 and ("· Tutor Chat" in conv.title or conv.title == "New Study Chat"):
                raw = request.content.strip().rstrip("?!.")
                auto_title = raw[:64] + ("…" if len(raw) > 64 else "")

            structured = _to_structured_tutor_message(answer)
            return self.conversation_repository.append_turn_atomic(
                conversation_id=conversation_id,
                user_content=request.content,
                teaching_mode=effective_mode,
                assistant_content=answer.main_explanation,
                structured_response=structured,
                citations=answer.source_refs,
                client_request_id=request.client_request_id,
                auto_title=auto_title,
                active_lesson_id=request.lesson_id,
                active_topic_id=request.topic_id,
            )

    async def regenerate_last_response(
        self,
        conversation_id: str,
        *,
        teaching_mode: TeachingMode | None = None,
    ) -> ConversationTurnResponse:
        lock = self._get_lock(conversation_id)
        async with lock:
            conv = self.conversation_repository.get_conversation(conversation_id)
            if conv is None:
                raise ConversationNotFoundError(conversation_id)

            user_msgs = [m for m in conv.messages if m.role == "user"]
            if not user_msgs:
                raise EmptyConversationRegenerateError(conversation_id)

            last_user = user_msgs[-1]
            # Find assistant turn immediately following last_user if present
            last_asst = next(
                (
                    m
                    for m in conv.messages
                    if m.role == "assistant" and m.sequence_number > last_user.sequence_number
                ),
                None,
            )
            prior_messages = [
                m for m in conv.messages if m.sequence_number < last_user.sequence_number
            ]

            effective_mode: TeachingMode = teaching_mode or conv.teaching_mode
            lesson_ctx, priority_pages = self._resolve_pedagogical_context(
                conv=conv,
                prior_messages=prior_messages,
            )
            history = self._build_history_turns(prior_messages)

            qa_req = GroundedAnswerRequest(
                document_id=conv.document_id,
                question=last_user.content,
                lesson_id=conv.lesson_id,
                topic_id=conv.topic_id,
                teaching_mode=effective_mode,
                conversation_history=history,
            )
            answer = await self.grounded_qa_service.answer_question(
                qa_req,
                lesson_context_override=lesson_ctx,
                priority_pages=priority_pages,
            )
            structured = _to_structured_tutor_message(answer)

            if last_asst is not None:
                return self.conversation_repository.replace_last_assistant_message(
                    conversation_id=conversation_id,
                    target_message_id=last_asst.id,
                    user_message=last_user,
                    teaching_mode=effective_mode,
                    assistant_content=answer.main_explanation,
                    structured_response=structured,
                    citations=answer.source_refs,
                )

            # Fallback if somehow only a user message existed
            return self.conversation_repository.append_turn_atomic(
                conversation_id=conversation_id,
                user_content=last_user.content,
                teaching_mode=effective_mode,
                assistant_content=answer.main_explanation,
                structured_response=structured,
                citations=answer.source_refs,
            )

    @staticmethod
    def _build_history_turns(messages: Sequence[ConversationMessage]) -> list[ConversationTurn]:
        turns: list[ConversationTurn] = []
        for msg in messages[-6:]:
            text = msg.content if msg.role == "user" else _summarize_assistant_turn(msg)
            if len(text) > 1450:
                text = text[:1447].rstrip() + "..."
            if text.strip():
                turns.append(ConversationTurn(role=msg.role, content=text))
        return turns

    def _resolve_pedagogical_context(
        self,
        *,
        conv: ConversationDetail,
        override_lesson_id: str | None = None,
        override_topic_id: str | None = None,
        prior_messages: Sequence[ConversationMessage] = (),
    ) -> tuple[str, list[int]]:
        """Assemble concise lesson, Day 6 knowledge topic, and priority source pages context."""
        notes: list[str] = []
        priority_pages: list[int] = []

        effective_lesson_id = override_lesson_id or conv.lesson_id
        effective_topic_id = override_topic_id or conv.topic_id

        # 1. Curriculum + CurriculumLesson metadata
        if conv.curriculum_id and effective_lesson_id and self.curriculum_repository is not None:
            detail = self.curriculum_repository.get_lesson_detail(
                curriculum_id=conv.curriculum_id, lesson_id=effective_lesson_id
            )
            if detail and detail.document_id == conv.document_id:
                les = detail.lesson
                notes.append(
                    f"Curriculum: {detail.curriculum_title} | Lesson: {les.title} ({les.difficulty})"
                )
                if les.learning_objectives:
                    notes.append("Lesson Objectives: " + "; ".join(les.learning_objectives[:3]))
                priority_pages.extend(les.source_pages)

        # 2. Day 6 Knowledge Topic lookup (also supports curriculum lesson topic_ids)
        if effective_topic_id and self.knowledge_repository is not None:
            knowledge = self.knowledge_repository.get_knowledge(conv.document_id, reused_cached=True)
            if knowledge is not None:
                # effective_topic_id may be plain top_xxx or adapter id "les_...:topic:top_xxx"
                raw_tid = effective_topic_id.split(":topic:")[-1]
                for ch in knowledge.chapters:
                    for kt in ch.topics:
                        if kt.id in {effective_topic_id, raw_tid}:
                            concepts_str = ", ".join(c.name for c in kt.key_concepts[:5])
                            notes.append(
                                f"Active Knowledge Topic: {kt.title} (Chapter: {ch.title}, p.{kt.start_page}-{kt.end_page})"
                            )
                            if concepts_str:
                                notes.append(f"Topic Concepts: {concepts_str}")
                            priority_pages = list(kt.source_pages) + priority_pages
                            break

        # 3. Fallback Day 1/5 LessonPlan lookup
        if not notes and effective_lesson_id and self.lesson_repository is not None:
            lp = self.lesson_repository.get_lesson(effective_lesson_id)
            if lp and lp.document_id == conv.document_id:
                notes.append(f"Active Lesson: {lp.subject}")
                if effective_topic_id:
                    t = next((item for item in lp.topics if item.id == effective_topic_id), None)
                    if t is not None:
                        notes.append(f"Current Topic: {t.title}")
                        priority_pages.extend(ref.page_number for ref in t.source_refs)

        # 4. Also carry recently cited pages from earlier messages in this conversation
        for m in list(prior_messages)[-4:]:
            for c in m.citations:
                if c.page_number not in priority_pages:
                    priority_pages.append(c.page_number)

        return "\n".join(notes), priority_pages
