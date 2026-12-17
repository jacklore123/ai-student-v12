"""TyploreEngine: one authoritative learning loop for V10.

Every action is selected from the unified state, executed into a learning
event and assessment, and persisted through StateEngine.  The old V5 engine
is reachable as a strategy adapter, not as a parallel persistent student.
"""

from __future__ import annotations

import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4

from ai_student.domain import LearningAction, UnifiedStudentState
from ai_student.intelligence.decision_engine import DecisionEngine
from ai_student.services.state_engine import StateEngine
from ai_student.services.trajectory import TrajectoryService
from ai_student.storage.database import TyploreStore
from ai_student.trajectory.assessments import AssessmentRecord
from ai_student.trajectory.events import LearningEvent, utc_now


class TyploreEngine:
    def __init__(
        self,
        store: TyploreStore,
        now_factory: Callable[[], str] = utc_now,
        seed: int = 20261217,
    ) -> None:
        self.store = store
        self.now_factory = now_factory
        self.seed = int(seed)
        self.state_engine = StateEngine(store, now_factory=now_factory)
        self.decision_engine = DecisionEngine(store)
        self.trajectory = TrajectoryService(store)

    def get_state(self, student_id: str) -> UnifiedStudentState:
        return self.state_engine.get_state(student_id)

    def select_next_action(
        self,
        student_id: str,
        strategy: str = "rule",
        context: Optional[Dict[str, Any]] = None,
    ) -> LearningAction:
        state = self.get_state(student_id)
        data = dict(context or {})
        data["strategy"] = strategy
        data.setdefault("now", self.now_factory())
        return self.decision_engine.select_next_action(state, data)

    def _resolve_knowledge(
        self, student_id: str, action: LearningAction
    ) -> tuple[str, str, str]:
        point_id = (action.knowledge_point_id or "").strip()
        if point_id:
            state = self.get_state(student_id)
            item = state.knowledge_state.get(point_id)
            if item is not None:
                return point_id, item.subject or "通用", item.name or action.target or point_id
            points = {
                point["knowledge_id"]: point
                for point in self.store.list_knowledge_points()
            }
            point = points.get(point_id)
            if point is not None:
                return point_id, point["subject"], point["name"]
            raise ValueError(
                "unknown knowledge point id: " + point_id
            )
        points = self.store.list_knowledge_points()
        if points:
            point = points[0]
            return point["knowledge_id"], point["subject"], point["name"]
        point_id = "v10-default"
        return point_id, "通用", action.target or "基础学习"

    def execute_action(
        self,
        student_id: str,
        action: LearningAction,
        outcome: str = "correct",
        timestamp: Optional[str] = None,
        data_origin: str = "simulated",
        evidence: Optional[Dict[str, Any]] = None,
        assessment_only: bool = False,
        score_override: Optional[float] = None,
    ) -> Dict[str, Any]:
        if outcome not in ("correct", "incorrect", "partial", "unanswered", "rest"):
            raise ValueError("unsupported outcome: " + outcome)
        current_state = self.get_state(student_id)
        knowledge_id, subject, topic = self._resolve_knowledge(student_id, action)
        now = timestamp or self.now_factory()
        score_map = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}
        score = score_map.get(outcome)
        if score_override is not None:
            score = max(0.0, min(1.0, float(score_override)))
        assessment_evidence = {
            "action": action.to_dict(),
            "strategy": action.strategy,
            "difficulty": action.difficulty,
            "understanding": 0.2 + 0.8 * (score if score is not None else 0.0),
            "application": 0.1 + 0.8 * (score if score is not None else 0.0),
            "transfer": 0.0 if score is None else 0.1 + 0.6 * score,
        }
        if outcome == "incorrect":
            assessment_evidence["error_type"] = (
                (evidence or {}).get("error_type", "unspecified_error")
            )
        if evidence:
            assessment_evidence.update(evidence)
        event = LearningEvent(
            event_id=uuid4().hex,
            student_id=student_id,
            timestamp=now,
            day_index=current_state.current_day,
            session_id="typlore-v11-" + uuid4().hex[:8],
            event_type="assessment" if assessment_only else action.action_type,
            subject=subject,
            knowledge_id=knowledge_id,
            action=action.action_type,
            input={
                "target": action.target,
                "difficulty": action.difficulty,
                "duration_minutes": action.duration_minutes,
                "reason": action.reason,
                "strategy": action.strategy,
                "assessment_only": assessment_only,
                "resolved_topic": topic,
            },
            observation={
                "outcome": outcome,
                "evidence": assessment_evidence,
                "assessment_only": assessment_only,
            },
            evidence_source="typlore_engine.v11",
            data_origin=data_origin,
            duration_seconds=float(action.duration_minutes * 60),
            data_source="v10.engine",
        )
        assessment = AssessmentRecord(
            student_id=student_id,
            knowledge_id=knowledge_id,
            timestamp=now,
            outcome=outcome,
            score=score,
            max_score=None if score is None else 1.0,
            evidence=assessment_evidence,
            data_origin=data_origin,
            model_version=action.strategy + "/v11",
            correctness=outcome == "correct" if outcome not in ("unanswered", "rest") else None,
            understanding=float(assessment_evidence["understanding"]),
            application=float(assessment_evidence["application"]),
            transfer=float(assessment_evidence["transfer"]),
            difficulty=action.difficulty,
            hints_used=1 if outcome == "incorrect" else 0,
            attempts=1,
        )

        def prepare() -> None:
            if knowledge_id not in current_state.knowledge_state:
                self.store.upsert_knowledge_point(
                    knowledge_id=knowledge_id,
                    subject=subject,
                    chapter="V10 学习",
                    name=topic,
                    description="由 TyploreEngine 自动登记",
                    difficulty=action.difficulty,
                    data_origin=data_origin,
                    timestamp=now,
                )

        def mutate_after(state: UnifiedStudentState) -> None:
            if not assessment_only:
                state.current_day += 1
            state.learning_state.current_subject = subject
            state.learning_state.current_topic = topic
            state.learning_state.current_activity = (
                "assessment_only" if assessment_only else action.action_type
            )
            state.learning_state.current_learning_stage = "学习循环"
            if outcome == "rest":
                state.cognitive_state.fatigue = max(
                    0.0, state.cognitive_state.fatigue - 0.30
                )
                state.cognitive_state.attention = min(
                    1.0, state.cognitive_state.attention + 0.05
                )
            if not assessment_only:
                state.memory_strength = max(
                    0.0,
                    min(
                        1.0,
                        state.memory_strength
                        + (0.02 if outcome == "correct" else -0.03 if outcome == "incorrect" else 0.0),
                    ),
                )

        result = self.state_engine.record_learning(
            student_id,
            event,
            assessment,
            confidence=0.8 if data_origin == "simulated" else 0.7,
            update_method="TyploreEngine.v11",
            prepare=prepare,
            mutate_after=mutate_after,
            update_knowledge=not assessment_only,
            update_cognitive=not assessment_only,
        )
        return {
            **result,
            "action": action.to_dict(),
            "outcome": outcome,
            "knowledge_id": knowledge_id,
            "data_origin": data_origin,
            "assessment_only": assessment_only,
        }

    def execute_graded_action(
        self,
        student_id: str,
        action: LearningAction,
        grade_result: Dict[str, Any],
        *,
        raw_answer: Any,
        submission_id: str,
        mode: str,
        timestamp: Optional[str] = None,
        data_origin: str = "simulated",
        hints_used: int = 0,
    ) -> Dict[str, Any]:
        """Persist independently produced grade evidence through one engine path."""

        outcome = str(grade_result["outcome"])
        normalized = float(grade_result["normalized_score"])
        evidence = {
            "mode": mode,
            "submission_id": submission_id,
            "raw_answer": raw_answer,
            "hints_used": int(hints_used),
            "scoring": dict(grade_result),
            "error_type": grade_result.get("error_type") or "",
            "understanding": normalized,
            "application": normalized,
            "transfer": normalized if mode == "independent_assessment" else 0.0,
        }
        result = self.execute_action(
            student_id,
            action,
            outcome=outcome,
            timestamp=timestamp,
            data_origin=data_origin,
            evidence=evidence,
            assessment_only=mode == "independent_assessment",
            score_override=normalized,
        )
        result["grade_result"] = dict(grade_result)
        result["mode"] = mode
        result["submission_id"] = submission_id
        return result

    def run_independent_assessment(
        self,
        student_id: str,
        action: LearningAction,
        outcome: str,
        timestamp: Optional[str] = None,
        data_origin: str = "simulated",
        evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Record test evidence without turning the test into instruction.

        A later explanation or correction is a separate LearningEvent.
        """

        return self.execute_action(
            student_id,
            action,
            outcome=outcome,
            timestamp=timestamp,
            data_origin=data_origin,
            evidence=evidence,
            assessment_only=True,
        )

    def run_learning_cycle(
        self,
        student_id: str,
        outcome: str = "correct",
        strategy: str = "rule",
        context: Optional[Dict[str, Any]] = None,
        timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        action = self.select_next_action(student_id, strategy=strategy, context=context)
        executed = self.execute_action(
            student_id,
            action,
            outcome=outcome,
            timestamp=timestamp,
            data_origin="simulated",
        )
        next_action = self.select_next_action(
            student_id, strategy=strategy, context=context
        )
        return {
            "selected_action": action.to_dict(),
            "execution": executed,
            "next_action": next_action.to_dict(),
            "next_state": self.get_state(student_id).to_dict(),
        }

    @staticmethod
    def _timestamp(base: datetime, day_offset: int) -> str:
        return (
            (base + timedelta(days=day_offset))
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )

    def simulate_days(
        self,
        student_id: str,
        days: int,
        seed: Optional[int] = None,
        progress: Optional[Callable[[int, int], None]] = None,
        strategy: str = "rule",
    ) -> Dict[str, Any]:
        days = int(days)
        if days < 0:
            raise ValueError("days must not be negative")
        rng = random.Random(self.seed if seed is None else int(seed))
        base_text = self.now_factory().replace("Z", "+00:00")
        base = datetime.fromisoformat(base_text).astimezone(timezone.utc)
        start_day = self.get_state(student_id).current_day
        completed = 0
        with self.store.atomic():
            for offset in range(days):
                state = self.get_state(student_id)
                action = self.decision_engine.select_next_action(
                    state,
                    {
                        "strategy": strategy,
                        "fast_simulation": True,
                        "now": self._timestamp(base, start_day + offset),
                    },
                )
                item = state.knowledge_state.get(action.knowledge_point_id)
                mastery = item.mastery if item is not None else 0.0
                attention = state.cognitive_state.attention
                fatigue = state.cognitive_state.fatigue
                probability = max(
                    0.05,
                    min(
                        0.95,
                        0.20 + mastery * 0.55 + attention * 0.15 - fatigue * 0.12 - action.difficulty * 0.15,
                    ),
                )
                if action.action_type == "rest":
                    outcome = "rest"
                else:
                    draw = rng.random()
                    outcome = "correct" if draw < probability else "partial" if draw < probability + 0.18 else "incorrect"
                self.execute_action(
                    student_id,
                    action,
                    outcome=outcome,
                    timestamp=self._timestamp(base, start_day + offset),
                    data_origin="simulated",
                    evidence={"simulation_seed": self.seed if seed is None else int(seed), "simulated": True},
                )
                completed += 1
                if progress and (completed % 50 == 0 or completed == days):
                    progress(completed, days)
        return {
            "student_id": student_id,
            "requested_days": days,
            "completed_days": completed,
            "current_day": self.get_state(student_id).current_day,
            "data_origin": "simulated",
            "strategy": strategy,
        }

    def export_trajectory(self, student_id: str, output_dir: Path) -> Dict[str, str]:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        events = self.store.query_events(student_id)
        assessments = self.store.query_assessments(student_id)
        snapshots = self.store.query_snapshots(student_id)
        events_path = out / "v10_learning_events.jsonl"
        with events_path.open("w", encoding="utf-8") as handle:
            for event in events:
                handle.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")
        snapshots_path = out / "v10_state_snapshots.jsonl"
        with snapshots_path.open("w", encoding="utf-8") as handle:
            for snapshot in snapshots:
                handle.write(json.dumps(snapshot.to_dict(), ensure_ascii=False) + "\n")
        csv_path = out / "v10_growth_trajectory.csv"
        with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["timestamp", "day_index", "mastery", "attention", "fatigue"])
            for snapshot in snapshots:
                state = snapshot.state or {}
                cognitive = state.get("cognitive_state") or {}
                mastery = state.get("knowledge_mastery") or {}
                average = sum(float(value) for value in mastery.values()) / max(1, len(mastery))
                writer.writerow([
                    snapshot.timestamp,
                    snapshot.day_index,
                    round(average, 4),
                    cognitive.get("attention", ""),
                    cognitive.get("fatigue", ""),
                ])
        return {
            "events": str(events_path),
            "snapshots": str(snapshots_path),
            "growth_csv": str(csv_path),
        }
