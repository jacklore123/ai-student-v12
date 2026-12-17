"""Evidence-backed multi-dimensional acceleration knowledge state."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional

from ai_student.storage.database import TyploreStore
from ai_student.trajectory.events import utc_now


DIMENSIONS = (
    "concept_understanding",
    "formula_understanding",
    "calculation",
    "application",
    "reasoning",
    "transfer",
    "retention",
)

STATUSES = {
    "not_learned",
    "touched_insufficient_evidence",
    "not_mastered",
    "emerging",
    "stable",
}


class V12KnowledgeProfileService:
    PREFIX = "v12.knowledge_profile."
    SCHEMA_VERSION = "typlore.v12.knowledge_profile/1"

    def __init__(self, store: TyploreStore) -> None:
        self.store = store

    @classmethod
    def _key(cls, student_id: str, unit_id: str) -> str:
        return cls.PREFIX + student_id + "." + unit_id

    def initialize(
        self,
        student_id: str,
        unit_id: str,
        *,
        prior_estimates: Optional[Dict[str, float]] = None,
        timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        existing = self.store.get_setting(self._key(student_id, unit_id))
        if isinstance(existing, dict):
            return existing
        prior_estimates = prior_estimates or {}
        dimensions = {}
        for dimension in DIMENSIONS:
            dimensions[dimension] = {
                "estimate": prior_estimates.get(dimension),
                "evidence_count": 0,
                "last_evidence_at": None,
                "evidence_sources": [],
                "confidence": 0.0,
                "status": "not_learned",
                "updates": [],
            }
        profile = {
            "schema_version": self.SCHEMA_VERSION,
            "student_id": student_id,
            "unit_id": unit_id,
            "dimensions": dimensions,
            "created_at": timestamp or utc_now(),
            "updated_at": timestamp or utc_now(),
        }
        self.store.set_setting(
            self._key(student_id, unit_id), profile, profile["created_at"]
        )
        return profile

    def get(self, student_id: str, unit_id: str) -> Dict[str, Any]:
        value = self.store.get_setting(self._key(student_id, unit_id))
        if not isinstance(value, dict):
            raise LookupError("knowledge profile has not been initialized")
        return value

    def apply_evidence(
        self,
        student_id: str,
        unit_id: str,
        *,
        evidence_id: str,
        dimension_weights: Dict[str, float],
        normalized_score: float,
        outcome: str,
        data_origin: str,
        source_type: str,
        timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update only dimensions supported by an actual graded response."""

        if not evidence_id:
            raise ValueError("an evidence_id is required for a knowledge update")
        timestamp = timestamp or utc_now()
        score = max(0.0, min(1.0, float(normalized_score)))
        with self.store.atomic():
            profile = self.get(student_id, unit_id)
            updated = deepcopy(profile)
            for dimension, weight in dimension_weights.items():
                if dimension not in DIMENSIONS:
                    continue
                state = updated["dimensions"][dimension]
                before = state["estimate"]
                previous_count = int(state["evidence_count"])
                new_count = previous_count + 1
                if before is None:
                    estimate = score
                else:
                    # Transparent recency baseline: each new graded response
                    # has meaningful influence, while later evidence cannot
                    # erase prior evidence completely.
                    alpha = 0.4
                    estimate = float(before) * (1.0 - alpha) + score * alpha
                state["estimate"] = round(max(0.0, min(1.0, estimate)), 6)
                state["evidence_count"] = new_count
                state["last_evidence_at"] = timestamp
                sources: List[str] = list(state["evidence_sources"])
                if data_origin not in sources:
                    sources.append(data_origin)
                state["evidence_sources"] = sources
                credibility = {
                    "real": 1.0,
                    "self_reported": 0.85,
                    "simulated": 0.8,
                    "inferred": 0.65,
                }.get(data_origin, 0.65)
                state["confidence"] = round(
                    min(0.95, (0.30 + 0.15 * new_count) * credibility), 6
                )
                outcomes = list(state.get("outcomes") or [])
                outcomes.append({
                    "score": score,
                    "outcome": outcome,
                    "source_type": source_type,
                    "evidence_id": evidence_id,
                })
                state["outcomes"] = outcomes[-12:]
                independent_success = sum(
                    1
                    for item in state["outcomes"]
                    if (
                        item["source_type"].startswith("independent")
                        or item["source_type"] in ("transfer", "delayed")
                    )
                    and item["score"] >= 0.8
                )
                if new_count == 1:
                    status = (
                        "touched_insufficient_evidence"
                        if score >= 0.5
                        else "not_mastered"
                    )
                elif (
                    new_count >= 3
                    and independent_success >= 2
                    and state["confidence"] >= 0.6
                    and float(state["estimate"]) >= 0.8
                ):
                    status = "stable"
                elif float(state["estimate"]) >= 0.65:
                    status = "emerging"
                else:
                    status = "not_mastered"
                state["status"] = status
                state["updates"].append({
                    "evidence_id": evidence_id,
                    "timestamp": timestamp,
                    "before": before,
                    "after": state["estimate"],
                    "score": score,
                    "weight": float(weight),
                    "source_type": source_type,
                    "data_origin": data_origin,
                    "status_after": status,
                })
            updated["updated_at"] = timestamp
            self.store.set_setting(
                self._key(student_id, unit_id), updated, timestamp
            )
            return updated

    def summary(self, student_id: str, unit_id: str) -> Dict[str, Any]:
        profile = self.get(student_id, unit_id)
        return {
            "student_id": student_id,
            "unit_id": unit_id,
            "dimensions": {
                key: {
                    "estimate": value["estimate"],
                    "confidence": value["confidence"],
                    "evidence_count": value["evidence_count"],
                    "status": value["status"],
                }
                for key, value in profile["dimensions"].items()
            },
        }
