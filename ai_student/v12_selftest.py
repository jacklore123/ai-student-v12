"""Independent V12 closed-loop self-test in a temporary database."""

from __future__ import annotations

import tempfile
from pathlib import Path

from ai_student.storage.database import TyploreStore
from ai_student.v12.acceleration_engine import AccelerationLearningEngine
from ai_student.v12.experiments import (
    run_correction_experiment,
    run_feedback_experiment,
    run_transfer_experiment,
)


def run_v12_selftest() -> tuple[bool, list[str]]:
    lines: list[str] = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            store = TyploreStore(Path(tmp) / "v12_selftest.db")
            try:
                feedback = run_feedback_experiment(store, run_id="selftest-a")
                assert feedback["same_initial_knowledge"]
                assert feedback["same_public_question"]
                assert feedback["comparison"]["B_error_type"] == "concept"
                assert (
                    feedback["comparison"]["A_next_action"]
                    != feedback["comparison"]["B_next_action"]
                )
                correction = run_correction_experiment(
                    store, run_id="selftest-b"
                )
                assert correction["error_corrected"]
                assert correction["different_question_ids"]
                transfer = run_transfer_experiment(store, run_id="selftest-c")
                assert transfer["new_question_not_same_id"]
                assert transfer["new_scenario_not_same_prompt"]
                assert transfer["transfer_outcome"] == "correct"
                full = AccelerationLearningEngine(store).complete_workflow(
                    "selftest-full"
                )
                assert full["outcomes"]["pretest"] == "incorrect"
                assert full["outcomes"]["posttest"] == "correct"
                assert full["outcomes"]["transfer"] == "correct"
                assert full["outcomes"]["delayed"] == "correct"
                assert full["complete_trace"]
                lines.extend([
                    "[PASS] V12 公开题与学生求解器隔离",
                    "[PASS] V12 实验 A：反馈差异",
                    "[PASS] V12 实验 B：跨题错误纠正",
                    "[PASS] V12 实验 C：未见情境迁移",
                    "[PASS] V12 完整学习周期轨迹",
                    "[PASS] V12 加速度多维状态、错误记忆与策略闭环",
                ])
            finally:
                store.close()
    except Exception as exc:
        lines.append(f"[FAIL] V12 自检：{type(exc).__name__}: {exc}")
        return False, lines
    return True, lines
