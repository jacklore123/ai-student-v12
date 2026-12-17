"""Unified action contract returned by every V10 decision strategy."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict
from uuid import uuid4


@dataclass(frozen=True)
class LearningAction:
    action_type: str
    knowledge_point_id: str
    target: str
    difficulty: float
    duration_minutes: int
    reason: str
    strategy: str
    expected_effect: str = ""
    evaluation: str = ""
    update_basis: str = ""
    action_id: str = field(default_factory=lambda: uuid4().hex)

    def __post_init__(self) -> None:
        if not self.action_type.strip():
            raise ValueError("action_type is required")
        if not self.strategy.strip():
            raise ValueError("strategy is required")
        if not 0.0 <= float(self.difficulty) <= 1.0:
            raise ValueError("difficulty must be between 0 and 1")
        if int(self.duration_minutes) < 1:
            raise ValueError("duration_minutes must be positive")

    def to_dict(self) -> Dict[str, Any]:
        value = asdict(self)
        value["estimated_duration"] = value["duration_minutes"]
        return value
