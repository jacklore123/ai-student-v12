"""Safe, backup-first migration of a V10 SQLite database to V11 schema 4."""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from ai_student.storage.database import DATABASE_SCHEMA_VERSION, TyploreStore


def _counts(db_path: Path) -> dict[str, int]:
    connection = sqlite3.connect(str(db_path))
    try:
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        ]
        return {
            table: int(
                connection.execute('SELECT COUNT(*) FROM "' + table + '"').fetchone()[0]
            )
            for table in sorted(tables)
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
    backup = target.with_name(target.name + ".pre_v11." + stamp + ".bak")
    shutil.copy2(target, backup)
    before = _counts(target)

    store = TyploreStore(target)
    try:
        schema = store.validate_schema()
        if schema["schema_version"] != DATABASE_SCHEMA_VERSION:
            raise RuntimeError("database did not reach V11 schema version")
    finally:
        store.close()

    after = _counts(target)
    changed = {
        table: {"before": count, "after": after.get(table)}
        for table, count in before.items()
        if after.get(table) != count
    }
    if changed:
        raise RuntimeError(
            "migration changed existing table row counts: "
            + json.dumps(changed, ensure_ascii=False)
        )
    return {
        "source": str(source),
        "target": str(target),
        "backup": str(backup),
        "schema_version": DATABASE_SCHEMA_VERSION,
        "row_counts_before": before,
        "new_tables": sorted(set(after) - set(before)),
        "status": "ok",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="备份并迁移 V10 数据库到 V11")
    parser.add_argument("source", metavar="DB_PATH")
    parser.add_argument("--target")
    args = parser.parse_args(argv)
    report = migrate_database(
        Path(args.source), Path(args.target) if args.target else None
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
