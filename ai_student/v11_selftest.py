"""Independent V11 self-test."""

from __future__ import annotations

import tempfile
from pathlib import Path

from ai_student.diagnosis import DiagnosisEngine
from ai_student.domain import LearningAction
from ai_student.engine import TyploreEngine
from ai_student.experiments.single_chapter_autonomous import run_ab_experiment
from ai_student.knowledge import KnowledgeEngine
from ai_student.memory import LearningMemoryService
from ai_student.storage.database import TyploreStore


def run_v11_selftest() -> tuple[bool, list[str]]:
    lines = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            store = TyploreStore(Path(tmp) / "v11.db")
            try:
                store.create_student("v11", "V11自检学生")
                knowledge = KnowledgeEngine(store)
                mvp = knowledge.build_uniform_acceleration_mvp()
                assert mvp["validation"]["nodes"] == 6
                for point_id, mastery in (
                    ("K1", 0.8), ("K2", 0.35), ("K3", 0.7),
                    ("K4", 0.4), ("K5", 0.65), ("K6", 0.3),
                ):
                    store.seed_knowledge_state(
                        "v11", point_id, mastery=mastery, data_origin="simulated"
                    )
                engine = TyploreEngine(store, seed=11)
                engine.state_engine.ensure_state("v11")
                action = engine.select_next_action("v11", strategy="rule")
                executed = engine.execute_action("v11", action, outcome="correct")
                assert executed["event_id"]
                decisions = store.list_decision_records("v11")
                assert decisions and len(decisions[0]["candidates"]) >= 1
                assert all(
                    "score" in candidate and "elimination_reason" in candidate
                    for candidate in decisions[0]["candidates"]
                )
                lines.append("[PASS] V11 教材知识结构与图校验")
                lines.append("[PASS] V11 决策候选、分数与淘汰原因持久化")
                before_test = engine.get_state("v11")
                assessment_result = engine.run_independent_assessment(
                    "v11",
                    LearningAction(
                        action_type="assessment",
                        knowledge_point_id="K4",
                        target="匀变速直线运动独立测验",
                        difficulty=0.7,
                        duration_minutes=30,
                        reason="验证测验不产生学习收益",
                        strategy="independent_test",
                    ),
                    outcome="correct",
                    data_origin="simulated",
                )
                after_test = engine.get_state("v11")
                assert assessment_result["assessment_only"]
                assert before_test.knowledge_state == after_test.knowledge_state
                assert before_test.memory_strength == after_test.memory_strength
                lines.append("[PASS] V11 独立测验与学习增益分流")
                diagnosis = DiagnosisEngine(store).diagnose("v11", persist=True)
                assert diagnosis["diagnoses"]
                assert diagnosis["diagnosis_id"]
                lines.append("[PASS] V11 证据诊断")
                memory = LearningMemoryService(store)
                memory.record_episode(
                    "v11", "完成一次学习", [executed["event_id"]],
                    source="simulated", confidence=0.8,
                )
                memory.build_stage_summary("v11")
                memory.consolidate_long_term("v11")
                assert memory.context("v11")["L1"]
                assert memory.context("v11")["L2"]
                assert memory.context("v11")["L3"]
                lines.append("[PASS] V11 分层记忆与证据引用")
                experiment = run_ab_experiment(store, run_id="selftest")
                comparison = experiment["comparison"]
                assert experiment["same_initial_state"]
                assert comparison["A_error_type"] == "concept"
                assert comparison["B_error_type"] is None
                assert comparison["A_next_action"] != comparison["B_next_action"]
                assert comparison["mastery_unchanged_in_both"]
                lines.append("[PASS] V11.2 自主出题、作答、评分与 A/B 闭环")
            finally:
                store.close()
    except Exception as exc:
        lines.append(f"[FAIL] V11 自检：{type(exc).__name__}: {exc}")
        return False, lines
    return True, lines
