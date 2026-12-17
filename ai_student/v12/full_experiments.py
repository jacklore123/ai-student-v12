"""Task-book experiments A/B/C using the complete acceleration engine."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ai_student.storage.database import TyploreStore

from .acceleration_engine import AccelerationLearningEngine
from .trajectory import V12TrajectoryService


def run_full_feedback_experiment(
    store: TyploreStore,
    *,
    run_id: str = "full-a",
) -> Dict[str, Any]:
    engine = AccelerationLearningEngine(store)
    reports = {}
    specifications = [
        (run_id + "-student-a", "accurate"),
        (run_id + "-student-b", "concept_misconception"),
    ]
    for student_id, solver_strategy in specifications:
        engine.create_student(student_id)
        initial = engine.store.get_current_state(student_id).state
        pre = engine.respond(
            student_id,
            role="independent_pre",
            mode="independent_assessment",
            solver_strategy=solver_strategy,
            submitted_at="2026-04-01T09:00:00Z",
            seed=1,
        )
        action = engine.choose_strategy(student_id)
        study = engine.respond(
            student_id,
            role="training",
            mode="practice",
            solver_strategy="accurate",
            submitted_at="2026-04-01T09:20:00Z",
            seed=2,
        )
        post = engine.respond(
            student_id,
            role="independent_post",
            mode="independent_assessment",
            solver_strategy="accurate",
            submitted_at="2026-04-01T09:40:00Z",
            seed=3,
        )
        engine.memory_service.record_strategy_outcome(
            student_id,
            engine.unit.unit_id,
            strategy_id=action["strategy_id"],
            score=post["cycle"]["evaluation"]["normalized_score"],
            evidence_id=post["cycle"]["assessment_id"],
            verified_on_new_question=True,
            timestamp="2026-04-01T09:40:00Z",
        )
        reports[student_id] = {
            "initial_state": initial,
            "pre": pre,
            "selected_action": action,
            "learning": study,
            "post": post,
            "next_action": engine.choose_strategy(student_id),
            "knowledge_profile": engine.profile_service.summary(
                student_id, engine.unit.unit_id
            ),
            "error_memory": engine.memory_service.error_memory(
                student_id, engine.unit.unit_id
            ),
            "trace": V12TrajectoryService(store).trace(student_id),
        }
    values = list(reports.values())
    return {
        "experiment": "A_FEEDBACK_DIFFERENCE_FULL",
        "data_origin": "simulated",
        "reports": reports,
        "comparison": {
            "same_initial_knowledge": (
                values[0]["initial_state"]["knowledge_mastery"]
                == values[1]["initial_state"]["knowledge_mastery"]
            ),
            "pre_outcomes": [v["pre"]["cycle"]["evaluation"]["outcome"] for v in values],
            "pre_error_types": [
                v["pre"]["cycle"]["evaluation"]["diagnostic_error_type"]
                for v in values
            ],
            "selected_actions": [v["selected_action"]["action"] for v in values],
            "post_outcomes": [v["post"]["cycle"]["evaluation"]["outcome"] for v in values],
            "post_error_types": [
                v["post"]["cycle"]["evaluation"]["error_type"] for v in values
            ],
            "next_actions": [v["next_action"]["action"] for v in values],
            "concept_estimates_after": [
                v["knowledge_profile"]["dimensions"]["concept_understanding"]["estimate"]
                for v in values
            ],
        },
    }


def run_full_correction_experiment(
    store: TyploreStore,
    *,
    run_id: str = "full-b",
) -> Dict[str, Any]:
    engine = AccelerationLearningEngine(store)
    report = engine.complete_workflow(run_id + "-student")
    error = next(iter(report["error_memory"]["errors"].values()), None)
    return {
        "experiment": "B_ERROR_CORRECTION_FULL",
        "data_origin": "simulated",
        **report,
        "comparison": {
            "initial_pretest": report["outcomes"]["pretest"],
            "error_type": error["error_type"] if error else None,
            "recommended_action": (
                report["strategies"][0]["action"]
                if report["strategies"] else None
            ),
            "targeted_learning": report["outcomes"]["targeted_learning"],
            "new_question_posttest": report["outcomes"]["posttest"],
            "error_status": error["status"] if error else None,
            "different_pre_post_question": (
                report["new_question_ids"]["pretest"]
                != report["new_question_ids"]["posttest"]
            ),
        },
    }


def run_full_transfer_experiment(
    store: TyploreStore,
    *,
    run_id: str = "full-c",
) -> Dict[str, Any]:
    engine = AccelerationLearningEngine(store)
    student_id = run_id + "-student"
    engine.create_student(student_id)
    training = engine.respond(
        student_id,
        role="training",
        mode="practice",
        solver_strategy="accurate",
        submitted_at="2026-05-01T09:00:00Z",
        seed=1,
    )
    transfer = engine.respond(
        student_id,
        role="transfer",
        mode="independent_assessment",
        solver_strategy="accurate",
        submitted_at="2026-05-02T09:00:00Z",
        seed=2,
    )
    delayed = engine.respond(
        student_id,
        role="delayed",
        mode="independent_assessment",
        solver_strategy="accurate",
        submitted_at="2026-05-05T09:00:00Z",
        seed=3,
    )
    train_public = training["cycle"]["learning_material"]["public_question"]
    transfer_public = transfer["cycle"]["learning_material"]["public_question"]
    delayed_public = delayed["cycle"]["learning_material"]["public_question"]
    return {
        "experiment": "C_TRANSFER_AND_DELAYED",
        "data_origin": "simulated",
        "training": training,
        "transfer": transfer,
        "delayed": delayed,
        "comparison": {
            "training_outcome": training["cycle"]["evaluation"]["outcome"],
            "transfer_outcome": transfer["cycle"]["evaluation"]["outcome"],
            "delayed_outcome": delayed["cycle"]["evaluation"]["outcome"],
            "question_ids": [
                train_public["question_id"],
                transfer_public["question_id"],
                delayed_public["question_id"],
            ],
            "all_question_ids_different": len({
                train_public["question_id"],
                transfer_public["question_id"],
                delayed_public["question_id"],
            }) == 3,
            "prompts_different": len({
                train_public["prompt"],
                transfer_public["prompt"],
                delayed_public["prompt"],
            }) == 3,
            "options_different": (
                transfer_public["options"] != train_public["options"]
                and delayed_public["options"] != transfer_public["options"]
            ),
            "delayed_role": delayed["cycle"]["role"],
            "retention_evidence_count": delayed["profile"]["dimensions"]["retention"]["evidence_count"],
        },
        "tracking": V12TrajectoryService(store).trace(student_id),
    }


def write_full_experiment_reports(
    store: TyploreStore,
    output_dir: Path,
    *,
    run_id: str = "full",
) -> Dict[str, str]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    a = run_full_feedback_experiment(store, run_id=run_id + "-a")
    b = run_full_correction_experiment(store, run_id=run_id + "-b")
    c = run_full_transfer_experiment(store, run_id=run_id + "-c")
    payload = {"experiment_a": a, "experiment_b": b, "experiment_c": c}
    json_path = output_dir / "v12_full_experiments.json"
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    md_path = output_dir / "v12_full_experiment_report.md"
    lines = [
        "# Typlore V12 完整闭环三实验报告",
        "",
        "所有学生、答案、学习单元和题目均为 simulated；评分规则为独立推断。",
        "",
        "## 实验 A：反馈差异",
        "",
        f"- 相同初始知识：{a['comparison']['same_initial_knowledge']}",
        f"- 前测结果：{a['comparison']['pre_outcomes']}",
        f"- 错误类型：{a['comparison']['pre_error_types']}",
        f"- 系统选择动作：{a['comparison']['selected_actions']}",
        f"- 后测结果：{a['comparison']['post_outcomes']}",
        f"- 概念维度估计：{a['comparison']['concept_estimates_after']}",
        "",
        "## 实验 B：错误纠正",
        "",
        f"- 前测：{b['comparison']['initial_pretest']}",
        f"- 错误类型：{b['comparison']['error_type']}",
        f"- 纠错动作：{b['comparison']['recommended_action']}",
        f"- 针对性学习：{b['comparison']['targeted_learning']}",
        f"- 新题后测：{b['comparison']['new_question_posttest']}",
        f"- 错误状态：{b['comparison']['error_status']}",
        f"- 前后题号不同：{b['comparison']['different_pre_post_question']}",
        "",
        "## 实验 C：迁移与延迟",
        "",
        f"- 训练/迁移/延迟结果：{c['comparison']['training_outcome']} / {c['comparison']['transfer_outcome']} / {c['comparison']['delayed_outcome']}",
        f"- 三题 ID 全不同：{c['comparison']['all_question_ids_different']}",
        f"- 三题情境全不同：{c['comparison']['prompts_different']}",
        f"- 选项随情境变化：{c['comparison']['options_different']}",
        "",
        "这些结果只证明单知识点代码闭环和证据链可以工作，不代表真实学生效果。",
    ]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"json": str(json_path), "markdown": str(md_path)}
