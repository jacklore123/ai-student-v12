"""Independent V10 self-test: unified engine, loop, 4380-day path, export."""

from __future__ import annotations

import tempfile
from pathlib import Path

from ai_student.engine import TyploreEngine
from ai_student.storage.database import TyploreStore


def run_v10_selftest(include_4380: bool = True) -> tuple[bool, list[str]]:
    lines = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = TyploreStore(root / "selftest.db")
            try:
                store.create_student("selftest", "V10自检学生")
                store.upsert_knowledge_point(
                    "selftest-k", "物理", "自检", "加速度", data_origin="simulated"
                )
                store.seed_knowledge_state(
                    "selftest", "selftest-k", mastery=0.1,
                    data_origin="simulated",
                )
                engine = TyploreEngine(store, seed=7)
                result = engine.run_learning_cycle("selftest", outcome="correct")
                assert result["execution"]["transition_id"]
                assert len(store.query_events("selftest")) == 1
                assert len(store.query_assessments("selftest")) == 1
                lines.append("[PASS] V10 统一学习循环")
                days = 4380 if include_4380 else 30
                simulated = engine.simulate_days("selftest", days, seed=7)
                assert simulated["completed_days"] == days
                assert len(store.query_events("selftest")) == days + 1
                lines.append(f"[PASS] V10 {days} 天持久化模拟")
                exported = engine.export_trajectory("selftest", root / "export")
                assert Path(exported["events"]).is_file()
                lines.append("[PASS] V10 统一轨迹导出")
            finally:
                store.close()
    except Exception as exc:
        lines.append(f"[FAIL] V10 自检：{type(exc).__name__}: {exc}")
        return False, lines
    return True, lines
