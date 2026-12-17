"""Legacy V9 helper retained for compatibility.

In V11 this helper initializes the current schema through TyploreStore after
creating a recoverable backup. V10-to-V11 migration has its own explicit tool.
No table is deleted or renamed.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from ai_student.storage.database import ALL_TABLES, TyploreStore


def _counts(db_path: Path) -> dict:
    connection = sqlite3.connect(str(db_path))
    try:
        return {
            table: connection.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
            for table in ALL_TABLES
        }
    finally:
        connection.close()


def migrate_database(source: Path, target: Path | None = None) -> dict:
    source = Path(source).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(str(source))
    target = Path(target).expanduser().resolve() if target else source
    target.parent.mkdir(parents=True, exist_ok=True)
    if source != target:
        shutil.copy2(source, target)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = target.with_name(target.name + ".pre_v10." + stamp + ".bak")
    shutil.copy2(target, backup)
    before = _counts(target)

    store = TyploreStore(target)
    try:
        schema = store.validate_schema()
    finally:
        store.close()
    after = _counts(target)
    if before != after:
        raise RuntimeError("migration changed row counts unexpectedly")
    report = {
        "source": str(source),
        "target": str(target),
        "backup": str(backup),
        "schema": schema,
        "row_counts_before": before,
        "row_counts_after": after,
        "status": "ok",
    }
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="安全迁移 V9 数据库到 V10")
    parser.add_argument("source", metavar="DB_PATH")
    parser.add_argument("--target")
    args = parser.parse_args(argv)
    report = migrate_database(
        Path(args.source),
        Path(args.target) if args.target else None,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
