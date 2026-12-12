"""SQLite database initialization and connection helpers."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import sqlite3

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '',
    creator TEXT NOT NULL DEFAULT '',
    producer TEXT NOT NULL DEFAULT '',
    pdf_creation_date TEXT NOT NULL DEFAULT '',
    pdf_mod_date TEXT NOT NULL DEFAULT '',
    page_count INTEGER NOT NULL,
    extracted_characters INTEGER NOT NULL,
    text_page_count INTEGER NOT NULL DEFAULT 0,
    empty_page_count INTEGER NOT NULL DEFAULT 0,
    ocr_needed_page_count INTEGER NOT NULL DEFAULT 0,
    has_selectable_text INTEGER NOT NULL,
    heading_source TEXT NOT NULL DEFAULT 'none',
    extraction_status TEXT NOT NULL DEFAULT 'completed',
    extractor_version TEXT NOT NULL DEFAULT '2.0',
    extracted_at TEXT NOT NULL DEFAULT '',
    extraction_error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    text TEXT NOT NULL,
    char_count INTEGER NOT NULL,
    word_count INTEGER NOT NULL,
    has_meaningful_text INTEGER NOT NULL DEFAULT 1,
    needs_ocr INTEGER NOT NULL DEFAULT 0,
    UNIQUE(document_id, page_number)
);

CREATE TABLE IF NOT EXISTS document_sections (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    title TEXT NOT NULL,
    level INTEGER NOT NULL,
    page_start INTEGER NOT NULL,
    page_end INTEGER NOT NULL,
    source TEXT NOT NULL,
    excerpt TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS lesson_plans (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    request_signature TEXT NOT NULL,
    selected_section_id TEXT,
    document_title TEXT NOT NULL,
    document_type TEXT NOT NULL,
    subject TEXT NOT NULL,
    overview TEXT NOT NULL,
    teaching_sequence_rationale TEXT NOT NULL,
    source_refs_json TEXT NOT NULL,
    generation_metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(document_id, request_signature)
);

CREATE TABLE IF NOT EXISTS lesson_topics (
    id TEXT PRIMARY KEY,
    lesson_plan_id TEXT NOT NULL REFERENCES lesson_plans(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    supplementary_guidance TEXT NOT NULL DEFAULT '',
    estimated_minutes INTEGER NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lesson_generation_jobs (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    request_signature TEXT NOT NULL,
    status TEXT NOT NULL,
    stage TEXT NOT NULL,
    message TEXT NOT NULL,
    context_strategy TEXT NOT NULL DEFAULT '',
    pages_used_json TEXT NOT NULL DEFAULT '[]',
    context_truncated INTEGER NOT NULL DEFAULT 0,
    selected_section_id TEXT,
    outline_json TEXT,
    completed_topics_json TEXT NOT NULL DEFAULT '[]',
    total_topics INTEGER NOT NULL DEFAULT 0,
    completed_topics INTEGER NOT NULL DEFAULT 0,
    current_topic_title TEXT NOT NULL DEFAULT '',
    active_model TEXT NOT NULL DEFAULT '',
    total_input_tokens INTEGER NOT NULL DEFAULT 0,
    total_output_tokens INTEGER NOT NULL DEFAULT 0,
    total_latency_ms INTEGER NOT NULL DEFAULT 0,
    fallback_used INTEGER NOT NULL DEFAULT 0,
    resumed_from_partial INTEGER NOT NULL DEFAULT 0,
    error_code TEXT NOT NULL DEFAULT '',
    error_detail TEXT NOT NULL DEFAULT '',
    lesson_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(document_id, request_signature)
);

CREATE INDEX IF NOT EXISTS idx_document_pages_doc_page
    ON document_pages(document_id, page_number);

CREATE INDEX IF NOT EXISTS idx_document_sections_doc_order
    ON document_sections(document_id, order_index);

CREATE INDEX IF NOT EXISTS idx_lesson_plans_doc_created
    ON lesson_plans(document_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_lesson_topics_plan_order
    ON lesson_topics(lesson_plan_id, order_index);

CREATE INDEX IF NOT EXISTS idx_lesson_jobs_doc_updated
    ON lesson_generation_jobs(document_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS document_understandings (
    document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    understanding_status TEXT NOT NULL,
    understanding_version TEXT NOT NULL,
    extractor_version TEXT NOT NULL,
    title TEXT NOT NULL,
    subject TEXT NOT NULL,
    document_type TEXT NOT NULL,
    short_description TEXT NOT NULL,
    learning_level TEXT,
    language TEXT,
    structural_authority TEXT NOT NULL,
    total_pages INTEGER NOT NULL,
    chapter_count INTEGER NOT NULL DEFAULT 0,
    topic_count INTEGER NOT NULL DEFAULT 0,
    concept_count INTEGER NOT NULL DEFAULT 0,
    equation_count INTEGER NOT NULL DEFAULT 0,
    dependency_count INTEGER NOT NULL DEFAULT 0,
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    generated_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_chapters (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    start_page INTEGER NOT NULL,
    end_page INTEGER NOT NULL,
    source_type TEXT NOT NULL,
    source_section_id TEXT
);

CREATE TABLE IF NOT EXISTS knowledge_topics (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chapter_id TEXT NOT NULL REFERENCES knowledge_chapters(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    start_page INTEGER NOT NULL,
    end_page INTEGER NOT NULL,
    source_type TEXT NOT NULL,
    source_pages_json TEXT NOT NULL,
    learning_objectives_json TEXT NOT NULL DEFAULT '[]',
    worked_examples_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS knowledge_concepts (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES knowledge_topics(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    name TEXT NOT NULL,
    definition TEXT NOT NULL,
    explanation TEXT NOT NULL DEFAULT '',
    source_pages_json TEXT NOT NULL,
    importance TEXT NOT NULL DEFAULT 'core'
);

CREATE TABLE IF NOT EXISTS knowledge_equations (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES knowledge_topics(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    name TEXT NOT NULL,
    latex TEXT NOT NULL,
    description TEXT NOT NULL,
    source_pages_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_variables (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equation_id TEXT NOT NULL REFERENCES knowledge_equations(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    name TEXT NOT NULL,
    meaning TEXT NOT NULL,
    unit TEXT
);

CREATE TABLE IF NOT EXISTS topic_dependencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    source_topic_id TEXT NOT NULL REFERENCES knowledge_topics(id) ON DELETE CASCADE,
    prerequisite_topic_id TEXT NOT NULL REFERENCES knowledge_topics(id) ON DELETE CASCADE,
    relationship_reason TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.75,
    UNIQUE(document_id, source_topic_id, prerequisite_topic_id)
);

CREATE TABLE IF NOT EXISTS understanding_jobs (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL UNIQUE REFERENCES documents(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    understanding_version TEXT NOT NULL,
    extractor_version TEXT NOT NULL,
    stage TEXT NOT NULL,
    message TEXT NOT NULL,
    total_batches INTEGER NOT NULL DEFAULT 0,
    completed_batches INTEGER NOT NULL DEFAULT 0,
    current_batch_label TEXT NOT NULL DEFAULT '',
    batches_json TEXT NOT NULL DEFAULT '[]',
    completed_results_json TEXT NOT NULL DEFAULT '[]',
    provider TEXT NOT NULL DEFAULT '',
    active_model TEXT NOT NULL DEFAULT '',
    fallback_used INTEGER NOT NULL DEFAULT 0,
    resumed_from_partial INTEGER NOT NULL DEFAULT 0,
    error_code TEXT NOT NULL DEFAULT '',
    error_detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_knowledge_chapters_doc_order
    ON knowledge_chapters(document_id, order_index);

CREATE INDEX IF NOT EXISTS idx_knowledge_topics_doc_chapter_order
    ON knowledge_topics(document_id, chapter_id, order_index);

CREATE INDEX IF NOT EXISTS idx_knowledge_concepts_topic_order
    ON knowledge_concepts(topic_id, order_index);

CREATE INDEX IF NOT EXISTS idx_knowledge_equations_topic_order
    ON knowledge_equations(topic_id, order_index);

CREATE INDEX IF NOT EXISTS idx_knowledge_variables_eq_order
    ON knowledge_variables(equation_id, order_index);

CREATE INDEX IF NOT EXISTS idx_topic_deps_doc
    ON topic_dependencies(document_id, source_topic_id);

CREATE TABLE IF NOT EXISTS curricula (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    request_signature TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    subject TEXT NOT NULL,
    learning_level TEXT,
    total_lessons INTEGER NOT NULL,
    estimated_total_minutes INTEGER NOT NULL,
    learning_objectives_json TEXT NOT NULL,
    sequence_rationale TEXT NOT NULL,
    preferences_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ready',
    planner_version TEXT NOT NULL,
    knowledge_version TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(document_id, request_signature)
);

CREATE TABLE IF NOT EXISTS curriculum_lessons (
    id TEXT PRIMARY KEY,
    curriculum_id TEXT NOT NULL REFERENCES curricula(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    title TEXT NOT NULL,
    short_description TEXT NOT NULL,
    detailed_description TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    estimated_minutes INTEGER NOT NULL,
    chapter_ids_json TEXT NOT NULL,
    learning_objectives_json TEXT NOT NULL,
    prerequisites_json TEXT NOT NULL,
    source_pages_json TEXT NOT NULL,
    teaching_strategy_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS curriculum_lesson_topics (
    curriculum_id TEXT NOT NULL REFERENCES curricula(id) ON DELETE CASCADE,
    lesson_id TEXT NOT NULL REFERENCES curriculum_lessons(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES knowledge_topics(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    PRIMARY KEY (lesson_id, topic_id),
    UNIQUE(curriculum_id, topic_id)
);

CREATE TABLE IF NOT EXISTS curriculum_lesson_concepts (
    lesson_id TEXT NOT NULL REFERENCES curriculum_lessons(id) ON DELETE CASCADE,
    concept_id TEXT NOT NULL REFERENCES knowledge_concepts(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    PRIMARY KEY (lesson_id, concept_id)
);

CREATE TABLE IF NOT EXISTS curriculum_lesson_equations (
    lesson_id TEXT NOT NULL REFERENCES curriculum_lessons(id) ON DELETE CASCADE,
    equation_id TEXT NOT NULL REFERENCES knowledge_equations(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    PRIMARY KEY (lesson_id, equation_id)
);

CREATE TABLE IF NOT EXISTS lesson_checkpoints (
    id TEXT PRIMARY KEY,
    lesson_id TEXT NOT NULL REFERENCES curriculum_lessons(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    question TEXT NOT NULL,
    expected_learning_outcome TEXT NOT NULL,
    topic_ids_json TEXT NOT NULL,
    difficulty TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS curriculum_jobs (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL UNIQUE REFERENCES documents(id) ON DELETE CASCADE,
    request_signature TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    stage TEXT NOT NULL,
    message TEXT NOT NULL,
    planner_version TEXT NOT NULL,
    preferences_json TEXT NOT NULL DEFAULT '{}',
    completed_steps INTEGER NOT NULL DEFAULT 0,
    total_steps INTEGER NOT NULL DEFAULT 0,
    sequence_json TEXT,
    completed_batches_json TEXT NOT NULL DEFAULT '[]',
    curriculum_id TEXT,
    provider TEXT NOT NULL DEFAULT '',
    active_model TEXT NOT NULL DEFAULT '',
    fallback_used INTEGER NOT NULL DEFAULT 0,
    resumed_from_partial INTEGER NOT NULL DEFAULT 0,
    error_code TEXT NOT NULL DEFAULT '',
    error_detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_curricula_doc_updated
    ON curricula(document_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_curriculum_lessons_order
    ON curriculum_lessons(curriculum_id, order_index);

CREATE INDEX IF NOT EXISTS idx_curriculum_lesson_topics_order
    ON curriculum_lesson_topics(lesson_id, order_index);

CREATE INDEX IF NOT EXISTS idx_lesson_checkpoints_order
    ON lesson_checkpoints(lesson_id, order_index);

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    curriculum_id TEXT REFERENCES curricula(id) ON DELETE SET NULL,
    lesson_id TEXT,
    topic_id TEXT,
    title TEXT NOT NULL,
    teaching_mode TEXT NOT NULL DEFAULT 'step_by_step',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversation_messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sequence_number INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    teaching_mode TEXT NOT NULL DEFAULT 'step_by_step',
    structured_response_json TEXT,
    citations_json TEXT NOT NULL DEFAULT '[]',
    client_request_id TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(conversation_id, sequence_number)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_conv_messages_client_req
    ON conversation_messages(conversation_id, client_request_id)
    WHERE client_request_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_conversations_doc_updated
    ON conversations(document_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_conv_messages_seq
    ON conversation_messages(conversation_id, sequence_number ASC);

CREATE TABLE IF NOT EXISTS document_evidence_units (
    evidence_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    paragraph_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    start_offset INTEGER NOT NULL,
    end_offset INTEGER NOT NULL,
    section_id TEXT,
    extraction_version TEXT NOT NULL,
    evidence_index_version TEXT NOT NULL DEFAULT '1.0',
    UNIQUE(document_id, page_number, paragraph_index)
);

CREATE TABLE IF NOT EXISTS document_evidence_index_state (
    document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    extraction_version TEXT NOT NULL,
    evidence_index_version TEXT NOT NULL DEFAULT '1.0',
    unit_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'completed',
    error_detail TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_evidence_doc_page_para
    ON document_evidence_units(document_id, page_number ASC, paragraph_index ASC);

CREATE TABLE IF NOT EXISTS whiteboard_scenes (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    curriculum_id TEXT,
    lesson_id TEXT,
    topic_id TEXT,
    scope_key TEXT NOT NULL,
    title TEXT NOT NULL,
    scene_json TEXT NOT NULL,
    scene_version TEXT NOT NULL DEFAULT '1.0',
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(document_id, scope_key)
);

CREATE INDEX IF NOT EXISTS idx_whiteboard_scenes_doc_updated
    ON whiteboard_scenes(document_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS lectures (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    curriculum_id TEXT,
    lesson_id TEXT,
    topic_id TEXT,
    request_signature TEXT NOT NULL,
    version_number INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1,
    topic_title TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    subject TEXT NOT NULL,
    learning_objectives_json TEXT NOT NULL DEFAULT '[]',
    prerequisites_json TEXT NOT NULL DEFAULT '[]',
    key_takeaways_json TEXT NOT NULL DEFAULT '[]',
    suggested_follow_ups_json TEXT NOT NULL DEFAULT '[]',
    estimated_duration_seconds INTEGER NOT NULL DEFAULT 600,
    status TEXT NOT NULL DEFAULT 'pending',
    planner_version TEXT NOT NULL DEFAULT '1.0',
    outline_json TEXT,
    completed_sections INTEGER NOT NULL DEFAULT 0,
    total_sections INTEGER NOT NULL DEFAULT 0,
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    fallback_used INTEGER NOT NULL DEFAULT 0,
    resumed_from_partial INTEGER NOT NULL DEFAULT 0,
    error_code TEXT NOT NULL DEFAULT '',
    error_detail TEXT NOT NULL DEFAULT '',
    latency_ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lecture_sections (
    id TEXT PRIMARY KEY,
    lecture_id TEXT NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    learning_objective_refs_json TEXT NOT NULL DEFAULT '[]',
    estimated_duration_seconds INTEGER NOT NULL DEFAULT 180,
    source_refs_json TEXT NOT NULL DEFAULT '[]',
    UNIQUE(lecture_id, order_index)
);

CREATE TABLE IF NOT EXISTS lecture_segments (
    id TEXT PRIMARY KEY,
    lecture_id TEXT NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
    section_id TEXT NOT NULL REFERENCES lecture_sections(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    segment_type TEXT NOT NULL,
    heading TEXT NOT NULL,
    body TEXT NOT NULL,
    grounding_status TEXT NOT NULL DEFAULT 'directly_supported',
    grounding_note TEXT NOT NULL DEFAULT '',
    estimated_duration_seconds INTEGER NOT NULL DEFAULT 90,
    key_points_json TEXT NOT NULL DEFAULT '[]',
    common_misunderstandings_json TEXT NOT NULL DEFAULT '[]',
    derivation_steps_json TEXT NOT NULL DEFAULT '[]',
    equations_json TEXT NOT NULL DEFAULT '[]',
    worked_example_json TEXT,
    visual_demo_json TEXT,
    checkpoint_json TEXT,
    source_refs_json TEXT NOT NULL DEFAULT '[]',
    related_concept_ids_json TEXT NOT NULL DEFAULT '[]',
    related_equation_ids_json TEXT NOT NULL DEFAULT '[]',
    visual_id TEXT,
    UNIQUE(section_id, order_index)
);

CREATE TABLE IF NOT EXISTS lecture_progress (
    lecture_id TEXT PRIMARY KEY REFERENCES lectures(id) ON DELETE CASCADE,
    current_section_id TEXT,
    current_segment_id TEXT,
    completed_segment_ids_json TEXT NOT NULL DEFAULT '[]',
    is_completed INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    last_accessed_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_lectures_doc_updated
    ON lectures(document_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_lectures_sig
    ON lectures(document_id, request_signature, version_number DESC);

CREATE INDEX IF NOT EXISTS idx_lecture_sections_order
    ON lecture_sections(lecture_id, order_index ASC);

CREATE INDEX IF NOT EXISTS idx_lecture_segments_order
    ON lecture_segments(section_id, order_index ASC);

CREATE TABLE IF NOT EXISTS audio_assets (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    lecture_id TEXT NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
    section_id TEXT NOT NULL REFERENCES lecture_sections(id) ON DELETE CASCADE,
    segment_id TEXT NOT NULL REFERENCES lecture_segments(id) ON DELETE CASCADE,
    part TEXT NOT NULL DEFAULT 'main',
    provider TEXT NOT NULL,
    voice TEXT NOT NULL,
    style TEXT NOT NULL,
    speaking_rate REAL NOT NULL DEFAULT 1.0,
    audio_format TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    storage_key TEXT NOT NULL,
    byte_size INTEGER NOT NULL,
    duration_seconds REAL NOT NULL,
    narration_text TEXT NOT NULL,
    narration_hash TEXT NOT NULL,
    voice_config_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed',
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(segment_id, part, voice_config_hash)
);

CREATE TABLE IF NOT EXISTS audio_generation_jobs (
    id TEXT PRIMARY KEY,
    lecture_id TEXT NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    voice TEXT NOT NULL,
    style TEXT NOT NULL,
    speaking_rate REAL NOT NULL DEFAULT 1.0,
    total_segments INTEGER NOT NULL,
    completed_segments INTEGER NOT NULL DEFAULT 0,
    failed_segments INTEGER NOT NULL DEFAULT 0,
    current_segment_id TEXT,
    error_message TEXT,
    results_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audio_assets_lecture
    ON audio_assets(lecture_id, segment_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_audio_jobs_lecture
    ON audio_generation_jobs(lecture_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS teaching_timelines (
    timeline_id TEXT PRIMARY KEY,
    lecture_id TEXT NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
    segment_id TEXT NOT NULL REFERENCES lecture_segments(id) ON DELETE CASCADE,
    audio_asset_id TEXT REFERENCES audio_assets(id) ON DELETE SET NULL,
    duration_ms INTEGER NOT NULL,
    timeline_version TEXT NOT NULL DEFAULT '1.0',
    synchronization_status TEXT NOT NULL DEFAULT 'synced',
    alignment_method TEXT NOT NULL,
    alignment_confidence TEXT NOT NULL,
    alignment_note TEXT NOT NULL DEFAULT '',
    source_signature TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(lecture_id, segment_id)
);

CREATE TABLE IF NOT EXISTS teaching_cues (
    cue_id TEXT PRIMARY KEY,
    timeline_id TEXT NOT NULL REFERENCES teaching_timelines(timeline_id) ON DELETE CASCADE,
    segment_id TEXT NOT NULL REFERENCES lecture_segments(id) ON DELETE CASCADE,
    sequence_number INTEGER NOT NULL,
    start_ms INTEGER NOT NULL,
    end_ms INTEGER NOT NULL,
    cue_type TEXT NOT NULL,
    content_ref_json TEXT NOT NULL,
    narration_text TEXT,
    source_ref_json TEXT,
    UNIQUE(timeline_id, sequence_number)
);

CREATE TABLE IF NOT EXISTS timeline_generation_jobs (
    job_id TEXT PRIMARY KEY,
    lecture_id TEXT NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    total_segments INTEGER NOT NULL,
    completed_segments INTEGER NOT NULL DEFAULT 0,
    failed_segments INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    results_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lecture_sync_progress (
    lecture_id TEXT PRIMARY KEY REFERENCES lectures(id) ON DELETE CASCADE,
    current_segment_id TEXT,
    playback_position_ms INTEGER NOT NULL DEFAULT 0,
    active_cue_id TEXT,
    completed_segment_ids_json TEXT NOT NULL DEFAULT '[]',
    sync_mode TEXT NOT NULL DEFAULT 'synchronized',
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_teaching_timelines_lecture
    ON teaching_timelines(lecture_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_teaching_cues_order
    ON teaching_cues(timeline_id, sequence_number ASC);

CREATE TABLE IF NOT EXISTS quizzes (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    curriculum_id TEXT REFERENCES curricula(id) ON DELETE SET NULL,
    lesson_id TEXT REFERENCES curriculum_lessons(id) ON DELETE SET NULL,
    lecture_id TEXT REFERENCES lectures(id) ON DELETE SET NULL,
    topic_ids_json TEXT NOT NULL DEFAULT '[]',
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    preset TEXT NOT NULL DEFAULT 'topic_10',
    scope TEXT NOT NULL DEFAULT 'topic',
    difficulty TEXT NOT NULL DEFAULT 'mixed',
    default_mode TEXT NOT NULL DEFAULT 'practice',
    question_count INTEGER NOT NULL DEFAULT 0,
    total_points REAL NOT NULL DEFAULT 0,
    time_limit_seconds INTEGER,
    negative_marking_enabled INTEGER NOT NULL DEFAULT 0,
    negative_marking_fraction REAL NOT NULL DEFAULT 0.25,
    randomize_question_order INTEGER NOT NULL DEFAULT 0,
    randomize_option_order INTEGER NOT NULL DEFAULT 0,
    question_types_json TEXT NOT NULL DEFAULT '[]',
    focus_prompt TEXT NOT NULL DEFAULT '',
    source_signature TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ready',
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    generation_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quiz_questions (
    id TEXT PRIMARY KEY,
    quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL,
    question_type TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    points REAL NOT NULL DEFAULT 1.0,
    negative_points REAL NOT NULL DEFAULT 0.0,
    prompt TEXT NOT NULL,
    prompt_latex TEXT,
    visual_component_json TEXT,
    topic_id TEXT,
    topic_title TEXT NOT NULL DEFAULT '',
    concept_ids_json TEXT NOT NULL DEFAULT '[]',
    equation_ids_json TEXT NOT NULL DEFAULT '[]',
    options_json TEXT NOT NULL DEFAULT '[]',
    blanks_json TEXT NOT NULL DEFAULT '[]',
    hint TEXT NOT NULL DEFAULT '',
    answer_key_json TEXT NOT NULL,
    explanation_json TEXT NOT NULL,
    source_refs_json TEXT NOT NULL DEFAULT '[]',
    lecture_id TEXT,
    lecture_segment_id TEXT,
    question_hash TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quiz_attempts (
    id TEXT PRIMARY KEY,
    quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    mode TEXT NOT NULL DEFAULT 'practice',
    status TEXT NOT NULL DEFAULT 'in_progress',
    parent_attempt_id TEXT,
    retry_filter TEXT NOT NULL DEFAULT 'all',
    question_order_json TEXT NOT NULL DEFAULT '[]',
    option_orders_json TEXT NOT NULL DEFAULT '{}',
    time_limit_seconds INTEGER,
    started_at TEXT NOT NULL,
    expires_at TEXT,
    submitted_at TEXT,
    elapsed_seconds INTEGER NOT NULL DEFAULT 0,
    score REAL,
    max_score REAL NOT NULL DEFAULT 0,
    accuracy_percent REAL,
    correct_count INTEGER NOT NULL DEFAULT 0,
    partial_count INTEGER NOT NULL DEFAULT 0,
    wrong_count INTEGER NOT NULL DEFAULT 0,
    unanswered_count INTEGER NOT NULL DEFAULT 0,
    negative_deductions REAL NOT NULL DEFAULT 0,
    auto_submitted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quiz_answers (
    id TEXT PRIMARY KEY,
    attempt_id TEXT NOT NULL REFERENCES quiz_attempts(id) ON DELETE CASCADE,
    question_id TEXT NOT NULL REFERENCES quiz_questions(id) ON DELETE CASCADE,
    response_json TEXT NOT NULL DEFAULT '{}',
    flagged_for_review INTEGER NOT NULL DEFAULT 0,
    checked_in_practice INTEGER NOT NULL DEFAULT 0,
    is_correct INTEGER,
    is_partial INTEGER NOT NULL DEFAULT 0,
    earned_points REAL,
    grading_method TEXT NOT NULL DEFAULT '',
    grading_feedback TEXT NOT NULL DEFAULT '',
    time_spent_seconds INTEGER NOT NULL DEFAULT 0,
    answered_at TEXT,
    updated_at TEXT NOT NULL,
    UNIQUE(attempt_id, question_id)
);

CREATE TABLE IF NOT EXISTS quiz_generation_jobs (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    quiz_id TEXT REFERENCES quizzes(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'completed',
    total_requested INTEGER NOT NULL DEFAULT 0,
    generated_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_quizzes_document
    ON quizzes(document_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_quiz_questions_order
    ON quiz_questions(quiz_id, order_index ASC);

CREATE INDEX IF NOT EXISTS idx_quiz_attempts_quiz
    ON quiz_attempts(quiz_id, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_quiz_attempts_document
    ON quiz_attempts(document_id, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_quiz_answers_attempt
    ON quiz_answers(attempt_id, question_id);

CREATE TABLE IF NOT EXISTS saved_lessons (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    lesson_id TEXT NOT NULL UNIQUE,
    lesson_source TEXT NOT NULL DEFAULT 'lesson_plan',
    curriculum_id TEXT,
    lesson_title TEXT NOT NULL,
    document_title TEXT NOT NULL,
    subject TEXT NOT NULL DEFAULT '',
    topic_count INTEGER NOT NULL DEFAULT 0,
    saved_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lesson_notes (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    lesson_id TEXT NOT NULL,
    lesson_source TEXT NOT NULL DEFAULT 'lesson_plan',
    lesson_title TEXT NOT NULL,
    document_title TEXT NOT NULL,
    topic_id TEXT,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lesson_history (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    lesson_id TEXT NOT NULL UNIQUE,
    lesson_source TEXT NOT NULL DEFAULT 'lesson_plan',
    curriculum_id TEXT,
    lesson_title TEXT NOT NULL,
    document_title TEXT NOT NULL,
    subject TEXT NOT NULL DEFAULT '',
    topic_id TEXT,
    topic_title TEXT NOT NULL DEFAULT '',
    sub_tab TEXT NOT NULL DEFAULT 'whiteboard',
    open_count INTEGER NOT NULL DEFAULT 1,
    first_accessed_at TEXT NOT NULL,
    last_accessed_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_saved_lessons_saved_at
    ON saved_lessons(saved_at DESC);

CREATE INDEX IF NOT EXISTS idx_lesson_notes_lesson_updated
    ON lesson_notes(lesson_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_lesson_notes_doc
    ON lesson_notes(document_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_lesson_history_last_accessed
    ON lesson_history(last_accessed_at DESC);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    user_agent TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_user
    ON user_sessions(user_id, expires_at DESC);

CREATE TABLE IF NOT EXISTS classroom_decks (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'local',
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '',
    target_depth TEXT NOT NULL DEFAULT 'balanced',
    status TEXT NOT NULL DEFAULT 'draft',
    schema_version TEXT NOT NULL DEFAULT '1.0',
    outline_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS classroom_scenes (
    id TEXT PRIMARY KEY,
    deck_id TEXT NOT NULL REFERENCES classroom_decks(id) ON DELETE CASCADE,
    owner_id TEXT NOT NULL DEFAULT 'local',
    position INTEGER NOT NULL,
    scene_type TEXT NOT NULL,
    scene_json TEXT NOT NULL,
    generation_status TEXT NOT NULL DEFAULT 'pending',
    error_message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(deck_id, position)
);

CREATE TABLE IF NOT EXISTS classroom_generation_runs (
    id TEXT PRIMARY KEY,
    deck_id TEXT NOT NULL REFERENCES classroom_decks(id) ON DELETE CASCADE,
    owner_id TEXT NOT NULL DEFAULT 'local',
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    idempotency_key TEXT,
    request_signature TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'queued',
    current_stage TEXT NOT NULL DEFAULT 'queued',
    resume_stage TEXT NOT NULL DEFAULT 'analyzing',
    progress INTEGER NOT NULL DEFAULT 0,
    total_scenes INTEGER NOT NULL DEFAULT 0,
    completed_scenes INTEGER NOT NULL DEFAULT 0,
    failed_scenes INTEGER NOT NULL DEFAULT 0,
    outline_json TEXT NOT NULL DEFAULT '[]',
    preferences_json TEXT NOT NULL DEFAULT '{}',
    error_code TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT '',
    retry_count INTEGER NOT NULL DEFAULT 0,
    lease_owner TEXT NOT NULL DEFAULT '',
    heartbeat_at TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS generation_run_events (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES classroom_generation_runs(id) ON DELETE CASCADE,
    sequence_number INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    event_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(run_id, sequence_number)
);

CREATE INDEX IF NOT EXISTS idx_classroom_decks_owner_doc
    ON classroom_decks(owner_id, document_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_classroom_scenes_deck_pos
    ON classroom_scenes(deck_id, position ASC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_classroom_runs_owner_idemp
    ON classroom_generation_runs(owner_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL AND idempotency_key != '';

CREATE INDEX IF NOT EXISTS idx_classroom_runs_owner_status
    ON classroom_generation_runs(owner_id, status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_classroom_runs_doc
    ON classroom_generation_runs(document_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_run_events_run_seq
    ON generation_run_events(run_id, sequence_number ASC);
"""


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {str(row["name"]) for row in rows}


def _migrate_schema(conn: sqlite3.Connection) -> None:
    """Safely add Day 4 extraction & Day 6 knowledge columns without data loss."""
    doc_cols = _table_columns(conn, "documents")
    page_cols = _table_columns(conn, "document_pages")

    doc_migrations: list[tuple[str, str]] = [
        ("producer", "ALTER TABLE documents ADD COLUMN producer TEXT NOT NULL DEFAULT ''"),
        ("pdf_creation_date", "ALTER TABLE documents ADD COLUMN pdf_creation_date TEXT NOT NULL DEFAULT ''"),
        ("pdf_mod_date", "ALTER TABLE documents ADD COLUMN pdf_mod_date TEXT NOT NULL DEFAULT ''"),
        ("text_page_count", "ALTER TABLE documents ADD COLUMN text_page_count INTEGER NOT NULL DEFAULT 0"),
        ("empty_page_count", "ALTER TABLE documents ADD COLUMN empty_page_count INTEGER NOT NULL DEFAULT 0"),
        ("ocr_needed_page_count", "ALTER TABLE documents ADD COLUMN ocr_needed_page_count INTEGER NOT NULL DEFAULT 0"),
        ("extraction_status", "ALTER TABLE documents ADD COLUMN extraction_status TEXT NOT NULL DEFAULT 'completed'"),
        ("extractor_version", "ALTER TABLE documents ADD COLUMN extractor_version TEXT NOT NULL DEFAULT '1.0'"),
        ("extracted_at", "ALTER TABLE documents ADD COLUMN extracted_at TEXT NOT NULL DEFAULT ''"),
        ("extraction_error", "ALTER TABLE documents ADD COLUMN extraction_error TEXT NOT NULL DEFAULT ''"),
    ]
    added_doc_cols: set[str] = set()
    for col_name, stmt in doc_migrations:
        if col_name not in doc_cols:
            conn.execute(stmt)
            added_doc_cols.add(col_name)

    page_migrations: list[tuple[str, str]] = [
        ("has_meaningful_text", "ALTER TABLE document_pages ADD COLUMN has_meaningful_text INTEGER NOT NULL DEFAULT 1"),
        ("needs_ocr", "ALTER TABLE document_pages ADD COLUMN needs_ocr INTEGER NOT NULL DEFAULT 0"),
    ]
    added_page_cols: set[str] = set()
    for col_name, stmt in page_migrations:
        if col_name not in page_cols:
            conn.execute(stmt)
            added_page_cols.add(col_name)

    if "has_meaningful_text" in added_page_cols:
        conn.execute(
            "UPDATE document_pages SET has_meaningful_text = CASE WHEN char_count >= 4 THEN 1 ELSE 0 END"
        )

    if "text_page_count" in added_doc_cols or "extracted_at" in added_doc_cols:
        conn.execute(
            """
            UPDATE documents
            SET
                text_page_count = COALESCE(
                    (SELECT COUNT(*) FROM document_pages p WHERE p.document_id = documents.id AND p.has_meaningful_text = 1),
                    0
                ),
                empty_page_count = MAX(
                    0,
                    page_count - COALESCE(
                        (SELECT COUNT(*) FROM document_pages p WHERE p.document_id = documents.id AND p.has_meaningful_text = 1),
                        0
                    )
                ),
                ocr_needed_page_count = CASE
                    WHEN has_selectable_text = 0 THEN page_count
                    ELSE 0
                END,
                extracted_at = CASE WHEN extracted_at = '' THEN created_at ELSE extracted_at END
            """
        )

    audio_cols = _table_columns(conn, "audio_assets")
    if audio_cols and "boundaries_json" not in audio_cols:
        conn.execute("ALTER TABLE audio_assets ADD COLUMN boundaries_json TEXT NOT NULL DEFAULT '[]'")

    if "owner_id" not in doc_cols:
        conn.execute("ALTER TABLE documents ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'local'")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_documents_owner ON documents(owner_id, created_at DESC)")


def init_db(db_path: Path) -> None:
    """Create parent directory and initialize/migrate SQLite schema safely."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with _connect(db_path) as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(SCHEMA_SQL)
        _migrate_schema(conn)
        conn.commit()


@contextmanager
def get_connection(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection that commits/closes cleanly."""
    conn = _connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
