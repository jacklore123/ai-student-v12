"""Single-chapter autonomous task loop for Typlore V11.2.

The loop obtains a reviewed question, waits for an actual answer, grades it
deterministically and then delegates state persistence to TyploreEngine.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from ai_student.assessment import (
    DeterministicGrader,
    LearningTask,
    QuestionProvider,
)
from ai_student.domain import LearningAction
from ai_student.engine import TyploreEngine
from ai_student.storage.database import TyploreStore
from ai_student.trajectory.events import normalize_timestamp, utc_now


class AutonomousLoopError(RuntimeError):
    pass


class AutonomousLoopService:
    MODES = ("practice", "independent_assessment")
    TASK_PREFIX = "v11.2.task."

    def __init__(
        self,
        store: TyploreStore,
        engine: Optional[TyploreEngine] = None,
    ) -> None:
        self.store = store
        self.engine = engine or TyploreEngine(store)
        self.provider = QuestionProvider(store)
        self.grader = DeterministicGrader()

    @classmethod
    def _key(cls, task_id: str) -> str:
        return cls.TASK_PREFIX + task_id

    def _load_task(self, task_id: str) -> LearningTask:
        value = self.store.get_setting(self._key(task_id))
        if not isinstance(value, dict):
            raise AutonomousLoopError("learning task does not exist")
        return LearningTask.from_dict(value)

    def get_task(self, task_id: str) -> LearningTask:
        return self._load_task(task_id)

    def prepare_task(
        self,
        student_id: str,
        action: LearningAction,
        *,
        mode: str = "practice",
        seed: int = 0,
    ) -> LearningTask:
        if mode not in self.MODES:
            raise ValueError("unsupported learning task mode: " + mode)
        purpose = "independent_assessment" if mode == "independent_assessment" else "practice"
        with self.store.atomic():
            if self.store.get_student(student_id) is None:
                raise ValueError("student does not exist: " + student_id)
            if not action.knowledge_point_id:
                raise AutonomousLoopError(
                    "a question-backed task requires a knowledge point"
                )
            question = self.provider.select(
                action.knowledge_point_id,
                purpose,
                seed=seed,
            )
            task = LearningTask.new(
                student_id,
                mode,
                action.to_dict(),
                question,
            )
            self.store.set_setting(
                self._key(task.task_id),
                task.to_dict(),
                timestamp=task.created_at,
            )
            return task

    def next_task(
        self,
        student_id: str,
        *,
        context: Optional[Dict[str, Any]] = None,
        mode: str = "practice",
        seed: int = 0,
    ) -> LearningTask:
        action = self.engine.select_next_action(
            student_id,
            strategy="rule",
            context=context,
        )
        return self.prepare_task(student_id, action, mode=mode, seed=seed)

    def submit_answer(
        self,
        task_id: str,
        student_id: str,
        submission_id: str,
        response: Any,
        *,
        submitted_at: Optional[str] = None,
        hints_used: int = 0,
        data_origin: str = "simulated",
    ) -> Dict[str, Any]:
        submission_id = str(submission_id).strip()
        if not submission_id:
            raise ValueError("submission_id is required")
        with self.store.atomic():
            task = self._load_task(task_id)
            if task.student_id != student_id:
                raise AutonomousLoopError("task belongs to another student")
            if task.status == "submitted":
                if task.submission_id == submission_id:
                    return dict(task.result or {})
                raise AutonomousLoopError("task was already submitted")
            if task.status != "pending":
                raise AutonomousLoopError("task is not pending")
            grade = self.grader.grade(task.question, response)
            timestamp = normalize_timestamp(submitted_at or utc_now())
            payload = dict(task.action)
            payload.pop("estimated_duration", None)
            action = LearningAction(**payload)
            result = self.engine.execute_graded_action(
                student_id,
                action,
                grade.to_dict(),
                raw_answer=response,
                submission_id=submission_id,
                mode=task.mode,
                timestamp=timestamp,
                data_origin=data_origin,
                hints_used=hints_used,
            )
            result["question_id"] = task.question.question_id
            result["material_id"] = task.question.material_id
            result["feedback"] = (
                {
                    "kind": "practice_feedback",
                    "outcome": grade.outcome,
                    "score": grade.normalized_score,
                    "error_type": grade.error_type,
                }
                if task.mode == "practice"
                else {
                    "kind": "independent_test_result",
                    "outcome": grade.outcome,
                    "score": grade.normalized_score,
                    "error_type": grade.error_type,
                    "note": "测验反馈不构成教学事件；纠错需另建任务。",
                }
            )
            task.status = "submitted"
            task.submission_id = submission_id
            task.result = result
            self.store.set_setting(
                self._key(task.task_id),
                task.to_dict(),
                timestamp=timestamp,
            )
            return result
