"""V12 first-phase experiments A, B and C using actual solver answers."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List

from ai_student.engine import TyploreEngine
from ai_student.storage.database import TyploreStore

from .bank import V12QuestionBank
from .coordinator import V12LearningCoordinator
from .solver import SimulatedStudentSolver
from .trajectory import V12TrajectoryService


BASE_STATE = {
    "K1": 0.80,
    "K2": 0.30,
    "K3": 0.50,
    "K4": 0.40,
    "K5": 0.70,
    "K6": 0.50,
}


def _create_student(
    store: TyploreStore,
    student_id: str,
    values: Dict[str, float],
) -> tuple[TyploreEngine, V12LearningCoordinator]:
    store.create_student(
        student_id,
        student_id,
        metadata={"data_origin": "simulated"},
    )
    for knowledge_id, mastery in values.items():
        store.seed_knowledge_state(
            student_id,
            knowledge_id,
            mastery,
            confidence=0.5,
            data_origin="simulated",
            timestamp="2026-02-01T00:00:00Z",
        )
    engine = TyploreEngine(store, seed=1201)
    engine.state_engine.ensure_state(student_id, "2026-02-01T00:00:00Z")
    return engine, V12LearningCoordinator(store, engine=engine)


def _question_public(value: Dict[str, Any]) -> Dict[str, Any]:
    return dict(value["public_question"])


def run_feedback_experiment(
    store: TyploreStore,
    *,
    run_id: str = "a01",
) -> Dict[str, Any]:
    """Experiment A: same state and public question, actual answers differ."""

    bank = V12QuestionBank(store)
    bank.register_course()
    solver = SimulatedStudentSolver()
    specs = [
        (run_id + "-a", "accurate", "学生通过自己的准确推理生成答案"),
        (
            run_id + "-b",
            "concept_misconception",
            "学生按自己的错误概念生成答案，尚未经过评分",
        ),
    ]
    reports = []
    for index, (student_id, strategy, description) in enumerate(specs):
        engine, coordinator = _create_student(store, student_id, BASE_STATE)
        task = coordinator.prepare_task(
            student_id,
            "K2",
            role="independent_pre",
            mode="independent_assessment",
        )
        before = engine.get_state(student_id).to_dict()
        # The task exposes only PublicQuestion data; no answer or rubric.
        self_public = _question_public(task)
        cycle = coordinator.solve_and_submit(
            task, solver=solver, strategy=strategy, seed=index
        )
        after = engine.get_state(student_id).to_dict()
        reports.append({
            "student_id": student_id,
            "solver_strategy": strategy,
            "condition_description": description,
            "public_question_seen_by_student": self_public,
            "student_answer": cycle["student_answer"],
            "evaluation": cycle["evaluation"],
            "before_knowledge": before["knowledge_mastery"],
            "after_knowledge": after["knowledge_mastery"],
            "mastery_unchanged_after_test": (
                before["knowledge_mastery"] == after["knowledge_mastery"]
            ),
            "next_action": cycle["next_action"],
            "cycle": cycle,
            "data_origins": cycle["data_origins"],
        })
    a, b = reports
    return {
        "experiment": "A_FEEDBACK_DIFFERENCE",
        "data_origin": "simulated",
        "same_initial_knowledge": a["before_knowledge"] == b["before_knowledge"],
        "same_public_question": (
            a["public_question_seen_by_student"]["question_id"]
            == b["public_question_seen_by_student"]["question_id"]
        ),
        "reports": reports,
        "comparison": {
            "A_generated_answer": a["student_answer"]["answer_text"],
            "B_generated_answer": b["student_answer"]["answer_text"],
            "A_grade": a["evaluation"]["outcome"],
            "B_grade": b["evaluation"]["outcome"],
            "A_error_type": a["evaluation"]["error_type"],
            "B_error_type": b["evaluation"]["error_type"],
            "A_next_action": a["next_action"]["action_type"],
            "B_next_action": b["next_action"]["action_type"],
            "mastery_unchanged_in_both": (
                a["mastery_unchanged_after_test"]
                and b["mastery_unchanged_after_test"]
            ),
        },
    }


def run_correction_experiment(
    store: TyploreStore,
    *,
    run_id: str = "b01",
) -> Dict[str, Any]:
    """Experiment B: misconception -> targeted study -> new test."""

    V12QuestionBank(store).register_course()
    solver = SimulatedStudentSolver()
    student_id = run_id + "-corrected"
    engine, coordinator = _create_student(store, student_id, BASE_STATE)
    pre_task = coordinator.prepare_task(
        student_id,
        "K2",
        role="independent_pre",
        mode="independent_assessment",
    )
    pre = coordinator.solve_and_submit(
        pre_task,
        solver=solver,
        strategy="concept_misconception",
        seed=1,
    )
    pre_state = engine.get_state(student_id).to_dict()

    study_task = coordinator.prepare_task(
        student_id,
        "K2",
        role="training",
        mode="practice",
    )
    study = coordinator.solve_and_submit(
        study_task,
        solver=solver,
        strategy="accurate",
        seed=2,
    )
    study_state = engine.get_state(student_id).to_dict()

    post_task = coordinator.prepare_task(
        student_id,
        "K2",
        role="independent_post",
        mode="independent_assessment",
    )
    post = coordinator.solve_and_submit(
        post_task,
        solver=solver,
        strategy="accurate",
        seed=3,
    )
    post_state = engine.get_state(student_id).to_dict()
    pre_id = pre["student_answer"]["question_id"]
    post_id = post["student_answer"]["question_id"]
    corrected = (
        pre["evaluation"]["outcome"] == "incorrect"
        and pre["evaluation"]["error_type"] == "concept"
        and study["evaluation"]["outcome"] == "correct"
        and post["evaluation"]["outcome"] == "correct"
        and pre_id != post_id
        and post["next_action"]["action_type"] != "error_diagnosis"
    )
    return {
        "experiment": "B_ERROR_CORRECTION",
        "student_id": student_id,
        "data_origin": "simulated",
        "pre_test": pre,
        "targeted_learning": study,
        "post_test_new_question": post,
        "different_question_ids": pre_id != post_id,
        "mastery": {
            "before": pre_state["knowledge_mastery"]["K2"],
            "after_targeted_learning": study_state["knowledge_mastery"]["K2"],
            "after_post_test": post_state["knowledge_mastery"]["K2"],
        },
        "error_corrected": corrected,
        "trace": V12TrajectoryService(store).trace(student_id),
    }


def run_transfer_experiment(
    store: TyploreStore,
    *,
    run_id: str = "c01",
) -> Dict[str, Any]:
    """Experiment C: training then a different unseen transfer question."""

    V12QuestionBank(store).register_course()
    solver = SimulatedStudentSolver()
    student_id = run_id + "-transfer"
    engine, coordinator = _create_student(store, student_id, BASE_STATE)
    training_task = coordinator.prepare_task(
        student_id,
        "K3",
        role="training",
        mode="practice",
    )
    training = coordinator.solve_and_submit(
        training_task,
        solver=solver,
        strategy="accurate",
        seed=11,
    )
    transfer_task = coordinator.prepare_task(
        student_id,
        "K3",
        role="transfer",
        mode="independent_assessment",
    )
    transfer = coordinator.solve_and_submit(
        transfer_task,
        solver=solver,
        strategy="accurate",
        seed=12,
    )
    train_public = training["learning_material"]["public_question"]
    transfer_public = transfer["learning_material"]["public_question"]
    return {
        "experiment": "C_KNOWLEDGE_TRANSFER",
        "student_id": student_id,
        "data_origin": "simulated",
        "training": training,
        "transfer_test": transfer,
        "training_question_id": train_public["question_id"],
        "transfer_question_id": transfer_public["question_id"],
        "new_question_not_same_id": (
            train_public["question_id"] != transfer_public["question_id"]
        ),
        "new_scenario_not_same_prompt": (
            train_public["prompt"] != transfer_public["prompt"]
        ),
        "training_outcome": training["evaluation"]["outcome"],
        "transfer_outcome": transfer["evaluation"]["outcome"],
        "transfer_role": transfer["role"],
        "trace": V12TrajectoryService(store).trace(student_id),
    }


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _wilson_interval(successes: int, total: int, z: float = 1.96) -> List[float]:
    if total <= 0:
        return [0.0, 0.0]
    p = successes / total
    denominator = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denominator
    margin = (
        z
        * math.sqrt(p * (1.0 - p) / total + z * z / (4.0 * total * total))
        / denominator
    )
    return [round(max(0.0, center - margin), 6), round(min(1.0, center + margin), 6)]


def run_repeated_experiments(
    store: TyploreStore,
    *,
    repeats: int = 3,
    run_id: str = "repeat",
    seed: int = 20261217,
) -> Dict[str, Any]:
    """Repeat A/B/C with deterministic run IDs and summarize outcomes."""

    count = max(1, int(repeats))
    records = []
    for index in range(count):
        prefix = f"{run_id}-r{index:03d}-s{seed + index}"
        a = run_feedback_experiment(store, run_id=prefix + "-a")
        b = run_correction_experiment(store, run_id=prefix + "-b")
        c = run_transfer_experiment(store, run_id=prefix + "-c")
        records.append({
            "repeat": index,
            "seed": seed + index,
            "run_prefix": prefix,
            "a_action_changed": (
                a["comparison"]["A_next_action"]
                != a["comparison"]["B_next_action"]
            ),
            "a_grades_independent": a["comparison"]["B_grade"] == "incorrect",
            "b_error_corrected": b["error_corrected"],
            "c_transfer_correct": c["transfer_outcome"] == "correct",
        })

    def summary(key: str) -> Dict[str, Any]:
        successes = sum(1 for item in records if item[key])
        return {
            "successes": successes,
            "total": count,
            "rate": round(successes / count, 6),
            "wilson_95": _wilson_interval(successes, count),
        }

    return {
        "data_origin": "simulated",
        "repeats": count,
        "seed_start": seed,
        "records": records,
        "summary": {
            "a_action_changed": summary("a_action_changed"),
            "a_independent_grading": summary("a_grades_independent"),
            "b_error_corrected": summary("b_error_corrected"),
            "c_transfer_correct": summary("c_transfer_correct"),
        },
        "limitations": [
            "Repeated runs use different student IDs and timestamps but deterministic offline reasoning rules.",
            "Wilson intervals describe run-to-run stability, not real student generalization.",
        ],
    }


def write_v12_experiment_reports(
    store: TyploreStore,
    output_dir: Path,
    *,
    run_id: str = "v12",
    repeats: int = 1,
    seed: int = 20261217,
) -> Dict[str, str]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    a = run_feedback_experiment(store, run_id=run_id + "-a")
    b = run_correction_experiment(store, run_id=run_id + "-b")
    c = run_transfer_experiment(store, run_id=run_id + "-c")
    repeated = (
        run_repeated_experiments(
            store,
            repeats=repeats,
            run_id=run_id + "-series",
            seed=seed,
        )
        if repeats > 1
        else None
    )
    payload = {
        "experiment_a": a,
        "experiment_b": b,
        "experiment_c": c,
        "repeated_runs": repeated,
    }
    json_path = output_dir / "v12_first_phase_experiments.json"
    _write_json(json_path, payload)
    md_path = output_dir / "v12_first_phase_experiment_report.md"
    lines = [
        "# Typlore V12 自主学习闭环实验结果",
        "",
        "所有学生、答案生成器、题库和轨迹均标记为 simulated；评分由独立规则评估器产生。",
        "",
        "## 实验 A：反馈差异",
        "",
        f"- 初始知识状态相同：{a['same_initial_knowledge']}",
        f"- 学生看到同一公开题：{a['same_public_question']}",
        f"- A 自主答案 {a['comparison']['A_generated_answer']} → {a['comparison']['A_grade']} → {a['comparison']['A_next_action']}",
        f"- B 自主答案 {a['comparison']['B_generated_answer']} → {a['comparison']['B_grade']}({a['comparison']['B_error_type']}) → {a['comparison']['B_next_action']}",
        f"- 独立测验没有制造掌握度增长：{a['comparison']['mastery_unchanged_in_both']}",
        "",
        "## 实验 B：错误纠正",
        "",
        f"- 前测：{b['pre_test']['evaluation']['outcome']}，错误类型 {b['pre_test']['evaluation']['error_type']}",
        f"- 针对性学习：{b['targeted_learning']['evaluation']['outcome']}",
        f"- 新题后测：{b['post_test_new_question']['evaluation']['outcome']}",
        f"- 前后使用不同题目：{b['different_question_ids']}",
        f"- 错误得到纠正：{b['error_corrected']}",
        "",
        "## 实验 C：知识迁移",
        "",
        f"- 训练题：{c['training_question_id']} → {c['training_outcome']}",
        f"- 迁移新题：{c['transfer_question_id']} → {c['transfer_outcome']}",
        f"- 新题 ID 不同：{c['new_question_not_same_id']}",
        f"- 新题情境不同：{c['new_scenario_not_same_prompt']}",
        "",
        "## 重复性",
        "",
        (
            f"- 重复 {repeated['repeats']} 次；A 行动差异率 {repeated['summary']['a_action_changed']['rate']:.3f}，"
            f"B 纠错率 {repeated['summary']['b_error_corrected']['rate']:.3f}，"
            f"C 迁移正确率 {repeated['summary']['c_transfer_correct']['rate']:.3f}。"
            if repeated
            else "- 本次运行单次实验；可使用 --repeats 进行重复性检查。"
        ),
        "",
        "## 结论边界",
        "",
        "这些结果证明离线代码能够完成公开题、自主答案、独立评分、证据更新和重规划的闭环验证。",
        "它们不代表真实学生学习效果，也不能替代真实模型或真实学生的外部验证。",
    ]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"json": str(json_path), "markdown": str(md_path)}
