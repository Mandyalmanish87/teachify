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
    page_count INTEGER NOT NULL,
    extracted_characters INTEGER NOT NULL,
    has_selectable_text INTEGER NOT NULL,
    heading_source TEXT NOT NULL DEFAULT 'none',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    text TEXT NOT NULL,
    char_count INTEGER NOT NULL,
    word_count INTEGER NOT NULL,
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
"""


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path) -> None:
    """Create parent directory and initialize SQLite schema."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with _connect(db_path) as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(SCHEMA_SQL)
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
