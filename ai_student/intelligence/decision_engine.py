"""Unified strategy dispatcher for V10."""

from __future__ import annotations

from typing import Any, Dict, Optional

from ai_student.domain import LearningAction, UnifiedStudentState
from ai_student.intelligence.strategies import FixedStrategy, LegacyMCTSStrategy, RuleStrategy
from ai_student.storage.database import TyploreStore


class DecisionEngine:
    """All strategies receive one state contract and return LearningAction."""

    def __init__(self, store: TyploreStore) -> None:
        self.store = store
        self._strategies = {
            "rule": RuleStrategy(store),
            "legacy_mcts": LegacyMCTSStrategy(),
            "fixed": FixedStrategy(store),
        }

    def select_next_action(
        self,
        student_state: UnifiedStudentState,
        context: Optional[Dict[str, Any]] = None,
    ) -> LearningAction:
        context = dict(context or {})
        strategy_name = str(context.get("strategy") or "rule")
        strategy = self._strategies.get(strategy_name)
        if strategy is None:
            raise ValueError("unknown decision strategy: " + strategy_name)
        ranker = getattr(strategy, "ranked_candidates", None)
        if callable(ranker):
            candidates = ranker(student_state, context)
            chosen = next(item for item in candidates if item.get("selected"))
            payload = dict(chosen["action"])
            payload.pop("estimated_duration", None)
            action = LearningAction(**payload)
        else:
            action = strategy.select(student_state, context)
            candidates = [{
                "action": action.to_dict(),
                "action_type": action.action_type,
                "knowledge_point_id": action.knowledge_point_id,
                "target": action.target,
                "score": 1.0,
                "score_components": {"strategy_selected": 1.0},
                "selected": True,
                "status": "selected",
                "reason": action.reason,
                "elimination_reason": None,
            }]
        if context.get("record_decision", True) and self.store.get_student(student_state.student_id):
            selected = action.to_dict()
            self.store.save_decision_record(
                student_id=student_state.student_id,
                strategy=strategy_name,
                selected_action=selected,
                candidates=candidates,
                context={
                    "strategy": strategy_name,
                    "context": context,
                    "state_updated_at": student_state.updated_at,
                    "state_day_index": student_state.current_day,
                    "algorithm_version": getattr(
                        strategy, "ALGORITHM_VERSION", "decision-engine/v11"
                    ),
                },
                model_version="%s/decision-engine-v11" % getattr(
                    strategy, "ALGORITHM_VERSION", "decision-engine"
                ),
                timestamp=context.get("now"),
            )
        return action
