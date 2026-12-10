"""CLI utility to verify and restore a SQLite backup safely."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import get_settings
from app.db.backup import restore_sqlite_backup


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore a verified SQLite backup.")
    parser.add_argument("--backup", type=Path, required=True, help="Path to backup .db file")
    parser.add_argument("--target", type=Path, default=None, help="Restore destination path")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow replacing an existing target database after creating a safety .bak copy",
    )
    args = parser.parse_args()

    settings = get_settings()
    target = args.target or settings.resolve_database_path()
    result = restore_sqlite_backup(
        backup_file=args.backup,
        target_db=target,
        force_overwrite=args.force,
    )
    print(json.dumps(asdict(result), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
