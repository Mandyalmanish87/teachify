"""Safe online SQLite backup, integrity check, and verified restore utilities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import shutil
import sqlite3


@dataclass(frozen=True)
class BackupResult:
    source_path: str
    backup_path: str
    byte_size: int
    sha256: str
    integrity: str
    created_at: str


@dataclass(frozen=True)
class RestoreResult:
    backup_path: str
    target_path: str
    safety_snapshot_path: str | None
    integrity: str
    restored_at: str


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(256 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def verify_sqlite_integrity(db_path: Path) -> str:
    """Run SQLite PRAGMA integrity_check and return 'ok' or raise RuntimeError."""
    if not db_path.is_file():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    try:
        conn.execute("PRAGMA busy_timeout = 10000;")
        rows = conn.execute("PRAGMA integrity_check;").fetchall()
        statuses = [str(r[0]) for r in rows if r]
        joined = "; ".join(statuses) if statuses else "empty_result"
        if joined.lower() != "ok":
            raise RuntimeError(f"SQLite integrity check failed for {db_path}: {joined}")
        return "ok"
    finally:
        conn.close()


def create_sqlite_backup(
    source_db: Path,
    backup_dir: Path,
    label: str | None = None,
) -> BackupResult:
    """Create a hot-consistent SQLite backup and verify integrity before and after."""
    source_resolved = source_db.resolve()
    verify_sqlite_integrity(source_resolved)

    backup_dir_resolved = backup_dir.resolve()
    backup_dir_resolved.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_label = ""
    if label:
        cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", label.strip()).strip(".-")
        if cleaned:
            safe_label = f"_{cleaned[:40]}"
    backup_path = (backup_dir_resolved / f"{source_resolved.stem}_{ts}{safe_label}.db").resolve()
    if backup_path == source_resolved or backup_path.exists():
        raise ValueError(f"Refusing to overwrite existing file at backup path: {backup_path}")

    src_conn = sqlite3.connect(str(source_resolved), timeout=10.0)
    dst_conn = sqlite3.connect(str(backup_path), timeout=10.0)
    try:
        src_conn.execute("PRAGMA busy_timeout = 10000;")
        dst_conn.execute("PRAGMA busy_timeout = 10000;")
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    integrity = verify_sqlite_integrity(backup_path)
    return BackupResult(
        source_path=str(source_resolved),
        backup_path=str(backup_path),
        byte_size=backup_path.stat().st_size,
        sha256=_sha256_file(backup_path),
        integrity=integrity,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def restore_sqlite_backup(
    backup_file: Path,
    target_db: Path,
    *,
    force_overwrite: bool = False,
) -> RestoreResult:
    """Restore a verified SQLite backup safely into target_db without losing prior state."""
    backup_resolved = backup_file.resolve()
    target_resolved = target_db.resolve()
    if backup_resolved == target_resolved:
        raise ValueError("Backup file and restore target cannot be the same file.")

    verify_sqlite_integrity(backup_resolved)

    if target_resolved.exists() and not force_overwrite:
        raise FileExistsError(
            f"Target database already exists ({target_resolved}). Pass force_overwrite=True "
            "after taking a pre-restore snapshot, or restore into a fresh path."
        )

    target_resolved.parent.mkdir(parents=True, exist_ok=True)
    safety_snapshot: Path | None = None
    if target_resolved.exists():
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safety_snapshot = target_resolved.with_name(
            f"{target_resolved.stem}.pre_restore_{ts}.bak"
        )
        shutil.copy2(target_resolved, safety_snapshot)

    src_conn = sqlite3.connect(str(backup_resolved), timeout=10.0)
    dst_conn = sqlite3.connect(str(target_resolved), timeout=10.0)
    try:
        src_conn.execute("PRAGMA busy_timeout = 10000;")
        dst_conn.execute("PRAGMA busy_timeout = 10000;")
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    integrity = verify_sqlite_integrity(target_resolved)
    return RestoreResult(
        backup_path=str(backup_resolved),
        target_path=str(target_resolved),
        safety_snapshot_path=str(safety_snapshot) if safety_snapshot else None,
        integrity=integrity,
        restored_at=datetime.now(timezone.utc).isoformat(),
    )
