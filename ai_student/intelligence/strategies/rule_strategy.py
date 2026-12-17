"""Transparent rule strategy over the existing learning planner.

The strategy returns full candidate actions, not only the winner. Scores are
simple policy priorities (not probabilities and not student mastery).
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Tuple

from ai_student.domain import LearningAction, UnifiedStudentState
from ai_student.knowledge.curriculum import CourseGraphService
from ai_student.storage.database import TyploreStore
from ai_student.trajectory.events import utc_now


class RuleStrategy:
    name = "rule"
    ALGORITHM_VERSION = "rule-policy/3"
    DURATIONS = {
        "learn_concept": 25,
        "graph_analysis": 25,
        "formula_application": 25,
        "error_diagnosis": 15,
        "worked_example": 20,
        "assessment": 30,
        "review": 15,
        "practice": 20,
    }

    def __init__(self, store: TyploreStore) -> None:
        self.store = store

    @staticmethod
    def _record(
        action: LearningAction,
        score: float,
        components: Dict[str, float],
        selected: bool,
        elimination_reason: str | None = None,
    ) -> Dict[str, Any]:
        return {
            "action": action.to_dict(),
            "action_type": action.action_type,
            "knowledge_point_id": action.knowledge_point_id,
            "target": action.target,
            "score": round(float(score), 6),
            "score_components": {
                key: round(float(value), 6) for key, value in components.items()
            },
            "selected": bool(selected),
            "status": "selected" if selected else "rejected",
            "reason": action.reason,
            "elimination_reason": elimination_reason,
        }

    @staticmethod
    def _rest_action(
        reason: str,
        duration: int,
        expected_effect: str = "降低疲劳，恢复学习效率",
    ) -> LearningAction:
        return LearningAction(
            action_type="rest",
            knowledge_point_id="",
            target="恢复注意力和疲劳",
            difficulty=0.0,
            duration_minutes=max(1, int(duration)),
            reason=reason,
            strategy="rule",
            expected_effect=expected_effect,
            evaluation="记录休息后的认知状态",
            update_basis="疲劳、注意力、休息事件",
        )

    def _ranked_raw(
        self, state: UnifiedStudentState, context: Dict[str, Any]
    ) -> List[Tuple[float, Dict[str, float], LearningAction, str | None]]:
        time_budget = float(context.get("time_budget_minutes", 60))
        rest_duration = max(1, min(10, int(time_budget) or 10))

        if state.cognitive_state.fatigue > 0.72:
            action = self._rest_action(
                f"疲劳 {state.cognitive_state.fatigue * 100:.0f}% 超过 72% 阈值",
                rest_duration,
            )
            return [(
                1.0 + state.cognitive_state.fatigue,
                {"fatigue_policy_priority": 1.0 + state.cognitive_state.fatigue},
                action,
                None,
            )]

        if context.get("fast_simulation") and state.knowledge_state:
            target = min(
                state.knowledge_state.values(),
                key=lambda item: (item.mastery, item.concept_id),
            )
            action = LearningAction(
                action_type="practice" if target.mastery < 0.55 else "review",
                knowledge_point_id=target.concept_id,
                target=target.name or target.concept_id,
                difficulty=max(0.1, min(0.95, 1.0 - target.mastery)),
                duration_minutes=max(1, min(20, int(time_budget) or 20)),
                reason="快速模拟：当前最薄弱知识点",
                strategy=self.name,
                expected_effect="提升最薄弱知识掌握和迁移",
                evaluation="同知识点变式练习",
                update_basis="正确率、理解、应用、迁移和遗忘水平",
            )
            score = 1.0 - target.mastery
            return [(score, {"mastery_deficit": score}, action, None)]

        subject = str(context.get("subject") or "")
        points = CourseGraphService(self.store).build(subject or None).points
        if not points and state.knowledge_state:
            # A legacy/simulation state may have knowledge projections without
            # a curriculum graph. Keep the V10 fast-simulation behavior.
            target = min(
                state.knowledge_state.values(),
                key=lambda item: (item.mastery, item.concept_id),
            )
            action = LearningAction(
                action_type="practice" if target.mastery < 0.55 else "review",
                knowledge_point_id=target.concept_id,
                target=target.name or target.concept_id,
                difficulty=max(0.1, min(0.95, 1.0 - target.mastery)),
                duration_minutes=max(1, min(20, int(time_budget) or 20)),
                reason="当前没有课程图谱，选择最薄弱的知识投影",
                strategy=self.name,
                expected_effect="提升最薄弱知识掌握和迁移",
                evaluation="同知识点变式练习",
                update_basis="正确率、理解、应用、迁移和遗忘水平",
            )
            score = 1.0 - target.mastery
            return [(score, {"mastery_deficit": score}, action, None)]
        if not points:
            action = LearningAction(
                action_type="learn",
                knowledge_point_id="",
                target=state.learning_state.current_topic or "基础学习",
                difficulty=0.5,
                duration_minutes=max(1, min(25, int(time_budget) or 25)),
                reason="当前没有知识状态，先学习一个知识点",
                strategy=self.name,
                expected_effect="建立第一条知识证据",
                evaluation="概念学习后的独立练习",
                update_basis="学习事件、评估、知识状态",
            )
            return [(0.0, {"no_curriculum": 0.0}, action, None)]

        goal = float(context.get("goal_mastery", 0.80))
        prerequisite_threshold = float(context.get("prerequisite_threshold", 0.55))
        now = str(context.get("now") or utc_now())
        assessments = self.store.query_assessments(state.student_id)
        errors = Counter(
            item.knowledge_id
            for item in assessments
            if item.knowledge_id and item.outcome in ("incorrect", "partial")
        )
        latest_error_types: Dict[str, str] = {}
        for item in assessments:
            if not item.knowledge_id:
                continue
            evidence = item.evidence if isinstance(item.evidence, dict) else {}
            if item.outcome in ("incorrect", "partial"):
                latest_error_types[item.knowledge_id] = str(
                    evidence.get("error_type") or "unspecified"
                ).lower()
            else:
                latest_error_types.pop(item.knowledge_id, None)
        due_ids = {
            item.knowledge_id
            for item in self.store.get_knowledge_states(state.student_id)
            if item.next_review_at and item.is_due(now)
        }

        def mastery(point_id: str) -> float:
            item = state.knowledge_state.get(point_id)
            return float(item.mastery) if item is not None else 0.0

        point_map = {item["knowledge_id"]: item for item in points}

        def first_unmet_leaf(point_id: str, trail=()) -> str:
            if point_id in trail:
                return point_id
            point = point_map.get(point_id, {"prerequisites": []})
            unmet = [
                prerequisite
                for prerequisite in point.get("prerequisites", [])
                if mastery(prerequisite) < prerequisite_threshold
            ]
            if unmet:
                return first_unmet_leaf(unmet[0], trail + (point_id,))
            return point_id

        ranked: List[Tuple[float, Dict[str, float], LearningAction, str | None]] = []
        for point in points:
            point_id = point["knowledge_id"]
            prerequisites = list(point.get("prerequisites") or [])
            unmet = [
                prerequisite
                for prerequisite in prerequisites
                if mastery(prerequisite) < prerequisite_threshold
            ]
            if unmet:
                target_id = first_unmet_leaf(unmet[0])
                target_point = point_map.get(
                    target_id,
                    {"knowledge_id": target_id, "name": target_id, "difficulty": 0.5},
                )
                reason_prefix = (
                    "知识点 %s 的前置 %s 未达到 %.0f%%"
                    % (point["name"], target_id, prerequisite_threshold * 100)
                )
            else:
                target_id = point_id
                target_point = point
                reason_prefix = "前置知识已满足"
            current_mastery = mastery(target_id)
            name = str(target_point.get("name") or target_id)

            error_type = latest_error_types.get(target_id, "")
            if target_id in due_ids:
                action_type = "review"
            elif error_type:
                if "concept" in error_type or "misconception" in error_type:
                    action_type = "error_diagnosis"
                elif "formula" in error_type or "equation" in error_type:
                    action_type = "formula_application"
                elif (
                    "calc" in error_type
                    or "arithmetic" in error_type
                    or "unit" in error_type
                ):
                    action_type = "worked_example"
                elif "graph" in error_type or "image" in error_type:
                    action_type = "graph_analysis"
                else:
                    action_type = (
                        "practice" if current_mastery < 0.60 else "review"
                    )
            elif errors[target_id] and current_mastery < 0.60:
                action_type = "practice"
            elif any(word in name for word in ("概念", "意义")):
                action_type = "learn_concept"
            elif "图像" in name:
                action_type = "graph_analysis"
            elif any(word in name for word in ("公式", "关系")):
                action_type = "formula_application"
            elif any(word in name for word in ("综合", "迁移")):
                action_type = "assessment"
            else:
                action_type = "practice"

            if time_budget < 10:
                duration = max(1, int(time_budget))
            else:
                duration = min(
                    self.DURATIONS.get(action_type, 20),
                    max(1, int(time_budget)),
                )
            deficit = max(0.0, goal - current_mastery)
            error_weight = errors[target_id] * 0.08
            due_bonus = 0.65 if target_id in due_ids else 0.0
            score = deficit + error_weight + due_bonus
            reason = (
                f"{reason_prefix}；当前掌握度 {current_mastery * 100:.0f}%，"
                f"目标 {goal * 100:.0f}%，历史错误/部分掌握 {errors[target_id]} 次，"
                f"最近错误类型 {error_type or '无'}，"
                f"复习需求 {'有' if target_id in due_ids else '无'}，"
                f"疲劳 {state.cognitive_state.fatigue * 100:.0f}%，"
                f"注意力 {state.cognitive_state.attention * 100:.0f}%，"
                f"时间预算 {time_budget:.0f} 分钟"
            )
            action = LearningAction(
                action_type=action_type,
                knowledge_point_id=target_id,
                target=name,
                difficulty=max(
                    0.1,
                    min(0.95, float(target_point.get("difficulty", 1.0 - current_mastery))),
                ),
                duration_minutes=duration,
                reason=reason,
                strategy=self.name,
                expected_effect="提升薄弱知识掌握和迁移",
                evaluation="同知识点变式练习",
                update_basis="正确率、理解、应用、迁移和遗忘水平",
            )
            components = {
                "mastery_deficit": deficit,
                "error_history_weight": error_weight,
                "review_due_bonus": due_bonus,
            }
            if current_mastery >= goal and target_id not in due_ids:
                ranked.append((
                    0.0,
                    components,
                    action,
                    "掌握度已达到共同目标且暂无到期复习，不优先安排",
                ))
            else:
                ranked.append((score, components, action, None))

        # Multiple dependents may fall back to the same target. Keep one
        # best-scoring candidate per target/action instead of duplicating it.
        deduplicated: Dict[
            Tuple[str, str],
            Tuple[float, Dict[str, float], LearningAction, str | None],
        ] = {}
        for item in ranked:
            key = (item[2].knowledge_point_id, item[2].action_type)
            existing = deduplicated.get(key)
            if existing is None or item[0] > existing[0]:
                deduplicated[key] = item
        ranked = list(deduplicated.values())

        active = [item for item in ranked if item[3] is None]
        if not active:
            action = self._rest_action(
                "所有知识点已达到目标且暂无到期复习",
                rest_duration,
                expected_effect="维持记忆与认知状态",
            )
            return [(
                0.0,
                {"goal_satisfied": 0.0},
                action,
                None,
            )]

        fatigue_value = state.cognitive_state.fatigue
        rest_score = 0.0 if fatigue_value <= 0.72 else 1.0 + fatigue_value
        ranked.append((
            rest_score,
            {"rest_below_fatigue_threshold": max(0.0, 0.72 - fatigue_value)},
            self._rest_action(
                f"疲劳 {fatigue_value * 100:.0f}% 未超过 72% 阈值",
                rest_duration,
            ),
            "疲劳尚未达到优先休息阈值",
        ))
        ranked.sort(
            key=lambda item: (-item[0], item[2].knowledge_point_id, item[2].action_type)
        )
        return ranked

    def ranked_candidates(
        self, state: UnifiedStudentState, context=None
    ) -> List[Dict[str, Any]]:
        context = dict(context or {})
        raw = self._ranked_raw(state, context)
        selected_index = next(
            (index for index, item in enumerate(raw) if item[3] is None),
            0,
        )
        selected_score = raw[selected_index][0]
        records = []
        for index, (score, components, action, elimination) in enumerate(raw):
            selected = index == selected_index
            if not selected and elimination is None:
                elimination = (
                    f"综合得分 {score:.3f} 低于已选动作 {selected_score:.3f}"
                )
            records.append(self._record(
                action,
                score,
                components,
                selected,
                elimination if not selected else None,
            ))
        return records

    def select(self, state: UnifiedStudentState, context=None) -> LearningAction:
        candidates = self.ranked_candidates(state, context)
        selected = next(item for item in candidates if item["selected"])
        payload = dict(selected["action"])
        payload.pop("estimated_duration", None)
        return LearningAction(**payload)
