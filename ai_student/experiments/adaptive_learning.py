"""Adaptive Learning Trajectory Experiment for V10.

All learning actions execute through the same TyploreEngine and persist into
the same SQLite ledger.  Synthetic students differ only in initial knowledge
distribution; routes are never assigned by student_id.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ai_student.domain import LearningAction, UnifiedStudentState
from ai_student.engine import TyploreEngine
from ai_student.storage.database import TyploreStore


SUBJECT = "物理"
CHAPTER = "必修一·匀变速直线运动"
GOAL_TEXT = "六个知识点达到掌握阈值并通过综合测验"
START_TIME = datetime(2026, 9, 1, 8, 0, 0, tzinfo=timezone.utc)

COURSE: List[Dict[str, Any]] = [
    {"knowledge_id": "K1", "name": "位移、速度和加速度的基本概念", "difficulty": 0.35, "prerequisites": [], "content": "位移是位置变化，速度描述位置变化快慢，加速度描述速度变化快慢。", "example": "比较两辆车的位移与速度。", "practice": ["概念辨析1", "概念辨析2"]},
    {"knowledge_id": "K2", "name": "加速度的物理意义", "difficulty": 0.40, "prerequisites": ["K1"], "content": "加速度是速度变化量与时间的比值，方向与速度变化量一致。", "example": "分析减速运动中加速度方向。", "practice": ["方向判断1", "方向判断2"]},
    {"knowledge_id": "K3", "name": "速度与时间的关系", "difficulty": 0.50, "prerequisites": ["K2"], "content": "匀变速直线运动中 v = v0 + at。", "example": "由初速度和加速度求末速度。", "practice": ["关系应用1", "关系应用2"]},
    {"knowledge_id": "K4", "name": "匀变速直线运动基本公式", "difficulty": 0.65, "prerequisites": ["K3"], "content": "位移公式 x = v0t + 1/2 at^2，速度位移关系 v^2-v0^2=2ax。", "example": "已知 v0、a、t 求位移。", "practice": ["公式应用1", "公式应用2"]},
    {"knowledge_id": "K5", "name": "v-t 图像分析", "difficulty": 0.65, "prerequisites": ["K2", "K3"], "content": "v-t 图像斜率表示加速度，图线与时间轴围成的面积表示位移。", "example": "由图像求加速度和位移。", "practice": ["图像分析1", "图像分析2"]},
    {"knowledge_id": "K6", "name": "综合问题解决与知识迁移", "difficulty": 0.80, "prerequisites": ["K4", "K5"], "content": "综合运用运动学公式、图像和分段过程解决追及相遇问题。", "example": "两车追及过程分段分析。", "practice": ["综合应用1", "综合应用2"]},
]

INITIAL_PROFILES: Dict[str, Dict[str, float]] = {
    "A": {"K1": 0.45, "K2": 0.20, "K3": 0.60, "K4": 0.60, "K5": 0.65, "K6": 0.50},
    "B": {"K1": 0.70, "K2": 0.65, "K3": 0.60, "K4": 0.25, "K5": 0.50, "K6": 0.30},
    "C": {"K1": 0.70, "K2": 0.65, "K3": 0.60, "K4": 0.55, "K5": 0.20, "K6": 0.30},
}


@dataclass(frozen=True)
class ExperimentConfig:
    repeats: int = 30
    seed: int = 20261217
    mastery_threshold: float = 0.80
    prerequisite_threshold: float = 0.55
    max_steps: int = 240
    time_budget_minutes: int = 3600
    delayed_days: int = 7
    comprehensive_threshold: float = 0.60
    transfer_threshold: float = 0.60
    action_gain_multiplier: Dict[str, float] = None

    def __post_init__(self):
        if self.action_gain_multiplier is None:
            object.__setattr__(
                self,
                "action_gain_multiplier",
                {
                    "learn_concept": 1.0,
                    "read_material": 0.85,
                    "worked_example": 0.95,
                    "practice": 1.10,
                    "graph_analysis": 1.05,
                    "formula_application": 1.05,
                    "review": 0.90,
                    "assessment": 1.00,
                    "rest": 0.0,
                },
            )


class SimulatedFeedbackModel:
    """Centralized, documented synthetic feedback assumptions."""

    def __init__(self, config: ExperimentConfig) -> None:
        self.config = config

    def prerequisite_factor(
        self, state: UnifiedStudentState, point: Dict[str, Any]
    ) -> float:
        prerequisites = point.get("prerequisites") or []
        if not prerequisites:
            return 1.0
        values = [
            state.knowledge_state[p].mastery
            if p in state.knowledge_state else 0.0
            for p in prerequisites
        ]
        return sum(1.0 for value in values if value >= self.config.prerequisite_threshold) / len(values)

    def simulate_outcome(
        self,
        state: UnifiedStudentState,
        action: LearningAction,
        point: Dict[str, Any],
        rng: random.Random,
    ) -> tuple[str, Dict[str, Any]]:
        if action.action_type == "rest":
            return "rest", {"simulated": True, "model": "v10.1-feedback/1"}
        item = state.knowledge_state.get(action.knowledge_point_id)
        mastery = item.mastery if item is not None else 0.0
        prereq = self.prerequisite_factor(state, point)
        cognitive = state.cognitive_state
        action_bonus = {
            "worked_example": 0.06,
            "read_material": 0.03,
            "learn_concept": 0.04,
            "practice": 0.02,
            "review": 0.03,
        }.get(action.action_type, 0.0)
        probability = (
            0.30
            + mastery * 0.55
            + prereq * 0.10
            + cognitive.attention * 0.10
            + cognitive.motivation * 0.05
            - cognitive.fatigue * 0.08
            - cognitive.confusion * 0.06
            - action.difficulty * 0.08
            + action_bonus
        )
        probability = max(0.05, min(0.95, probability))
        draw = rng.random()
        if draw < probability:
            outcome = "correct"
        elif draw < probability + 0.22:
            outcome = "partial"
        else:
            outcome = "incorrect"
        evidence = {
            "simulated": True,
            "model": "v10.1-feedback/1",
            "predicted_success_probability": round(probability, 4),
            "mastery_before": round(mastery, 4),
            "prerequisite_factor": round(prereq, 4),
            "action_multiplier": self.config.action_gain_multiplier.get(action.action_type, 1.0),
            "difficulty": action.difficulty,
            "cognitive_snapshot": {
                "attention": cognitive.attention,
                "fatigue": cognitive.fatigue,
                "motivation": cognitive.motivation,
                "confusion": cognitive.confusion,
            },
            "error_type": "" if outcome == "correct" else "simulated_" + action.action_type + "_error",
        }
        return outcome, evidence

    def comprehensive_score(self, state: UnifiedStudentState, rng: random.Random) -> float:
        values = [item.mastery for item in state.knowledge_state.values()]
        average = sum(values) / max(1, len(values))
        application = sum(item.application for item in state.knowledge_state.values()) / max(1, len(values))
        score = average * 0.65 + application * 0.20 + state.memory_strength * 0.10
        return round(max(0.0, min(1.0, score + rng.uniform(-0.04, 0.04))), 4)

    def delayed_retention(self, state: UnifiedStudentState, rng: random.Random) -> float:
        average = sum(item.mastery for item in state.knowledge_state.values()) / max(1, len(state.knowledge_state))
        retained = average * math.exp(-self.config.delayed_days / 60.0) * state.memory_strength
        return round(max(0.0, min(1.0, retained + rng.uniform(-0.03, 0.03))), 4)

    def transfer_score(self, state: UnifiedStudentState, rng: random.Random) -> float:
        item = state.knowledge_state.get("K6")
        if item is None:
            base = 0.0
        else:
            base = item.mastery * 0.35 + item.application * 0.25 + item.transfer * 0.30
        return round(max(0.0, min(1.0, base + rng.uniform(-0.04, 0.04))), 4)


class AdaptiveLearningExperiment:
    def __init__(
        self,
        store: TyploreStore,
        output_dir: Path,
        config: Optional[ExperimentConfig] = None,
    ) -> None:
        self.store = store
        self.output_dir = Path(output_dir)
        self.config = config or ExperimentConfig()
        self.feedback = SimulatedFeedbackModel(self.config)
        self.points = {item["knowledge_id"]: item for item in COURSE}
        self._ensure_course()

    def _ensure_course(self) -> None:
        for point in COURSE:
            self.store.upsert_knowledge_point(
                knowledge_id=point["knowledge_id"],
                subject=SUBJECT,
                chapter=CHAPTER,
                name=point["name"],
                description=point["content"],
                difficulty=point["difficulty"],
                prerequisites=point["prerequisites"],
                metadata={
                    "content": point["content"],
                    "worked_example": point["example"],
                    "practice_questions": point["practice"],
                    "goal": GOAL_TEXT,
                },
                data_origin="simulated",
            )

    def _prepare_student(self, student_id: str, profile: str) -> None:
        self.store.create_student(
            student_id,
            f"学生{profile}·{student_id}",
            metadata={
                "age": 15.0,
                "current_goal": GOAL_TEXT,
                "cognitive_state": {
                    "attention": 0.80,
                    "fatigue": 0.20,
                    "motivation": 0.70,
                    "confusion": 0.30,
                    "source": "simulated",
                    "algorithm_version": "experiment-default/1",
                },
                "memory_state": {
                    "recent_learning_events": [],
                    "important_experiences": [],
                    "known_blockers": [],
                    "learning_strategy_history": [],
                },
                "memory_strength": 0.90,
                "data_origin": "simulated",
            },
        )
        for knowledge_id, mastery in INITIAL_PROFILES[profile].items():
            self.store.seed_knowledge_state(
                student_id=student_id,
                knowledge_id=knowledge_id,
                mastery=mastery,
                confidence=0.5,
                last_practiced_at="2026-09-01T08:00:00Z",
                data_origin="simulated",
                timestamp="2026-09-01T08:00:00Z",
            )

    def _run_student(
        self,
        condition: str,
        profile: str,
        repeat_index: int,
        seed: int,
    ) -> Dict[str, Any]:
        student_id = f"exp-{condition}-{profile}-{repeat_index}-{seed}"
        self._prepare_student(student_id, profile)
        engine = TyploreEngine(self.store, seed=seed)
        engine.state_engine.ensure_state(student_id, "2026-09-01T08:00:00Z")
        rng = random.Random(seed * 100 + repeat_index * 10 + ord(profile))
        strategy = "fixed" if condition == "fixed" else "rule"
        fixed_sequence = [point["knowledge_id"] for point in COURSE]
        routes: List[Dict[str, Any]] = []
        prerequisite_violations = 0
        total_minutes = 0
        final_exam = 0.0
        for step in range(1, self.config.max_steps + 1):
            remaining_budget = self.config.time_budget_minutes - total_minutes
            if remaining_budget <= 0:
                break
            state = engine.get_state(student_id)
            timestamp = (
                START_TIME + timedelta(minutes=total_minutes)
            ).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            action = engine.select_next_action(
                student_id,
                strategy=strategy,
                context={
                    "subject": SUBJECT,
                    "goal_mastery": self.config.mastery_threshold,
                    "prerequisite_threshold": self.config.prerequisite_threshold,
                    "time_budget_minutes": remaining_budget,
                    "now": timestamp,
                    "fixed_sequence": fixed_sequence,
                },
            )
            point = self.points.get(action.knowledge_point_id)
            if point:
                violations = [
                    prerequisite
                    for prerequisite in point["prerequisites"]
                    if state.knowledge_state.get(prerequisite, None) is None
                    or state.knowledge_state[prerequisite].mastery < self.config.prerequisite_threshold
                ]
                prerequisite_violations += len(violations)
            masteries_before = {
                knowledge_id: state.knowledge_state[knowledge_id].mastery
                for knowledge_id in sorted(state.knowledge_state)
            }
            outcome, evidence = self.feedback.simulate_outcome(
                state, action, point or {"prerequisites": []}, rng
            )
            executed = engine.execute_action(
                student_id,
                action,
                outcome=outcome,
                timestamp=timestamp,
                data_origin="simulated",
                evidence=evidence,
            )
            after = engine.get_state(student_id)
            masteries_after = {
                knowledge_id: after.knowledge_state[knowledge_id].mastery
                for knowledge_id in sorted(after.knowledge_state)
            }
            routes.append({
                "step": step,
                "condition": condition,
                "profile": profile,
                "student_id": student_id,
                "action": action.to_dict(),
                "outcome": outcome,
                "event_id": executed["event_id"],
                "assessment_id": executed["assessment_id"],
                "transition_id": executed["transition_id"],
                "masteries_before": masteries_before,
                "masteries_after": masteries_after,
            })
            total_minutes += action.duration_minutes
            threshold_reached = all(
                after.knowledge_state[k].mastery >= self.config.mastery_threshold
                for k in self.points
                if k in after.knowledge_state
            ) and all(k in after.knowledge_state for k in self.points)
            if not threshold_reached:
                continue
            final_exam = self.feedback.comprehensive_score(after, rng)
            if final_exam >= self.config.comprehensive_threshold:
                break
        final_state = engine.get_state(student_id)
        delayed = self.feedback.delayed_retention(final_state, rng)
        transfer = self.feedback.transfer_score(final_state, rng)
        initial = INITIAL_PROFILES[profile]
        final_mastery = {
            key: final_state.knowledge_state[key].mastery
            for key in sorted(self.points)
        }
        goal_completion = (
            all(value >= self.config.mastery_threshold for value in final_mastery.values())
            and final_exam >= self.config.comprehensive_threshold
        )
        return {
            "student_id": student_id,
            "condition": condition,
            "profile": profile,
            "repeat": repeat_index,
            "seed": seed,
            "initial": initial,
            "routes": routes,
            "final_mastery": final_mastery,
            "mastery_before": sum(initial.values()) / len(initial),
            "mastery_after": sum(final_mastery.values()) / len(final_mastery),
            "mastery_gain": sum(final_mastery.values()) / len(final_mastery) - sum(initial.values()) / len(initial),
            "learning_time": total_minutes,
            "delayed_retention": delayed,
            "transfer_score": transfer,
            "comprehensive_exam": final_exam,
            "goal_completion": goal_completion,
            "prerequisite_violations": prerequisite_violations,
            "action_distribution": dict(Counter(item["action"]["action_type"] for item in routes)),
            "route_signature": tuple(
                item["action"]["knowledge_point_id"] for item in routes
            ),
        }

    def run(self) -> Dict[str, Any]:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        results = []
        for condition in ("adaptive", "fixed"):
            for repeat_index in range(self.config.repeats):
                seed = self.config.seed + repeat_index
                group = [
                    self._run_student(condition, profile, repeat_index, seed)
                    for profile in ("A", "B", "C")
                ]
                signatures = {item["route_signature"] for item in group}
                diversity = len(signatures) / float(len(group))
                for item in group:
                    item["route_diversity"] = diversity
                    results.append(item)
        summary = self._summary(results)
        artifacts = self._export(results)
        report = self._write_report(results, summary, artifacts)
        return {
            "config": asdict(self.config),
            "results": results,
            "summary": summary,
            "artifacts": {**artifacts, "report": str(report)},
        }

    @staticmethod
    def _summary(results: List[Dict[str, Any]]) -> Dict[str, Any]:
        summary = {}
        for condition in ("adaptive", "fixed"):
            items = [item for item in results if item["condition"] == condition]
            summary[condition] = {
                "students": len(items),
                "goal_completion_rate": sum(item["goal_completion"] for item in items) / max(1, len(items)),
                "route_diversity_mean": sum(item["route_diversity"] for item in items) / max(1, len(items)),
                "prerequisite_violations_mean": sum(item["prerequisite_violations"] for item in items) / max(1, len(items)),
                "mastery_before_mean": sum(item["mastery_before"] for item in items) / max(1, len(items)),
                "mastery_after_mean": sum(item["mastery_after"] for item in items) / max(1, len(items)),
                "mastery_gain_mean": sum(item["mastery_gain"] for item in items) / max(1, len(items)),
                "learning_time_mean": sum(item["learning_time"] for item in items) / max(1, len(items)),
                "delayed_retention_mean": sum(item["delayed_retention"] for item in items) / max(1, len(items)),
                "transfer_score_mean": sum(item["transfer_score"] for item in items) / max(1, len(items)),
                "failure_count": sum(not item["goal_completion"] for item in items),
            }
        return summary

    def _export(self, results: List[Dict[str, Any]]) -> Dict[str, str]:
        students_path = self.output_dir / "students.csv"
        routes_path = self.output_dir / "learning_routes.csv"
        mastery_path = self.output_dir / "knowledge_mastery.csv"
        metrics_path = self.output_dir / "experiment_metrics.csv"
        events_path = self.output_dir / "learning_events.csv"
        with students_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["student_id", "condition", "profile", "repeat", "seed", "mastery_before", "mastery_after", "goal_completion"])
            for item in results:
                writer.writerow([item["student_id"], item["condition"], item["profile"], item["repeat"], item["seed"], round(item["mastery_before"], 4), round(item["mastery_after"], 4), item["goal_completion"]])
        with routes_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["student_id", "condition", "profile", "step", "action_id", "action_type", "knowledge_point_id", "strategy", "duration_minutes", "outcome", "reason", "event_id", "transition_id"])
            for item in results:
                for route in item["routes"]:
                    action = route["action"]
                    writer.writerow([item["student_id"], item["condition"], item["profile"], route["step"], action["action_id"], action["action_type"], action["knowledge_point_id"], action["strategy"], action["duration_minutes"], route["outcome"], action["reason"], route["event_id"], route["transition_id"]])
        with mastery_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["student_id", "condition", "knowledge_id", "mastery_before", "mastery_after"])
            for item in results:
                for knowledge_id in sorted(item["final_mastery"]):
                    writer.writerow([item["student_id"], item["condition"], knowledge_id, item["initial"][knowledge_id], round(item["final_mastery"][knowledge_id], 4)])
        with metrics_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["student_id", "condition", "profile", "seed", "route_diversity", "prerequisite_violations", "mastery_before", "mastery_after", "mastery_gain", "learning_time", "delayed_retention", "transfer_score", "comprehensive_exam", "goal_completion", "action_distribution"])
            for item in results:
                writer.writerow([item["student_id"], item["condition"], item["profile"], item["seed"], round(item["route_diversity"], 4), item["prerequisite_violations"], round(item["mastery_before"], 4), round(item["mastery_after"], 4), round(item["mastery_gain"], 4), item["learning_time"], item["delayed_retention"], item["transfer_score"], item["comprehensive_exam"], item["goal_completion"], json.dumps(item["action_distribution"], ensure_ascii=False)])
        with events_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["student_id", "event_id", "timestamp", "day_index", "event_type", "knowledge_id", "action", "data_origin", "outcome"])
            for item in results:
                for event in self.store.query_events(item["student_id"]):
                    writer.writerow([event.student_id, event.event_id, event.timestamp, event.day_index, event.event_type, event.knowledge_id, event.action, event.data_origin, event.observation.get("outcome")])
        return {
            "students": str(students_path),
            "learning_events": str(events_path),
            "learning_routes": str(routes_path),
            "knowledge_mastery": str(mastery_path),
            "experiment_metrics": str(metrics_path),
        }

    def _write_report(self, results, summary, artifacts) -> Path:
        path = self.output_dir / "adaptive_learning_experiment_report.md"
        representative = {}
        for condition in ("adaptive", "fixed"):
            group = [
                item for item in results
                if item["condition"] == condition and item["repeat"] == 0
            ]
            representative[condition] = group
        lines = [
            "# 自适应学习轨迹实验报告",
            "",
            "本报告由 Typlore V10 `AdaptiveLearningExperiment` 自动生成。所有学生均为 synthetic/simulated 数据。",
            "",
            "## 实验条件",
            "",
            f"- 重复次数：{self.config.repeats}",
            f"- 基础随机种子：{self.config.seed}",
            f"- 掌握阈值：{self.config.mastery_threshold}",
            f"- 前置知识阈值：{self.config.prerequisite_threshold}",
            f"- 最大步数：{self.config.max_steps}",
            f"- 延迟复测天数：{self.config.delayed_days}",
            "- 自适应：RuleStrategy 每轮读取最新 TyploreEngine 状态决定目标。",
            "- 固定：FixedStrategy 按 K1→K6 固定顺序，并执行统一前置回补规则。",
            "",
            "## 学生初始状态",
            "",
            "| 学生 | K1 | K2 | K3 | K4 | K5 | K6 | 总掌握 |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for profile, values in INITIAL_PROFILES.items():
            lines.append(
                "| " + profile + " | " + " | ".join(f"{values[k]:.2f}" for k in sorted(values)) + f" | {sum(values.values()):.2f} |"
            )
        lines.extend(["", "## 实际学习路线（第 1 次重复）", ""])
        for condition in ("adaptive", "fixed"):
            for item in representative[condition]:
                route = " → ".join(
                    f"{r['action']['knowledge_point_id']}({r['action']['action_type']},{r['outcome']})"
                    for r in item["routes"]
                )
                lines.append(f"- {condition} · 学生{item['profile']}：{route}")
                lines.append(
                    f"  掌握 {item['mastery_before']:.3f} → {item['mastery_after']:.3f}，"
                    f"用时 {item['learning_time']} 分钟，延迟保持 {item['delayed_retention']:.3f}，"
                    f"迁移 {item['transfer_score']:.3f}，完成目标={item['goal_completion']}"
                )
        lines.extend(["", "## 汇总指标", "", "| 条件 | 目标完成率 | 路线多样性 | 前置违反均值 | 掌握提升 | 学习时间 | 延迟保持 | 迁移得分 | 失败数 |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
        for condition, value in summary.items():
            lines.append(
                f"| {condition} | {value['goal_completion_rate']:.3f} | {value['route_diversity_mean']:.3f} | "
                f"{value['prerequisite_violations_mean']:.3f} | {value['mastery_gain_mean']:.3f} | "
                f"{value['learning_time_mean']:.1f} | {value['delayed_retention_mean']:.3f} | "
                f"{value['transfer_score_mean']:.3f} | {value['failure_count']} |"
            )
        lines.extend([
            "",
            "## 失败案例",
            "",
        ])
        failures = [item for item in results if not item["goal_completion"]]
        if failures:
            for item in failures[:10]:
                lines.append(f"- {item['condition']} / {item['profile']} / seed={item['seed']} 未达到共同目标。")
        else:
            lines.append("- 本次运行没有未完成目标的学生。")
        lines.extend([
            "",
            "## 模型局限性",
            "",
            "- 这是模拟反馈实验，不能直接证明真实学生学习效果。",
            "- 正确概率、遗忘和迁移权重是可复现的规则假设，尚未用真实学生样本校准。",
            "- 路线差异仅由初始知识分布、统一规则、历史错误与前置关系产生，没有按 student_id 指定路线。",
            "- 延迟保持和迁移由独立探针计算，不将探针本身写成学习反馈。",
            "",
            "## 导出文件",
            "",
        ])
        for name, filename in artifacts.items():
            lines.append(f"- {name}: `{Path(filename).name}`")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path


def run_experiment(
    output_dir: Path,
    repeats: int = 30,
    seed: int = 20261217,
    mastery_threshold: float = 0.80,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    store = TyploreStore(db_path or Path(output_dir) / "adaptive_experiment.db")
    try:
        config = ExperimentConfig(
            repeats=repeats,
            seed=seed,
            mastery_threshold=mastery_threshold,
        )
        return AdaptiveLearningExperiment(store, output_dir, config).run()
    finally:
        store.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Typlore V10 自适应学习轨迹实验")
    parser.add_argument("--out", default="adaptive_experiment_output")
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--seed", type=int, default=20261217)
    parser.add_argument("--mastery-threshold", type=float, default=0.80)
    args = parser.parse_args(argv)
    result = run_experiment(
        Path(args.out), args.repeats, args.seed, args.mastery_threshold
    )
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    print(result["artifacts"]["report"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
