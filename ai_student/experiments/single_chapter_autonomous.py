"""Reproducible single-chapter autonomous-loop experiments for V11.2."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ai_student.assessment import QuestionProvider
from ai_student.diagnosis import DiagnosisEngine
from ai_student.domain import LearningAction
from ai_student.engine import TyploreEngine
from ai_student.knowledge import KnowledgeEngine
from ai_student.services.autonomous_loop import AutonomousLoopService
from ai_student.storage.database import TyploreStore


INITIAL_STATE = {
    "K1": 0.80,
    "K2": 0.40,
    "K3": 0.60,
    "K4": 0.60,
    "K5": 0.60,
    "K6": 0.50,
}


def _ensure_course(store: TyploreStore) -> None:
    ids = {item["knowledge_id"] for item in store.list_knowledge_points("物理")}
    if not {"K1", "K2", "K3", "K4", "K5", "K6"}.issubset(ids):
        KnowledgeEngine(store).build_uniform_acceleration_mvp()


def register_experiment_questions(store: TyploreStore) -> None:
    """Register explicit synthetic questions; never label them as real."""

    _ensure_course(store)
    knowledge = KnowledgeEngine(store)
    graph = store.get_knowledge_graph("物理")
    source_id = graph["chapters"][0]["source_id"] if graph["chapters"] else None
    knowledge.add_material(
        "K2",
        "single_choice",
        "加速度概念的物理意义",
        "关于加速度的物理意义，下列说法正确的是？",
        rubric={
            "experiment_answer_key": "B",
            "experiment_wrong_answer": "A",
            "distractor_errors": {"A": "concept"},
        },
        answer="B",
        source_id=source_id,
        locator="synthetic/ab/K2-concept-01",
        difficulty=0.45,
        data_origin="simulated",
        purpose="independent_assessment",
        options=[
            "A. 速度越大，加速度越大",
            "B. 速度变化越快，加速度越大",
            "C. 位移越大，加速度越大",
            "D. 加速度方向一定与速度方向相同",
        ],
        review_status="approved",
        metadata={
            "question_id": "EXP-K2-CONCEPT-01",
            "question_type": "single_choice",
            "synthetic_experiment_fixture": True,
        },
    )
    knowledge.add_material(
        "K4",
        "single_choice",
        "匀变速运动错误类型诊断",
        "关于加速度和匀变速直线运动，下列说法正确的是？",
        rubric={
            "experiment_answer_key": "E",
            "distractor_errors": {
                "A": "concept",
                "B": "formula",
                "C": "calculation",
                "D": "graph",
            },
        },
        answer="E",
        source_id=source_id,
        locator="synthetic/errors/K4-types-01",
        difficulty=0.55,
        data_origin="simulated",
        purpose="independent_assessment",
        options=[
            "A. 速度越大，加速度一定越大",
            "B. 匀变速直线运动的位移都能直接用 x=vt 计算",
            "C. 数值题只要公式正确，不必检查单位",
            "D. v-t 图像中图线与时间轴围成的面积表示加速度",
            "E. v-t 图像中图线的斜率表示加速度",
        ],
        review_status="approved",
        metadata={
            "question_id": "EXP-K4-ERROR-TYPES-01",
            "question_type": "single_choice",
            "synthetic_experiment_fixture": True,
        },
    )


def _new_student(
    store: TyploreStore,
    student_id: str,
    values: Dict[str, float],
    timestamp: str,
) -> TyploreEngine:
    store.create_student(student_id, student_id, metadata={"data_origin": "simulated"})
    for knowledge_id, mastery in values.items():
        store.seed_knowledge_state(
            student_id,
            knowledge_id,
            mastery,
            confidence=0.5,
            data_origin="simulated",
            timestamp=timestamp,
        )
    engine = TyploreEngine(store, seed=112)
    engine.state_engine.ensure_state(student_id, timestamp)
    return engine


def _assessment_action(knowledge_id: str, target: str) -> LearningAction:
    return LearningAction(
        action_type="assessment",
        knowledge_point_id=knowledge_id,
        target=target,
        difficulty=0.5,
        duration_minutes=10,
        reason="同一独立题目的对照实验",
        strategy="independent_assessment",
    )


def _run_cases(
    store: TyploreStore,
    *,
    course_subject: str,
    values: Dict[str, float],
    cases: List[Dict[str, str]],
    knowledge_id: str,
    target: str,
) -> List[Dict[str, Any]]:
    provider = QuestionProvider(store)
    question = provider.select(knowledge_id, "independent_assessment")
    reports = []
    for case_index, case in enumerate(cases):
        student_id = case["student_id"]
        engine = _new_student(
            store, student_id, values, "2026-01-01T00:00:00Z"
        )
        loop = AutonomousLoopService(store, engine)
        before_state = engine.get_state(student_id).to_dict()
        before_diagnosis = DiagnosisEngine(store).diagnose(
            student_id, course_subject=course_subject
        )
        action = _assessment_action(knowledge_id, target)
        task = loop.prepare_task(
            student_id,
            action,
            mode="independent_assessment",
            seed=case_index,
        )
        result = loop.submit_answer(
            task.task_id,
            student_id,
            "submission-" + student_id,
            case["answer"],
            submitted_at=f"2026-01-02T10:{case_index:02d}:00Z",
            data_origin="simulated",
        )
        after_state = engine.get_state(student_id).to_dict()
        after_diagnosis = DiagnosisEngine(store).diagnose(
            student_id, course_subject=course_subject
        )
        next_action = engine.select_next_action(student_id, strategy="rule")
        decision = store.list_decision_records(student_id, limit=1)[0]
        target_candidates = [
            item for item in decision["candidates"]
            if item["knowledge_point_id"] == knowledge_id
        ]
        target_diagnosis = next(
            item
            for item in after_diagnosis["diagnoses"]
            if item["knowledge_id"] == knowledge_id
        )
        reports.append({
            "case": case["case"],
            "student_id": student_id,
            "student_id_used_by_strategy": False,
            "initial_state": before_state,
            "question": task.question.to_dict(),
            "submitted_answer": case["answer"],
            "grade": result["grade_result"],
            "event_id": result["event_id"],
            "assessment_id": result["assessment_id"],
            "before_diagnosis": before_diagnosis,
            "after_diagnosis": after_diagnosis,
            "target_diagnosis": target_diagnosis,
            "mastery_unchanged": (
                before_state["knowledge_mastery"]
                == after_state["knowledge_mastery"]
            ),
            "next_action": next_action.to_dict(),
            "decision_record": decision,
            "target_candidates": target_candidates,
            "data_origin": "simulated",
        })
    return reports


def run_ab_experiment(
    store: TyploreStore,
    *,
    run_id: str = "ab01",
) -> Dict[str, Any]:
    """Same state/question; graded concept error versus correct answer."""

    register_experiment_questions(store)
    question = QuestionProvider(store).select(
        "K2", "independent_assessment"
    )
    wrong = str(question.rubric["experiment_wrong_answer"])
    correct = str(question.rubric["experiment_answer_key"])
    cases = [
        {"student_id": run_id + "-a", "case": "加速度概念测试错误", "answer": wrong},
        {"student_id": run_id + "-b", "case": "加速度概念测试正确", "answer": correct},
    ]
    reports = _run_cases(
        store,
        course_subject="物理",
        values=INITIAL_STATE,
        cases=cases,
        knowledge_id="K2",
        target="加速度的物理意义",
    )
    a, b = reports
    def comparable_initial(state: Dict[str, Any]) -> Dict[str, Any]:
        value = dict(state)
        value.pop("student_id", None)
        return value

    return {
        "Experiment": "A_ACCELERATION_CONCEPT_AB",
        "data_origin": "simulated",
        "same_initial_state": (
            comparable_initial(a["initial_state"])
            == comparable_initial(b["initial_state"])
        ),
        "same_question": a["question"]["question_id"] == b["question"]["question_id"],
        "reports": reports,
        "comparison": {
            "A_grade": a["grade"],
            "B_grade": b["grade"],
            "A_error_type": a["grade"]["error_type"],
            "B_error_type": b["grade"]["error_type"],
            "A_next_action": a["next_action"]["action_type"],
            "B_next_action": b["next_action"]["action_type"],
            "A_candidate_scores": [
                item["score"] for item in a["target_candidates"]
            ],
            "B_candidate_scores": [
                item["score"] for item in b["target_candidates"]
            ],
            "mastery_unchanged_in_both": (
                a["mastery_unchanged"] and b["mastery_unchanged"]
            ),
        },
        "limitations": [
            "Only one knowledge point is measured in this experiment.",
            "The question bank is synthetic and marked simulated.",
            "Deterministic grading does not establish real learning efficacy.",
        ],
    }


def run_error_type_experiment(
    store: TyploreStore,
    *,
    run_id: str = "errors01",
) -> Dict[str, Any]:
    register_experiment_questions(store)
    question = QuestionProvider(store).select("K4", "independent_assessment")
    mapping = question.rubric["distractor_errors"]
    cases = [
        {
            "student_id": run_id + "-" + error_type,
            "case": error_type,
            "answer": answer,
        }
        for answer, error_type in mapping.items()
    ]
    reports = _run_cases(
        store,
        course_subject="物理",
        values={
            "K1": 0.80,
            "K2": 0.80,
            "K3": 0.80,
            "K4": 0.40,
            "K5": 0.80,
            "K6": 0.80,
        },
        cases=cases,
        knowledge_id="K4",
        target="匀变速直线运动基本公式",
    )
    return {
        "Experiment": "ERROR_TYPE_CORRECTION_ACTIONS",
        "data_origin": "simulated",
        "reports": reports,
        "comparison": {
            item["case"]: item["next_action"]["action_type"]
            for item in reports
        },
        "question_id": question.question_id,
    }


def write_experiment_reports(
    store: TyploreStore,
    output_dir: Path,
    *,
    run_id: str = "v112",
) -> Dict[str, str]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    ab = run_ab_experiment(store, run_id=run_id + "-ab")
    errors = run_error_type_experiment(store, run_id=run_id + "-err")
    json_path = output_dir / "v11_2_experiments.json"
    md_path = output_dir / "v11_2_experiment_report.md"
    json_path.write_text(
        json.dumps({"ab": ab, "error_types": errors}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    lines = [
        "# Typlore V11.2 单章节自主学习实验",
        "",
        "所有学生、答案、题目与评分均为 simulated，用于验证代码闭环，不代表真实学习效果。",
        "",
        "## A/B 概念测试",
        "",
        f"- 初始状态相同：{ab['same_initial_state']}",
        f"- 使用同一题：{ab['same_question']}",
        f"- A：{ab['comparison']['A_error_type']} → {ab['comparison']['A_next_action']}",
        f"- B：{ab['comparison']['B_error_type'] or '无错误'} → {ab['comparison']['B_next_action']}",
        f"- 独立测验后掌握度不变：{ab['comparison']['mastery_unchanged_in_both']}",
        "",
        "## 四类错误规划",
        "",
    ]
    for error_type, action in errors["comparison"].items():
        lines.append(f"- {error_type} → {action}")
    lines.extend([
        "",
        "## 限制",
        "",
        "- 题目为明确标记的合成实验题。",
        "- 评分是确定性规则，不等同于真实教师评分。",
        "- 实验只验证单章节闭环的数据流与可追溯性。",
    ])
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"json": str(json_path), "markdown": str(md_path)}
