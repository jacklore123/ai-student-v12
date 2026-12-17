"""End-to-end acceleration learning engine for V12.2-V12.5 verification."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ai_student.engine import TyploreEngine
from ai_student.storage.database import TyploreStore

from .bank import V12QuestionBank
from .coordinator import V12LearningCoordinator
from .knowledge_profile import V12KnowledgeProfileService
from .learning_unit import acceleration_learning_unit
from .memory import V12LearningMemoryService
from .solver import SimulatedStudentSolver
from .strategy import V12LearningStrategy
from .trajectory import V12TrajectoryService


INITIAL_ACCELERATION_STATE = {
    "K1": 0.80,
    "K2": 0.30,
    "K3": 0.50,
    "K4": 0.40,
    "K5": 0.70,
    "K6": 0.50,
}


class AccelerationLearningEngine:
    def __init__(
        self,
        store: TyploreStore,
        *,
        solver: Optional[SimulatedStudentSolver] = None,
    ) -> None:
        self.store = store
        self.bank = V12QuestionBank(store)
        self.bank.register_course()
        self.unit = acceleration_learning_unit()
        self.coordinator = V12LearningCoordinator(store, bank=self.bank)
        self.profile_service = V12KnowledgeProfileService(store)
        self.memory_service = V12LearningMemoryService(store)
        self.strategy = V12LearningStrategy(
            self.profile_service, self.memory_service
        )
        self.solver = solver or SimulatedStudentSolver()

    def create_student(
        self,
        student_id: str,
        *,
        initial_state: Optional[Dict[str, float]] = None,
    ) -> TyploreEngine:
        self.store.create_student(
            student_id, student_id, metadata={"data_origin": "simulated"}
        )
        for knowledge_id, mastery in (
            initial_state or INITIAL_ACCELERATION_STATE
        ).items():
            self.store.seed_knowledge_state(
                student_id,
                knowledge_id,
                mastery,
                confidence=0.5,
                data_origin="simulated",
                timestamp="2026-03-01T00:00:00Z",
            )
        engine = TyploreEngine(self.store, seed=1202)
        engine.state_engine.ensure_state(student_id, "2026-03-01T00:00:00Z")
        self.profile_service.initialize(student_id, self.unit.unit_id)
        return engine

    def respond(
        self,
        student_id: str,
        *,
        role: str,
        mode: str,
        solver_strategy: str,
        submitted_at: Optional[str] = None,
        seed: int = 0,
    ) -> Dict[str, Any]:
        task = self.coordinator.prepare_task(
            student_id,
            "K2",
            role=role,
            mode=mode,
        )
        cycle = self.coordinator.solve_and_submit(
            task,
            solver=self.solver,
            strategy=solver_strategy,
            seed=seed,
            submitted_at=submitted_at,
        )
        spec = self.bank.get_evaluation_spec(
            cycle["student_answer"]["question_id"]
        )
        weights = dict(spec.rubric.get("dimension_weights") or {})
        profile = self.profile_service.apply_evidence(
            student_id,
            self.unit.unit_id,
            evidence_id=cycle["assessment_id"],
            dimension_weights=weights,
            normalized_score=cycle["evaluation"]["normalized_score"],
            outcome=cycle["evaluation"]["outcome"],
            data_origin=cycle["student_answer"]["data_origin"],
            source_type=role,
            timestamp=cycle["timestamp"],
        )
        memory = self.memory_service.record_evaluation(
            student_id,
            self.unit.unit_id,
            response_id=cycle["student_answer"]["submission_id"],
            question_id=cycle["student_answer"]["question_id"],
            role=role,
            evaluation=cycle["evaluation"],
            evidence_id=cycle["assessment_id"],
            timestamp=cycle["timestamp"],
        )
        return {
            "cycle": cycle,
            "profile": profile,
            "error_memory": memory,
            "learning_unit": self.unit.to_dict(),
        }

    def choose_strategy(self, student_id: str) -> Dict[str, Any]:
        return self.strategy.choose(
            student_id, self.unit.unit_id, "K2"
        )

    def complete_workflow(self, student_id: str) -> Dict[str, Any]:
        """Run pretest -> error diagnosis -> learning -> post -> transfer -> delay."""

        engine = self.create_student(student_id)
        steps: List[Dict[str, Any]] = []
        strategies: List[Dict[str, Any]] = []

        def do(
            name: str,
            role: str,
            mode: str,
            solver_strategy: str,
            timestamp: str,
            seed: int,
        ) -> Dict[str, Any]:
            result = self.respond(
                student_id,
                role=role,
                mode=mode,
                solver_strategy=solver_strategy,
                submitted_at=timestamp,
                seed=seed,
            )
            steps.append({
                "step": name,
                "role": role,
                "result": result,
            })
            return result

        pre = do(
            "pretest_independent",
            "independent_pre",
            "independent_assessment",
            "concept_misconception",
            "2026-03-02T09:00:00Z",
            1,
        )
        diagnosis = pre["cycle"]["evaluation"]
        s1 = self.choose_strategy(student_id)
        strategies.append(s1)
        explain_practice = do(
            "explain_then_targeted_practice",
            "training",
            "practice",
            "accurate",
            "2026-03-02T09:20:00Z",
            2,
        )
        post = do(
            "new_question_posttest",
            "independent_post",
            "independent_assessment",
            "accurate",
            "2026-03-02T09:40:00Z",
            3,
        )
        self.memory_service.record_strategy_outcome(
            student_id,
            self.unit.unit_id,
            strategy_id=s1["strategy_id"],
            score=post["cycle"]["evaluation"]["normalized_score"],
            evidence_id=post["cycle"]["assessment_id"],
            verified_on_new_question=True,
            timestamp="2026-03-02T09:40:00Z",
        )

        s2 = self.choose_strategy(student_id)
        strategies.append(s2)
        review_practice_1 = do(
            "review_practice_1",
            "training",
            "practice",
            "accurate",
            "2026-03-02T10:00:00Z",
            4,
        )
        s3 = self.choose_strategy(student_id)
        strategies.append(s3)
        review_practice_2 = do(
            "review_practice_2",
            "training",
            "practice",
            "accurate",
            "2026-03-02T10:20:00Z",
            5,
        )
        transfer = do(
            "unseen_transfer_test",
            "transfer",
            "independent_assessment",
            "accurate",
            "2026-03-03T09:00:00Z",
            6,
        )
        for strategy in (s2, s3):
            self.memory_service.record_strategy_outcome(
                student_id,
                self.unit.unit_id,
                strategy_id=strategy["strategy_id"],
                score=transfer["cycle"]["evaluation"]["normalized_score"],
                evidence_id=transfer["cycle"]["assessment_id"],
                verified_on_new_question=True,
                timestamp="2026-03-03T09:00:00Z",
            )
        s4 = self.choose_strategy(student_id)
        strategies.append(s4)
        delayed = do(
            "delayed_retention_test",
            "delayed",
            "independent_assessment",
            "accurate",
            "2026-03-06T09:00:00Z",
            7,
        )
        self.memory_service.record_strategy_outcome(
            student_id,
            self.unit.unit_id,
            strategy_id=s4["strategy_id"],
            score=delayed["cycle"]["evaluation"]["normalized_score"],
            evidence_id=delayed["cycle"]["assessment_id"],
            verified_on_new_question=True,
            timestamp="2026-03-06T09:00:00Z",
        )
        final_strategy = self.choose_strategy(student_id)
        strategies.append(final_strategy)
        trace = V12TrajectoryService(self.store).trace(student_id)
        profile = self.profile_service.summary(
            student_id, self.unit.unit_id
        )
        error_memory = self.memory_service.error_memory(
            student_id, self.unit.unit_id
        )
        effectiveness = self.memory_service.strategy_effectiveness(
            student_id, self.unit.unit_id
        )
        return {
            "student_id": student_id,
            "data_origin": "simulated",
            "learning_unit": self.unit.to_dict(),
            "initial_state": engine.state_engine.get_state(student_id).to_dict(),
            "steps": steps,
            "diagnosis": diagnosis,
            "strategies": strategies,
            "knowledge_profile": profile,
            "error_memory": error_memory,
            "strategy_effectiveness": effectiveness,
            "trace": trace,
            "outcomes": {
                "pretest": pre["cycle"]["evaluation"]["outcome"],
                "targeted_learning": explain_practice["cycle"]["evaluation"]["outcome"],
                "posttest": post["cycle"]["evaluation"]["outcome"],
                "transfer": transfer["cycle"]["evaluation"]["outcome"],
                "delayed": delayed["cycle"]["evaluation"]["outcome"],
            },
            "new_question_ids": {
                "pretest": pre["cycle"]["student_answer"]["question_id"],
                "posttest": post["cycle"]["student_answer"]["question_id"],
                "transfer": transfer["cycle"]["student_answer"]["question_id"],
                "delayed": delayed["cycle"]["student_answer"]["question_id"],
            },
            "complete_trace": trace["all_cycles_complete"],
        }
