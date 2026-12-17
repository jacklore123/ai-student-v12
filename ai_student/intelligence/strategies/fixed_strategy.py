"""Fixed curriculum-order control strategy with a shared prerequisite guard."""

from __future__ import annotations

from ai_student.domain import LearningAction, UnifiedStudentState
from ai_student.knowledge.curriculum import CourseGraphService
from ai_student.storage.database import TyploreStore


class FixedStrategy:
    name = "fixed"

    def __init__(self, store: TyploreStore) -> None:
        self.store = store

    def select(self, state: UnifiedStudentState, context=None) -> LearningAction:
        context = context or {}
        sequence = list(context.get("fixed_sequence") or [])
        points = CourseGraphService(self.store).build(
            str(context.get("subject") or "") or None
        ).point_map()
        if not sequence:
            sequence = sorted(points)
        if not sequence:
            return LearningAction(
                action_type="learn_concept",
                knowledge_point_id="",
                target="基础学习",
                difficulty=0.5,
                duration_minutes=20,
                reason="没有课程知识点",
                strategy=self.name,
            )
        threshold = float(context.get("prerequisite_threshold", 0.55))
        goal = float(context.get("goal_mastery", 0.80))

        def mastery(point_id: str) -> float:
            item = state.knowledge_state.get(point_id)
            return float(item.mastery) if item is not None else 0.0

        target_id = sequence[0]
        guard_reason = "按统一固定课程顺序"
        for point_id in sequence:
            if mastery(point_id) >= goal:
                continue
            point = points.get(point_id, {"name": point_id, "prerequisites": []})
            unmet = [
                prerequisite
                for prerequisite in (point.get("prerequisites") or [])
                if mastery(prerequisite) < threshold
            ]
            if unmet:
                target_id = unmet[0]
                guard_reason = (
                    f"固定顺序到达 {point_id}，但前置 {target_id} 未达到 "
                    f"{threshold * 100:.0f}%，按统一前置规则回补"
                )
                break
            target_id = point_id
            break
        point = points.get(target_id, {"name": target_id, "difficulty": 0.5})
        name = str(point.get("name") or target_id)
        if any(word in name for word in ("概念", "意义")):
            action_type = "learn_concept"
        elif "图像" in name:
            action_type = "graph_analysis"
        elif any(word in name for word in ("公式", "关系")):
            action_type = "formula_application"
        elif any(word in name for word in ("综合", "迁移")):
            action_type = "assessment"
        else:
            action_type = "practice"
        return LearningAction(
            action_type=action_type,
            knowledge_point_id=target_id,
            target=name,
            difficulty=max(0.1, min(0.95, float(point.get("difficulty", 0.5)))),
            duration_minutes=20,
            reason=(
                f"{guard_reason}；目标 {target_id} 当前掌握度 "
                f"{mastery(target_id) * 100:.0f}%"
            ),
            strategy=self.name,
            expected_effect="按固定课程顺序覆盖相同知识点",
            evaluation="统一模拟练习反馈",
            update_basis="固定策略结果与统一状态更新",
        )
