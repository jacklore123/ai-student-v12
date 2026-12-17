"""Acceptance tests for the V12 task-book multi-dimensional closed loop."""

from __future__ import annotations

import inspect
import tempfile
import unittest
from pathlib import Path

from ai_student.domain import LearningAction
from ai_student.engine import TyploreEngine
from ai_student.storage.database import DATABASE_SCHEMA_VERSION, TyploreStore
from ai_student.v12.acceleration_engine import AccelerationLearningEngine
from ai_student.v12.bank import V12QuestionBank
from ai_student.v12.error_diagnosis import ERROR_TYPES, diagnose_answer
from ai_student.v12.evaluator import IndependentEvaluator
from ai_student.v12.full_experiments import (
    run_full_correction_experiment,
    run_full_feedback_experiment,
    run_full_transfer_experiment,
)
from ai_student.v12.knowledge_profile import (
    DIMENSIONS,
    V12KnowledgeProfileService,
)
from ai_student.v12.learning_unit import acceleration_learning_unit
from ai_student.v12.memory import V12LearningMemoryService
from ai_student.v12.models import (
    SCHEMA_VERSION,
    GradingResult,
    LearningEvidence,
    Question,
    StudentResponse,
)
from ai_student.v12.strategy import V12LearningStrategy


class V12TaskbookTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "taskbook.db"
        self.store = TyploreStore(self.db_path)

    def tearDown(self):
        self.store.close()
        self.tempdir.cleanup()

    def test_versioned_question_response_grade_evidence_contracts(self):
        question = Question(
            "q", "K2", "single_choice", 0.5, "题干", "B", {"rule": "exact"},
            {"kind": "synthetic_demo"},
        )
        response = StudentResponse(
            "r", "q", "s", "A", response_source="simulated"
        )
        grade = GradingResult(
            "g", "r", "q", 0.0, 1.0, "incorrect", "concept_confusion",
            {"response": "A"}, 0.01, "grader/1",
        )
        evidence = LearningEvidence(
            "ev", "s", "q", "r", "g", "K2",
            {"concept_understanding": 0.0}, "simulated", "2026-01-01T00:00:00Z",
        )
        for item in (question, response, grade, evidence):
            self.assertEqual(item.schema_version, SCHEMA_VERSION)
        self.assertEqual(evidence.dimensions["concept_understanding"], 0.0)
        self.assertEqual(grade.error_type, "concept_confusion")

    def test_acceleration_learning_unit_is_complete_and_not_fake_textbook(self):
        unit = acceleration_learning_unit()
        for field in (
            "unit_id", "subject", "chapter", "knowledge_point",
            "textbook_content", "concept_definition", "formula",
            "formula_conditions", "formula_derivation", "positive_examples",
            "counter_examples", "common_errors", "practice_questions",
            "assessment_questions", "transfer_questions",
            "delayed_questions", "source_reference",
        ):
            self.assertTrue(getattr(unit, field))
        self.assertEqual(unit.source_reference["kind"], "synthetic_demo")
        self.assertIsNone(unit.source_reference["textbook_page"])
        self.assertEqual(unit.provenance["textbook_content"], "synthetic_demo")
        self.assertIn("不是教材原文", unit.textbook_content)

    def test_evaluator_does_not_accept_student_mastery_or_profile(self):
        parameters = list(inspect.signature(IndependentEvaluator.evaluate).parameters)
        self.assertEqual(parameters, ["self", "student_answer"])
        source = (
            Path(__file__).resolve().parents[1]
            / "ai_student" / "v12" / "evaluator.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn("knowledge_profile", source)
        self.assertNotIn("mastery", source)
        self.assertNotIn("DecisionEngine", source)

    def test_actual_wrong_answer_produces_detailed_error_and_rule_basis(self):
        bank = V12QuestionBank(self.store)
        bank.register_course()
        spec = bank.get_evaluation_spec("V12-K2-IND-PRE")
        diagnosis = diagnose_answer(
            response="A",
            expected_answer=spec.expected_answer,
            rubric=spec.rubric,
            grading_evidence={"rule": "exact_choice"},
            outcome="incorrect",
        )
        self.assertEqual(
            diagnosis["error_type"], "velocity_acceleration_confusion"
        )
        self.assertEqual(diagnosis["basis"], "answer_matched_rubric_error_rule")
        self.assertEqual(diagnosis["recommended_action"], "explain")
        self.assertTrue(ERROR_TYPES.issuperset({"unknown", "unit_error", "sign_error"}))
        self.assertEqual(
            diagnose_answer(
                response="",
                expected_answer="B",
                rubric={},
                grading_evidence={},
                outcome="unanswered",
            )["error_type"],
            "unknown",
        )

    def test_multidimensional_state_requires_evidence_before_stability(self):
        service = V12KnowledgeProfileService(self.store)
        profile = service.initialize("s", "unit")
        self.assertEqual(tuple(profile["dimensions"]), DIMENSIONS)
        for state in profile["dimensions"].values():
            self.assertIsNone(state["estimate"])
            self.assertEqual(state["status"], "not_learned")
            self.assertEqual(state["evidence_count"], 0)
        first = service.apply_evidence(
            "s", "unit", evidence_id="ev1",
            dimension_weights={"concept_understanding": 1.0},
            normalized_score=1.0, outcome="correct",
            data_origin="simulated", source_type="independent_pre",
            timestamp="2026-01-01T00:00:00Z",
        )
        concept = first["dimensions"]["concept_understanding"]
        self.assertEqual(concept["status"], "touched_insufficient_evidence")
        self.assertNotEqual(concept["status"], "stable")
        for index in (2, 3):
            updated = service.apply_evidence(
                "s", "unit", evidence_id=f"ev{index}",
                dimension_weights={"concept_understanding": 1.0},
                normalized_score=1.0, outcome="correct",
                data_origin="simulated", source_type="independent_post",
                timestamp=f"2026-01-0{index}T00:00:00Z",
            )
        concept = updated["dimensions"]["concept_understanding"]
        self.assertEqual(concept["status"], "stable")
        self.assertEqual(concept["evidence_count"], 3)
        self.assertEqual(len(concept["updates"]), 3)
        self.assertEqual(concept["updates"][0]["before"], None)
        self.assertEqual(concept["updates"][1]["before"], 1.0)

    def test_knowledge_profile_persists_after_database_reopen(self):
        service = V12KnowledgeProfileService(self.store)
        service.initialize("persist", "unit")
        service.apply_evidence(
            "persist", "unit", evidence_id="evidence-1",
            dimension_weights={"reasoning": 1.0}, normalized_score=0.0,
            outcome="incorrect", data_origin="simulated",
            source_type="independent_pre",
        )
        self.store.close()
        self.store = TyploreStore(self.db_path)
        restored = V12KnowledgeProfileService(self.store).get("persist", "unit")
        reasoning = restored["dimensions"]["reasoning"]
        self.assertEqual(reasoning["evidence_count"], 1)
        self.assertEqual(reasoning["status"], "not_mastered")
        self.assertEqual(reasoning["updates"][0]["evidence_id"], "evidence-1")

    def test_error_memory_persists_and_resolution_requires_new_independent_question(self):
        memory = V12LearningMemoryService(self.store)
        evaluation = {
            "diagnostic_error_type": "velocity_acceleration_confusion",
            "recommended_correction_action": "explain",
            "error_basis": "answer_matched_rubric_error_rule",
        }
        memory.record_evaluation(
            "s", "unit", response_id="r1", question_id="pre",
            role="independent_pre", evaluation=evaluation,
            evidence_id="e1", timestamp="2026-01-01T00:00:00Z",
        )
        memory.record_evaluation(
            "s", "unit", response_id="r2", question_id="practice",
            role="training", evaluation=evaluation,
            evidence_id="e2", timestamp="2026-01-02T00:00:00Z",
        )
        self.assertEqual(
            memory.error_memory("s", "unit")["errors"]
            ["velocity_acceleration_confusion"]["occurrences"],
            2,
        )
        memory.record_evaluation(
            "s", "unit", response_id="r3", question_id="post",
            role="independent_post",
            evaluation={"diagnostic_error_type": None},
            evidence_id="e3", timestamp="2026-01-03T00:00:00Z",
        )
        self.store.close()
        self.store = TyploreStore(self.db_path)
        restored = V12LearningMemoryService(self.store).error_memory("s", "unit")
        error = restored["errors"]["velocity_acceleration_confusion"]
        self.assertEqual(error["status"], "resolved")
        self.assertEqual(error["resolved_by_question_id"], "post")
        self.assertEqual(error["verification_evidence_id"], "e3")

    def test_strategy_changes_by_detailed_error_and_records_effectiveness(self):
        profile = V12KnowledgeProfileService(self.store)
        memory = V12LearningMemoryService(self.store)
        expected = {
            "velocity_acceleration_confusion": "explain",
            "concept_confusion": "explain",
            "formula_selection_error": "derive",
            "formula_condition_error": "derive",
            "sign_error": "example",
            "unit_error": "practice",
            "calculation_error": "practice",
            "incomplete_reasoning": "derive",
            "unknown": "diagnose",
        }
        for index, (error_type, action) in enumerate(expected.items()):
            student = f"s{index}"
            unit = f"u{index}"
            profile.initialize(student, unit)
            memory.record_evaluation(
                student, unit, response_id="r", question_id="q",
                role="independent_pre",
                evaluation={
                    "diagnostic_error_type": error_type,
                    "recommended_correction_action": action,
                    "error_basis": "test",
                },
                evidence_id="ev",
            )
            strategy = V12LearningStrategy(profile, memory).choose(
                student, unit, "K2"
            )
            self.assertEqual(strategy["action"], action)
            self.assertTrue(strategy["reason"])
            self.assertIn("ev", strategy["used_evidence"])
            self.assertEqual(strategy["verification_role"], "independent_post")
        memory.record_strategy_outcome(
            "s0", "u0", strategy_id=memory.strategy_history("s0", "u0")["records"][-1]["strategy_id"],
            score=1.0, evidence_id="new-ev", verified_on_new_question=True,
        )
        effect = memory.strategy_effectiveness("s0", "u0")["explain"]
        self.assertEqual(effect["effective"], 1)
        self.assertEqual(effect["average_outcome"], 1.0)

    def test_complete_acceleration_workflow_satisfies_twenty_step_evidence_chain(self):
        engine = AccelerationLearningEngine(self.store)
        report = engine.complete_workflow("full")
        self.assertEqual(
            report["outcomes"],
            {
                "pretest": "incorrect",
                "targeted_learning": "correct",
                "posttest": "correct",
                "transfer": "correct",
                "delayed": "correct",
            },
        )
        self.assertEqual(report["strategies"][0]["action"], "explain")
        self.assertIn("transfer", [item["action"] for item in report["strategies"]])
        self.assertEqual(
            report["knowledge_profile"]["dimensions"]["concept_understanding"]["status"],
            "stable",
        )
        error = report["error_memory"]["errors"]["velocity_acceleration_confusion"]
        self.assertEqual(error["status"], "resolved")
        self.assertTrue(report["complete_trace"])
        self.assertEqual(len(report["steps"]), 7)
        self.assertEqual(len(set(report["new_question_ids"].values())), 4)
        self.assertTrue(report["strategy_effectiveness"])
        for step in report["steps"]:
            cycle = step["result"]["cycle"]
            self.assertTrue(cycle["assessment_id"])
            self.assertTrue(cycle["event_id"])
            self.assertTrue(cycle["transition_id"])
            self.assertTrue(cycle["next_decision_id"])

    def test_unknown_knowledge_point_id_is_rejected_not_mapped_to_first(self):
        engine = TyploreEngine(self.store)
        engine.state_engine.ensure_state("unknown-student") if self.store.get_student("unknown-student") else None
        # V12QuestionBank always rejects unknown IDs.
        bank = V12QuestionBank(self.store)
        bank.register_course()
        with self.assertRaises(LookupError):
            bank.select_public("DOES-NOT-EXIST", role="training")
        self.store.create_student("unknown-student", "unknown")
        engine.state_engine.ensure_state("unknown-student")
        action = LearningAction(
            "practice", "DOES-NOT-EXIST", "unknown", 0.5, 10, "test", "rule"
        )
        with self.assertRaisesRegex(ValueError, "unknown knowledge point"):
            engine.execute_action("unknown-student", action, outcome="correct")
        self.assertEqual(self.store.query_events("unknown-student"), [])

    def test_full_feedback_experiment_compares_subsequent_performance_and_route(self):
        report = run_full_feedback_experiment(self.store, run_id="test-full-a")
        comparison = report["comparison"]
        self.assertTrue(comparison["same_initial_knowledge"])
        self.assertEqual(comparison["pre_outcomes"], ["correct", "incorrect"])
        self.assertEqual(
            comparison["selected_actions"], ["practice", "explain"]
        )
        self.assertEqual(comparison["post_outcomes"], ["correct", "correct"])
        self.assertEqual(comparison["concept_estimates_after"], [1.0, 0.64])

    def test_full_correction_and_transfer_experiments_use_unseen_questions(self):
        correction = run_full_correction_experiment(
            self.store, run_id="test-full-b"
        )
        self.assertEqual(correction["comparison"]["initial_pretest"], "incorrect")
        self.assertEqual(correction["comparison"]["error_type"], "velocity_acceleration_confusion")
        self.assertEqual(correction["comparison"]["recommended_action"], "explain")
        self.assertEqual(correction["comparison"]["new_question_posttest"], "correct")
        self.assertEqual(correction["comparison"]["error_status"], "resolved")
        self.assertTrue(correction["comparison"]["different_pre_post_question"])

        transfer = run_full_transfer_experiment(
            self.store, run_id="test-full-c"
        )
        self.assertEqual(
            transfer["comparison"]["question_ids"],
            ["V12-K2-TRAIN", "V12-K2-TRANSFER", "V12-K2-DELAYED"],
        )
        self.assertTrue(transfer["comparison"]["all_question_ids_different"])
        self.assertTrue(transfer["comparison"]["prompts_different"])
        self.assertEqual(transfer["comparison"]["delayed_role"], "delayed")
        self.assertEqual(transfer["comparison"]["delayed_outcome"], "correct")

    def test_all_taskbook_results_remain_simulated_and_schema_v4(self):
        self.assertEqual(DATABASE_SCHEMA_VERSION, 4)
        report = AccelerationLearningEngine(self.store).complete_workflow("origin")
        self.assertEqual(report["data_origin"], "simulated")
        for step in report["steps"]:
            origins = step["result"]["cycle"]["data_origins"]
            self.assertEqual(origins["student_answer"], "simulated")
            self.assertEqual(origins["evaluator"], "inferred_rule")
            self.assertNotEqual(origins["student_answer"], "real")


if __name__ == "__main__":
    unittest.main()
