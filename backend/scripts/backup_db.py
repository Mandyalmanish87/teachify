"""CLI utility to create and verify a hot SQLite backup of AI Learning Studio."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import get_settings
from app.db.backup import create_sqlite_backup


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a verified SQLite backup.")
    parser.add_argument("--source", type=Path, default=None, help="Source SQLite DB path")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory for backup files")
    parser.add_argument("--label", type=str, default="manual", help="Optional backup label")
    args = parser.parse_args()

    settings = get_settings()
    source = args.source or settings.resolve_database_path()
    output_dir = args.output_dir or (settings.resolve_storage_dir() / "backups")

    result = create_sqlite_backup(source_db=source, backup_dir=output_dir, label=args.label)
    print(json.dumps(asdict(result), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
