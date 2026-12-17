import sqlite3
import tempfile
import unittest
from pathlib import Path

from ai_student.storage.database import DATABASE_SCHEMA_VERSION, TyploreStore
from tools.migrate_v9_to_v10 import migrate_database


class V10MigrationTests(unittest.TestCase):
    def test_v9_database_is_backed_up_and_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "v9.db"
            store = TyploreStore(source)
            store.create_student("v9-student", "V9学生")
            store.close()
            report = migrate_database(source, root / "v10.db")
            self.assertEqual(report["status"], "ok")
            self.assertTrue(Path(report["backup"]).is_file())
            self.assertEqual(
                report["row_counts_before"]["students"],
                report["row_counts_after"]["students"],
            )
            connection = sqlite3.connect(report["target"])
            try:
                self.assertEqual(
                    connection.execute("PRAGMA user_version").fetchone()[0],
                    DATABASE_SCHEMA_VERSION,
                )
            finally:
                connection.close()


if __name__ == "__main__":
    unittest.main()
