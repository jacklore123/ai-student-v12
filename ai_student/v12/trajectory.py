"""Trace aggregation for V12 complete learning cycles."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from ai_student.storage.database import TyploreStore


class V12TrajectoryService:
    CYCLE_PREFIX = "v12.cycle."

    def __init__(self, store: TyploreStore) -> None:
        self.store = store

    def cycles(self, student_id: str) -> List[Dict[str, Any]]:
        rows = self.store.connection.execute(
            "SELECT value FROM app_settings WHERE key LIKE ?",
            (self.CYCLE_PREFIX + "%",),
        ).fetchall()
        values = [json.loads(row["value"]) for row in rows]
        return sorted(
            [
                item for item in values
                if isinstance(item, dict) and item.get("student_id") == student_id
            ],
            key=lambda item: (item.get("timestamp", ""), item.get("cycle_id", "")),
        )

    def trace(self, student_id: str) -> Dict[str, Any]:
        events = {
            item.event_id: item.to_dict()
            for item in self.store.query_events(student_id)
        }
        assessments = {
            item.assessment_id: item.to_dict()
            for item in self.store.query_assessments(student_id)
        }
        transitions = {
            item["transition_id"]: item
            for item in self.store.list_state_transitions(student_id)
        }
        snapshots = {
            item.snapshot_id: item.to_dict()
            for item in self.store.query_snapshots(student_id)
        }
        decisions = {
            item["decision_id"]: item
            for item in self.store.list_decision_records(student_id, limit=100000)
        }
        trace = []
        complete = True
        for cycle in self.cycles(student_id):
            event = events.get(cycle["event_id"])
            assessment = assessments.get(cycle["assessment_id"])
            transition = transitions.get(cycle["transition_id"])
            snapshot = snapshots.get(cycle["snapshot_id"])
            decision = decisions.get(cycle["next_decision_id"])
            present = all(
                item is not None
                for item in (event, assessment, transition, snapshot, decision)
            )
            complete = complete and present
            trace.append({
                "cycle_id": cycle["cycle_id"],
                "student_answer": cycle["student_answer"],
                "evaluation": cycle["evaluation"],
                "event": event,
                "assessment": assessment,
                "transition": transition,
                "snapshot": snapshot,
                "next_decision": decision,
                "next_action": cycle["next_action"],
                "data_origins": cycle["data_origins"],
                "complete": present,
            })
        return {
            "student_id": student_id,
            "cycle_count": len(trace),
            "all_cycles_complete": complete,
            "cycles": trace,
            "data_origin": "simulated",
        }
