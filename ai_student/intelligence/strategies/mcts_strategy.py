"""Adapter exposing the mature legacy MCTS as an optional V10 strategy."""

from __future__ import annotations

import ai_student_legacy as legacy
from ai_student.domain import LearningAction, UnifiedStudentState


class LegacyMCTSStrategy:
    name = "legacy_mcts"

    ACTION_TYPES = {
        "jiangjie": "learn",
        "liti": "example",
        "fansi": "review",
        "hudong": "practice",
        "xiuxi": "rest",
    }

    def select(self, state: UnifiedStudentState, context=None) -> LearningAction:
        context = context or {}
        items = list(state.knowledge_state.values())

        def average(field: str) -> float:
            return (
                sum(float(getattr(item, field)) for item in items) / len(items)
                if items
                else 0.0
            )

        translated = legacy.StudentState()
        translated.attention = state.cognitive_state.attention
        translated.fatigue = state.cognitive_state.fatigue
        translated.retention = state.memory_strength
        translated.thinking_speed = 0.8 + 0.4 * state.memory_strength
        translated.dims = {
            "PER": state.cognitive_state.attention,
            "RUL": average("understanding"),
            "MOD": average("application"),
            "REA": average("mastery"),
            "INT": average("transfer"),
        }
        planner = legacy.MCTSPlanner(
            iterations=int(context.get("iterations", 32)),
            depth=int(context.get("depth", 3)),
        )
        day = max(0, int(state.current_day))
        stage = (
            state.learning_state.current_learning_stage
            or legacy.stage_of_day(day)[0]
        )
        weakest_mastery = (
            min(item.mastery for item in items) if items else 0.0
        )
        difficulty = float(
            context.get("difficulty", max(0.15, min(0.95, 1.0 - weakest_mastery)))
        )
        legacy_action, _stats, _elapsed = planner.decide(
            translated,
            day,
            difficulty,
            stage,
        )
        candidates = sorted(
            state.knowledge_state.values(),
            key=lambda item: (item.mastery, -item.application),
        )
        target = candidates[0] if candidates else None
        return LearningAction(
            action_type=self.ACTION_TYPES.get(legacy_action, "learn"),
            knowledge_point_id=target.concept_id if target else "",
            target=target.name if target else (state.learning_state.current_topic or "下一知识点"),
            difficulty=difficulty,
            duration_minutes=20,
            reason=(
                "旧版 MCTS 在统一状态映射后的克隆状态上推演后选择："
                + legacy_action
                + "；输入包含注意力、疲劳、记忆强度、知识掌握/理解/应用/迁移聚合与学习阶段"
            ),
            strategy=self.name,
            expected_effect="保留旧 MCTS 规划能力，同时使用统一状态作为输入",
            evaluation="通过统一事件闭环记录结果",
            update_basis="MCTS 选择、模拟结果、统一状态转移",
        )
