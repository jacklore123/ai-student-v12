"""V12 first-phase: genuine offline answer generation, grading and loop tests."""

from __future__ import annotations

import inspect
import json
import tempfile
import unittest
from pathlib import Path

from ai_student.domain import LearningAction
from ai_student.engine import TyploreEngine
from ai_student.storage.database import DATABASE_SCHEMA_VERSION, TyploreStore
from ai_student.v12 import (
    IndependentEvaluator,
    PublicQuestion,
    SimulatedStudentSolver,
    StudentAnswerDraft,
    V12LearningCoordinator,
    V12QuestionBank,
    V12TrajectoryService,
)
from ai_student.v12.experiments import (
    BASE_STATE,
    run_correction_experiment,
    run_feedback_experiment,
    run_transfer_experiment,
)


class V12ClosedLoopTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "v12.db"
        self.store = TyploreStore(self.db_path)
        self.bank = V12QuestionBank(self.store)
        self.bank.register_course()

    def tearDown(self):
        self.store.close()
        self.tempdir.cleanup()

    def _student(self, student_id="student", values=None):
        self.store.create_student(student_id, student_id)
        for knowledge_id, mastery in (values or BASE_STATE).items():
            self.store.seed_knowledge_state(
                student_id,
                knowledge_id,
                mastery,
                data_origin="simulated",
                timestamp="2026-02-01T00:00:00Z",
            )
        engine = TyploreEngine(self.store, seed=1201)
        engine.state_engine.ensure_state(student_id, "2026-02-01T00:00:00Z")
        return engine, V12LearningCoordinator(self.store)

    def test_public_question_contains_no_answer_rubric_or_distractor_map(self):
        public = self.bank.get_public("V12-K2-IND-PRE")
        serialized = json.dumps(public.to_dict(), ensure_ascii=False)
        for forbidden in (
            "expected_answer",
            "distractor_errors",
            '"rubric"',
            '"answer"',
        ):
            self.assertNotIn(forbidden, serialized)
        with self.assertRaises(ValueError):
            PublicQuestion.from_dict({
                **public.to_dict(),
                "expected_answer": "B",
            })
        task = self._student("public-task")[1].prepare_task(
            "public-task",
            "K2",
            role="independent_pre",
            mode="independent_assessment",
        )
        task_json = json.dumps(task, ensure_ascii=False)
        self.assertNotIn("expected_answer", task_json)
        self.assertNotIn("distractor_errors", task_json)
        self.assertNotIn('"rubric"', task_json)

    def test_student_solver_has_no_evaluator_or_bank_dependency(self):
        signature = inspect.signature(SimulatedStudentSolver.solve)
        self.assertEqual(
            list(signature.parameters),
            ["self", "public_question", "student_id", "strategy", "seed"],
        )
        source = (
            Path(__file__).resolve().parents[1]
            / "ai_student" / "v12" / "solver.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn("expected_answer", source)
        self.assertNotIn("V12QuestionBank", source)
        self.assertNotIn("IndependentEvaluator", source)
        self.assertNotIn("get_evaluation_spec", source)

    def test_student_generates_answer_explanation_and_derivation_before_grading(self):
        public = self.bank.get_public("V12-K3-IND")
        solver = SimulatedStudentSolver()
        draft = solver.solve(public, student_id="s", strategy="accurate")
        self.assertIsInstance(draft, StudentAnswerDraft)
        self.assertEqual(draft.question_id, public.question_id)
        self.assertEqual(draft.answer_text, "C")
        self.assertIn("14", draft.explanation)
        self.assertGreaterEqual(len(draft.derivation_steps), 3)
        self.assertEqual(draft.data_origin, "simulated")
        self.assertEqual(draft.strategy, "accurate")

    def test_independent_evaluator_uses_private_spec_and_classifies_errors(self):
        evaluator = IndependentEvaluator(self.bank)
        public = self.bank.get_public("V12-K2-IND-PRE")
        concept = StudentAnswerDraft.new(
            "s", public.question_id, "A", "概念解释", ["步骤"], "misconception", 0.4
        )
        result = evaluator.evaluate(concept)
        self.assertEqual(result["outcome"], "incorrect")
        self.assertEqual(result["error_type"], "concept")
        self.assertEqual(result["evidence"]["expected_answer"], "B")
        self.assertEqual(result["evaluator_data_origin"], "inferred")

        formula_public = self.bank.get_public("V12-K3-TRAIN")
        formula = StudentAnswerDraft.new(
            "s", formula_public.question_id, "D", "错误公式", ["步骤"], "misconception", 0.4
        )
        self.assertEqual(evaluator.evaluate(formula)["error_type"], "formula")

        calc_public = self.bank.get_public("V12-K3-IND")
        calc = StudentAnswerDraft.new(
            "s", calc_public.question_id, "B", "计算失误", ["步骤"], "slip", 0.4
        )
        self.assertEqual(evaluator.evaluate(calc)["error_type"], "calculation")

    def test_preparing_or_solving_without_submission_never_changes_mastery(self):
        engine, coordinator = self._student("no-gain")
        before = engine.get_state("no-gain").to_dict()["knowledge_mastery"]
        task = coordinator.prepare_task(
            "no-gain",
            "K2",
            role="training",
            mode="practice",
        )
        draft = SimulatedStudentSolver().solve(
            PublicQuestion.from_dict(task["public_question"]),
            student_id="no-gain",
            strategy="accurate",
        )
        after_solve = engine.get_state("no-gain").to_dict()["knowledge_mastery"]
        self.assertEqual(before, after_solve)
        self.assertEqual(self.store.query_events("no-gain"), [])
        self.assertEqual(draft.question_id, task["public_question"]["question_id"])

    def test_practice_evidence_updates_state_only_after_independent_grade(self):
        engine, coordinator = self._student("practice")
        task = coordinator.prepare_task(
            "practice", "K2", role="training", mode="practice"
        )
        before = engine.get_state("practice").to_dict()
        cycle = coordinator.solve_and_submit(
            task, strategy="accurate"
        )
        after = engine.get_state("practice").to_dict()
        self.assertEqual(cycle["evaluation"]["outcome"], "correct")
        self.assertEqual(
            cycle["evaluation"]["evaluation_method"], "deterministic_rule"
        )
        self.assertGreater(after["knowledge_mastery"]["K2"], before["knowledge_mastery"]["K2"])
        self.assertEqual(after["current_day"], before["current_day"] + 1)
        event = self.store.query_events("practice")[0]
        self.assertEqual(event.event_id, cycle["event_id"])
        scoring = event.observation["evidence"]["scoring"]
        self.assertEqual(scoring["submission_id"], cycle["student_answer"]["submission_id"])
        self.assertIn("student_derivation_steps", scoring)
        assessment = self.store.query_assessments("practice")[0]
        self.assertEqual(assessment.assessment_id, cycle["assessment_id"])

    def test_independent_test_preserves_mastery_but_changes_plan_from_error_evidence(self):
        engine, coordinator = self._student("test-only")
        task = coordinator.prepare_task(
            "test-only",
            "K2",
            role="independent_pre",
            mode="independent_assessment",
        )
        before = engine.get_state("test-only").to_dict()
        cycle = coordinator.solve_and_submit(
            task, strategy="concept_misconception"
        )
        after = engine.get_state("test-only").to_dict()
        self.assertEqual(cycle["evaluation"]["outcome"], "incorrect")
        self.assertEqual(cycle["evaluation"]["error_type"], "concept")
        self.assertEqual(before["knowledge_mastery"], after["knowledge_mastery"])
        self.assertEqual(before["current_day"], after["current_day"])
        self.assertEqual(before["memory_strength"], after["memory_strength"])
        self.assertEqual(cycle["next_action"]["action_type"], "error_diagnosis")
        decision = self.store.list_decision_records("test-only", limit=1)[0]
        self.assertEqual(
            decision["context"]["context"]["previous_event_id"], cycle["event_id"]
        )

    def test_submission_is_idempotent_and_cycle_trace_is_complete(self):
        engine, coordinator = self._student("trace")
        task = coordinator.prepare_task(
            "trace", "K2", role="training", mode="practice"
        )
        public = PublicQuestion.from_dict(task["public_question"])
        draft = SimulatedStudentSolver().solve(
            public, student_id="trace", strategy="accurate"
        )
        first = coordinator.submit_answer(task["task_id"], draft)
        again = coordinator.submit_answer(task["task_id"], draft)
        self.assertEqual(first["event_id"], again["event_id"])
        self.assertEqual(len(self.store.query_events("trace")), 1)
        trace = V12TrajectoryService(self.store).trace("trace")
        self.assertEqual(trace["cycle_count"], 1)
        self.assertTrue(trace["all_cycles_complete"])
        cycle = trace["cycles"][0]
        self.assertEqual(cycle["event"]["event_id"], first["event_id"])
        self.assertEqual(cycle["assessment"]["assessment_id"], first["assessment_id"])
        self.assertEqual(cycle["transition"]["trigger_event_id"], first["event_id"])
        self.assertEqual(cycle["snapshot"]["transition_id"], first["transition_id"])
        self.assertEqual(cycle["student_answer"]["answer_text"], "B")
        self.assertEqual(cycle["data_origins"]["student_answer"], "simulated")

        self.store.close()
        self.store = TyploreStore(self.db_path)
        reopened = V12TrajectoryService(self.store).trace("trace")
        self.assertEqual(reopened["cycle_count"], 1)
        self.assertTrue(reopened["all_cycles_complete"])

    def test_three_knowledge_points_have_training_independent_and_transfer_items(self):
        rows = [
            row for row in self.store.list_learning_materials()
            if (row.get("metadata") or {}).get("v12_question_id")
        ]
        self.assertEqual(len(rows), 11)
        for knowledge_id in ("K2", "K3", "K4"):
            roles = {
                row["metadata"]["v12_role"]
                for row in rows
                if row["metadata"]["v12_knowledge_id"] == knowledge_id
            }
            self.assertIn("training", roles)
            self.assertIn("transfer", roles)
            if knowledge_id == "K2":
                self.assertIn("delayed", roles)
            self.assertTrue(
                {"independent", "independent_pre", "independent_post"}.intersection(roles)
            )
        self.assertTrue(all(row["data_origin"] == "simulated" for row in rows))
        self.assertTrue(all(row["metadata"]["review_status"] == "approved" for row in rows))

    def test_experiment_a_feedback_difference_comes_from_generated_answers(self):
        report = run_feedback_experiment(self.store, run_id="ta")
        self.assertTrue(report["same_initial_knowledge"])
        self.assertTrue(report["same_public_question"])
        self.assertEqual(report["comparison"]["A_generated_answer"], "B")
        self.assertEqual(report["comparison"]["B_generated_answer"], "A")
        self.assertEqual(report["comparison"]["A_grade"], "correct")
        self.assertEqual(report["comparison"]["B_grade"], "incorrect")
        self.assertEqual(report["comparison"]["B_error_type"], "concept")
        self.assertNotEqual(
            report["comparison"]["A_next_action"],
            report["comparison"]["B_next_action"],
        )
        self.assertTrue(report["comparison"]["mastery_unchanged_in_both"])
        self.assertTrue(all(
            item["data_origins"]["student_answer"] == "simulated"
            for item in report["reports"]
        ))

    def test_experiment_b_corrects_error_with_different_post_question(self):
        report = run_correction_experiment(self.store, run_id="tb")
        self.assertEqual(report["pre_test"]["evaluation"]["outcome"], "incorrect")
        self.assertEqual(report["pre_test"]["evaluation"]["error_type"], "concept")
        self.assertEqual(report["targeted_learning"]["evaluation"]["outcome"], "correct")
        self.assertEqual(report["post_test_new_question"]["evaluation"]["outcome"], "correct")
        self.assertTrue(report["different_question_ids"])
        self.assertTrue(report["error_corrected"])
        self.assertGreater(
            report["mastery"]["after_targeted_learning"],
            report["mastery"]["before"],
        )
        self.assertEqual(
            report["mastery"]["after_post_test"],
            report["mastery"]["after_targeted_learning"],
            "复测不能制造新的教学增益",
        )
        self.assertTrue(report["trace"]["all_cycles_complete"])

    def test_experiment_c_transfer_uses_new_question_and_new_scenario(self):
        report = run_transfer_experiment(self.store, run_id="tc")
        self.assertEqual(report["training_outcome"], "correct")
        self.assertEqual(report["transfer_outcome"], "correct")
        self.assertTrue(report["new_question_not_same_id"])
        self.assertTrue(report["new_scenario_not_same_prompt"])
        self.assertEqual(report["transfer_role"], "transfer")
        self.assertNotEqual(
            report["training"]["learning_material"]["public_question"]["options"],
            report["transfer_test"]["learning_material"]["public_question"]["options"],
        )
        self.assertTrue(report["trace"]["all_cycles_complete"])

    def test_schema_remains_v4_and_simulated_data_is_not_real(self):
        self.assertEqual(DATABASE_SCHEMA_VERSION, 4)
        report = run_correction_experiment(self.store, run_id="origin")
        for key in ("pre_test", "targeted_learning", "post_test_new_question"):
            cycle = report[key]
            self.assertEqual(cycle["data_origins"]["student_answer"], "simulated")
            self.assertEqual(cycle["data_origins"]["evaluator"], "inferred_rule")
            self.assertNotEqual(cycle["data_origins"]["student_answer"], "real")


if __name__ == "__main__":
    unittest.main()
