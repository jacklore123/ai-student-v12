"""Coordinates solving, independent evaluation, state update and replanning."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, Optional
from uuid import uuid4

from ai_student.domain import LearningAction
from ai_student.engine import TyploreEngine
from ai_student.storage.database import TyploreStore
from ai_student.trajectory.events import normalize_timestamp, utc_now

from .bank import V12QuestionBank
from .contracts import PublicQuestion, StudentAnswerDraft
from .evaluator import IndependentEvaluator
from .solver import SimulatedStudentSolver


class V12LoopError(RuntimeError):
    pass


class V12LearningCoordinator:
    TASK_PREFIX = "v12.task."
    CYCLE_PREFIX = "v12.cycle."
    MODES = ("practice", "independent_assessment")

    def __init__(
        self,
        store: TyploreStore,
        *,
        bank: Optional[V12QuestionBank] = None,
        engine: Optional[TyploreEngine] = None,
        evaluator: Optional[IndependentEvaluator] = None,
    ) -> None:
        self.store = store
        self.bank = bank or V12QuestionBank(store)
        self.engine = engine or TyploreEngine(store)
        self.evaluator = evaluator or IndependentEvaluator(self.bank)

    def prepare_task(
        self,
        student_id: str,
        knowledge_id: str,
        *,
        role: str,
        mode: str,
        action: Optional[LearningAction] = None,
    ) -> Dict[str, Any]:
        if mode not in self.MODES:
            raise ValueError("unsupported V12 mode: " + mode)
        with self.store.atomic():
            if self.store.get_student(student_id) is None:
                raise ValueError("student does not exist: " + student_id)
            public = self.bank.select_public(knowledge_id, role=role)
            if action is None:
                action = LearningAction(
                    action_type="practice" if mode == "practice" else "assessment",
                    knowledge_point_id=knowledge_id,
                    target=knowledge_id,
                    difficulty=public.difficulty,
                    duration_minutes=15 if mode == "practice" else 10,
                    reason=f"V12 {role} task",
                    strategy="v12-coordinator",
                )
            task = {
                "task_id": uuid4().hex,
                "student_id": student_id,
                "knowledge_id": knowledge_id,
                "role": role,
                "mode": mode,
                "public_question": public.to_dict(),
                "action": action.to_dict(),
                "status": "pending",
                "created_at": utc_now(),
                "submission_id": None,
                "cycle_id": None,
            }
            self.store.set_setting(
                self.TASK_PREFIX + task["task_id"], task, task["created_at"]
            )
            return task

    def get_task(self, task_id: str) -> Dict[str, Any]:
        value = self.store.get_setting(self.TASK_PREFIX + task_id)
        if not isinstance(value, dict):
            raise V12LoopError("V12 task does not exist")
        return dict(value)

    def submit_answer(
        self,
        task_id: str,
        student_answer: StudentAnswerDraft,
    ) -> Dict[str, Any]:
        if not isinstance(student_answer, StudentAnswerDraft):
            raise TypeError("student_answer must be StudentAnswerDraft")
        with self.store.atomic():
            task = self.get_task(task_id)
            if task["student_id"] != student_answer.student_id:
                raise V12LoopError("answer and task belong to different students")
            if task["public_question"]["question_id"] != student_answer.question_id:
                raise V12LoopError("answer does not match task question")
            if task["status"] == "submitted":
                if task["submission_id"] == student_answer.submission_id:
                    cycle = self.store.get_setting(
                        self.CYCLE_PREFIX + task["cycle_id"]
                    )
                    return dict(cycle)
                raise V12LoopError("task already submitted")
            if task["status"] != "pending":
                raise V12LoopError("task is not pending")
            evaluation = self.evaluator.evaluate(student_answer)
            action_payload = dict(task["action"])
            action_payload.pop("estimated_duration", None)
            action = LearningAction(**action_payload)
            timestamp = normalize_timestamp(student_answer.submitted_at or utc_now())
            execution = self.engine.execute_graded_action(
                task["student_id"],
                action,
                evaluation,
                raw_answer=student_answer.answer_text,
                submission_id=student_answer.submission_id,
                mode=task["mode"],
                timestamp=timestamp,
                data_origin=student_answer.data_origin,
                hints_used=0,
            )
            if student_answer.model_version:
                self.store.register_model_version(
                    model_version=student_answer.model_version,
                    provider=student_answer.model_provider or "remote",
                    model_name=student_answer.model_version,
                    purpose="v12-student-solver",
                    metadata={
                        "generation_source": student_answer.generation_source,
                        "prompt_hash": student_answer.prompt_hash,
                    },
                    data_origin="inferred",
                    timestamp=timestamp,
                )
            cycle_id = uuid4().hex
            next_action = self.engine.select_next_action(
                task["student_id"],
                strategy="rule",
                context={
                    "v12_cycle_id": cycle_id,
                    "previous_event_id": execution["event_id"],
                    "previous_assessment_id": execution["assessment_id"],
                },
            )
            decision = self.store.list_decision_records(
                task["student_id"], limit=1
            )[0]
            cycle = {
                "cycle_id": cycle_id,
                "task_id": task_id,
                "student_id": task["student_id"],
                "knowledge_id": task["knowledge_id"],
                "role": task["role"],
                "mode": task["mode"],
                "learning_material": {
                    "question_id": student_answer.question_id,
                    "source": "V12QuestionBank",
                    "public_question": task["public_question"],
                },
                "action": task["action"],
                "student_answer": student_answer.to_dict(),
                "evaluation": evaluation,
                "event_id": execution["event_id"],
                "assessment_id": execution["assessment_id"],
                "transition_id": execution["transition_id"],
                "snapshot_id": execution["snapshot_id"],
                "before_state": execution["before_state"],
                "after_state": execution["after_state"],
                "next_action": next_action.to_dict(),
                "next_decision_id": decision["decision_id"],
                "data_origins": {
                    "student_answer": student_answer.data_origin,
                    "student_solver": student_answer.generation_source,
                    "model_version": student_answer.model_version,
                    "prompt_hash": student_answer.prompt_hash,
                    "evaluator": "inferred_rule",
                    "assessment_record": student_answer.data_origin,
                },
                "timestamp": timestamp,
            }
            task["status"] = "submitted"
            task["submission_id"] = student_answer.submission_id
            task["cycle_id"] = cycle_id
            self.store.set_setting(
                self.TASK_PREFIX + task_id, task, timestamp
            )
            self.store.set_setting(
                self.CYCLE_PREFIX + cycle_id, cycle, timestamp
            )
            return cycle

    def solve_and_submit(
        self,
        task: Dict[str, Any],
        *,
        solver: Optional[SimulatedStudentSolver] = None,
        strategy: str = "accurate",
        seed: int = 0,
        submitted_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        solver = solver or SimulatedStudentSolver()
        public = PublicQuestion.from_dict(task["public_question"])
        draft = solver.solve(
            public,
            student_id=task["student_id"],
            strategy=strategy,
            seed=seed,
        )
        if submitted_at:
            draft = replace(draft, submitted_at=normalize_timestamp(submitted_at))
        return self.submit_answer(task["task_id"], draft)
