"""Persistent error, learning-strategy and effectiveness memory for V12."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List

from ai_student.storage.database import TyploreStore
from ai_student.trajectory.events import utc_now


class V12LearningMemoryService:
    ERROR_PREFIX = "v12.error_memory."
    STRATEGY_PREFIX = "v12.strategy_history."

    def __init__(self, store: TyploreStore) -> None:
        self.store = store

    def _error_key(self, student_id: str, unit_id: str) -> str:
        return self.ERROR_PREFIX + student_id + "." + unit_id

    def _strategy_key(self, student_id: str, unit_id: str) -> str:
        return self.STRATEGY_PREFIX + student_id + "." + unit_id

    def record_evaluation(
        self,
        student_id: str,
        unit_id: str,
        *,
        response_id: str,
        question_id: str,
        role: str,
        evaluation: Dict[str, Any],
        evidence_id: str,
        timestamp: str | None = None,
    ) -> Dict[str, Any]:
        timestamp = timestamp or utc_now()
        with self.store.atomic():
            key = self._error_key(student_id, unit_id)
            memory = self.store.get_setting(key)
            if not isinstance(memory, dict):
                memory = {
                    "schema_version": "typlore.v12.error_memory/1",
                    "student_id": student_id,
                    "unit_id": unit_id,
                    "errors": {},
                    "history": [],
                }
            updated = deepcopy(memory)
            error_type = evaluation.get("diagnostic_error_type")
            if error_type:
                entry = updated["errors"].get(error_type) or {
                    "error_type": error_type,
                    "occurrences": 0,
                    "first_at": timestamp,
                    "recommended_action": evaluation.get(
                        "recommended_correction_action"
                    ),
                    "question_ids": [],
                    "response_ids": [],
                    "evidence_ids": [],
                    "status": "active",
                }
                entry["occurrences"] += 1
                entry["last_at"] = timestamp
                entry["status"] = "active"
                for field, value in (
                    ("question_ids", question_id),
                    ("response_ids", response_id),
                    ("evidence_ids", evidence_id),
                ):
                    if value and value not in entry[field]:
                        entry[field].append(value)
                updated["errors"][error_type] = entry
                updated["history"].append({
                    "kind": "error",
                    "timestamp": timestamp,
                    "error_type": error_type,
                    "question_id": question_id,
                    "response_id": response_id,
                    "evidence_id": evidence_id,
                    "basis": evaluation.get("error_basis"),
                })
            elif role in ("independent_post", "transfer", "delayed"):
                active = [
                    entry for entry in updated["errors"].values()
                    if entry.get("status") == "active"
                ]
                if active:
                    latest = max(active, key=lambda item: item.get("last_at", ""))
                    latest["status"] = "resolved"
                    latest["resolved_at"] = timestamp
                    latest["resolved_by_question_id"] = question_id
                    latest["verification_evidence_id"] = evidence_id
                    updated["history"].append({
                        "kind": "resolution",
                        "timestamp": timestamp,
                        "error_type": latest["error_type"],
                        "new_question_id": question_id,
                        "evidence_id": evidence_id,
                    })
            self.store.set_setting(key, updated, timestamp)
            return updated

    def error_memory(self, student_id: str, unit_id: str) -> Dict[str, Any]:
        value = self.store.get_setting(self._error_key(student_id, unit_id))
        if isinstance(value, dict):
            return value
        return {
            "schema_version": "typlore.v12.error_memory/1",
            "student_id": student_id,
            "unit_id": unit_id,
            "errors": {},
            "history": [],
        }

    def latest_active_error(self, student_id: str, unit_id: str) -> Dict[str, Any] | None:
        errors = self.error_memory(student_id, unit_id)["errors"].values()
        active = [item for item in errors if item.get("status") == "active"]
        return max(active, key=lambda item: item.get("last_at", "")) if active else None

    def record_strategy(
        self,
        student_id: str,
        unit_id: str,
        decision: Dict[str, Any],
        timestamp: str | None = None,
    ) -> None:
        timestamp = timestamp or utc_now()
        with self.store.atomic():
            key = self._strategy_key(student_id, unit_id)
            history = self.store.get_setting(key)
            if not isinstance(history, dict):
                history = {
                    "schema_version": "typlore.v12.strategy_history/1",
                    "student_id": student_id,
                    "unit_id": unit_id,
                    "records": [],
                }
            updated = deepcopy(history)
            record = dict(decision)
            record.update({
                "recorded_at": timestamp,
                "outcome": None,
                "effectiveness": "pending",
                "verification_evidence_id": None,
            })
            updated["records"].append(record)
            self.store.set_setting(key, updated, timestamp)

    def record_strategy_outcome(
        self,
        student_id: str,
        unit_id: str,
        *,
        strategy_id: str,
        score: float,
        evidence_id: str,
        verified_on_new_question: bool,
        timestamp: str | None = None,
    ) -> Dict[str, Any]:
        timestamp = timestamp or utc_now()
        with self.store.atomic():
            key = self._strategy_key(student_id, unit_id)
            history = self.store.get_setting(key)
            if not isinstance(history, dict):
                raise LookupError("strategy history does not exist")
            updated = deepcopy(history)
            record = next(
                (item for item in updated["records"] if item["strategy_id"] == strategy_id),
                None,
            )
            if record is None:
                raise LookupError("strategy_id does not exist")
            record["outcome"] = round(float(score), 6)
            record["verification_evidence_id"] = evidence_id
            record["verified_on_new_question"] = bool(verified_on_new_question)
            record["effectiveness"] = (
                "effective"
                if score >= 0.8 and verified_on_new_question
                else "partial"
                if score >= 0.5
                else "ineffective"
            )
            record["completed_at"] = timestamp
            self.store.set_setting(key, updated, timestamp)
            return updated

    def strategy_history(self, student_id: str, unit_id: str) -> Dict[str, Any]:
        value = self.store.get_setting(self._strategy_key(student_id, unit_id))
        if isinstance(value, dict):
            return value
        return {
            "schema_version": "typlore.v12.strategy_history/1",
            "student_id": student_id,
            "unit_id": unit_id,
            "records": [],
        }

    def strategy_effectiveness(self, student_id: str, unit_id: str) -> Dict[str, Any]:
        records = self.strategy_history(student_id, unit_id)["records"]
        result: Dict[str, Dict[str, Any]] = {}
        for record in records:
            if record.get("effectiveness") == "pending":
                continue
            action = record["action"]
            bucket = result.setdefault(action, {
                "attempts": 0,
                "effective": 0,
                "average_outcome": 0.0,
            })
            bucket["attempts"] += 1
            bucket["effective"] += int(record["effectiveness"] == "effective")
            bucket["average_outcome"] += float(record.get("outcome") or 0.0)
        for bucket in result.values():
            bucket["average_outcome"] = round(
                bucket["average_outcome"] / bucket["attempts"], 6
            ) if bucket["attempts"] else 0.0
        return result
