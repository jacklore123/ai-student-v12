"""V11.2 single-chapter autonomous learning-loop tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_student.assessment import (
    DeterministicGrader,
    QuestionProvider,
    QuestionUnavailableError,
)
from ai_student.assessment.models import Question
from ai_student.diagnosis import DiagnosisEngine
from ai_student.domain import LearningAction
from ai_student.engine import TyploreEngine
from ai_student.experiments.single_chapter_autonomous import (
    INITIAL_STATE,
    register_experiment_questions,
    run_ab_experiment,
    run_error_type_experiment,
)
from ai_student.knowledge import KnowledgeEngine
from ai_student.knowledge.curriculum import CourseGraphService
from ai_student.importers.content_input import ContentIngestor
from ai_student.services.autonomous_loop import (
    AutonomousLoopError,
    AutonomousLoopService,
)
from ai_student.storage.database import DATABASE_SCHEMA_VERSION, TyploreStore


class V112AutonomousTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "v112.db"
        self.store = TyploreStore(self.db_path)

    def tearDown(self):
        self.store.close()
        self.tempdir.cleanup()

    def _mvp(self):
        return KnowledgeEngine(self.store).build_uniform_acceleration_mvp()

    def _student_with_state(self, student_id="s1", values=None):
        self.store.create_student(student_id, student_id)
        values = values or {
            "K1": 0.80,
            "K2": 0.40,
            "K3": 0.60,
            "K4": 0.60,
            "K5": 0.60,
            "K6": 0.50,
        }
        for knowledge_id, mastery in values.items():
            self.store.seed_knowledge_state(
                student_id,
                knowledge_id,
                mastery,
                data_origin="simulated",
                timestamp="2026-01-01T00:00:00Z",
            )
        engine = TyploreEngine(self.store)
        engine.state_engine.ensure_state(student_id, "2026-01-01T00:00:00Z")
        return engine

    def test_course_graph_merges_json_and_edges_with_stable_origins(self):
        knowledge = KnowledgeEngine(self.store)
        knowledge.add_knowledge_point(
            "E1", "物理", "图", "E1", prerequisites=[]
        )
        knowledge.add_knowledge_point(
            "E2", "物理", "图", "E2", prerequisites=["E1"]
        )
        knowledge.add_edge("E1", "E2", relation="requires")
        graph = CourseGraphService(self.store).build("物理")
        self.assertEqual(graph.effective_prerequisites["E2"], ["E1"])
        self.assertEqual(
            {item["origin"] for item in graph.dependencies},
            {"legacy_json", "knowledge_edges"},
        )
        self.assertEqual(graph.validation["dependencies"]["E2"], ["E1"])

    def test_content_extraction_preserves_segments_without_claiming_understanding(self):
        text_path = Path(self.tempdir.name) / "lesson.txt"
        text_path.write_text(
            "匀变速直线运动的第一段教材正文，用来验证来源分段。" * 3,
            encoding="utf-8",
        )
        document = ContentIngestor().inspect(text_path)
        self.assertEqual(document.segments[0]["locator"], "document")
        self.assertIn("匀变速直线运动", document.segments[0]["text"])
        result = KnowledgeEngine(self.store).ingest_material(text_path)
        self.assertEqual(result["segments"], 1)
        self.assertEqual(
            result["ingestion_status"], "source_registered_text_extracted"
        )
        self.assertEqual(
            self.store.list_knowledge_points(), [],
            "文本提取不能自动冒充知识点提取",
        )
        metadata = self.store.connection.execute(
            "SELECT metadata_json FROM knowledge_sources WHERE source_id=?",
            (result["source_id"],),
        ).fetchone()["metadata_json"]
        self.assertIn("segments", metadata)
        self.assertIn("lesson.txt", metadata)

    def test_edge_only_prerequisite_is_seen_by_rule_strategy(self):
        knowledge = KnowledgeEngine(self.store)
        knowledge.add_knowledge_point("E1", "物理", "图", "基础")
        knowledge.add_knowledge_point("E2", "物理", "图", "进阶")
        knowledge.add_edge("E1", "E2")
        engine = self._student_with_state(
            "edge-student", {"E1": 0.20, "E2": 0.80}
        )
        action = engine.select_next_action("edge-student", strategy="rule")
        self.assertEqual(action.knowledge_point_id, "E1")
        self.assertIn("前置", action.reason)
        graph = CourseGraphService(self.store).build("物理")
        self.assertEqual(graph.effective_prerequisites["E2"], ["E1"])

    def test_decision_candidates_are_deduplicated_by_target_and_action(self):
        self._mvp()
        engine = self._student_with_state()
        engine.select_next_action("s1", strategy="rule")
        record = self.store.list_decision_records("s1", limit=1)[0]
        keys = [
            (item["knowledge_point_id"], item["action_type"])
            for item in record["candidates"]
        ]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn("rule-policy/3", record["model_version"])

    def test_new_student_diagnosis_covers_course_and_unknown_is_not_zero(self):
        self._mvp()
        self.store.create_student("new", "新学生")
        result = DiagnosisEngine(self.store).diagnose(
            "new", course_subject="物理"
        )
        self.assertEqual(result["coverage"]["total"], 6)
        self.assertEqual(result["coverage"]["not_started"], 6)
        self.assertEqual(len(result["diagnoses"]), 6)
        for item in result["diagnoses"]:
            self.assertEqual(item["status"], "not_started")
            self.assertIsNone(item["mastery"])
            self.assertEqual(item["evidence_ids"], [])
            self.assertIn("not_started", item["deficits"])
        self.assertEqual(self.store.get_knowledge_states("new"), [])

    def test_one_assessment_is_insufficient_and_two_can_support_classification(self):
        self._mvp()
        engine = self._student_with_state(
            "diag-s", {**INITIAL_STATE, "K1": 0.90, "K2": 0.40}
        )
        action = LearningAction(
            "assessment",
            "K2",
            "加速度概念",
            0.5,
            10,
            "独立证据",
            "independent_assessment",
        )
        engine.run_independent_assessment(
            "diag-s",
            action,
            outcome="incorrect",
            timestamp="2026-01-02T10:00:00Z",
            data_origin="simulated",
            evidence={"error_type": "concept"},
        )
        first = DiagnosisEngine(self.store).diagnose(
            "diag-s", course_subject="物理"
        )
        k2 = next(x for x in first["diagnoses"] if x["knowledge_id"] == "K2")
        self.assertEqual(k2["status"], "insufficient_evidence")
        self.assertIn("insufficient_evidence", k2["deficits"])
        self.assertEqual(k2["errors"][0]["error_type"], "concept")
        engine.run_independent_assessment(
            "diag-s",
            action,
            outcome="incorrect",
            timestamp="2026-01-03T10:00:00Z",
            data_origin="simulated",
            evidence={"error_type": "concept"},
        )
        second = DiagnosisEngine(self.store).diagnose(
            "diag-s", course_subject="物理"
        )
        k2 = next(x for x in second["diagnoses"] if x["knowledge_id"] == "K2")
        self.assertEqual(k2["status"], "below_target")
        self.assertEqual(k2["evidence_count"], 2)

    def test_prerequisite_unknown_is_not_reported_as_certain_gap(self):
        self._mvp()
        self.store.create_student("prereq-new", "前置未学")
        result = DiagnosisEngine(self.store).diagnose(
            "prereq-new", course_subject="物理"
        )
        k2 = next(x for x in result["diagnoses"] if x["knowledge_id"] == "K2")
        self.assertEqual(k2["prerequisite_status"][0]["status"], "prerequisite_unknown")
        self.assertNotIn("prerequisite_gap:K1", k2["deficits"])

    def test_question_provider_requires_approved_material(self):
        self._mvp()
        knowledge = KnowledgeEngine(self.store)
        knowledge.add_material(
            "K2",
            "single_choice",
            "未审核题",
            "题干",
            answer="A",
            options=["A", "B"],
            purpose="independent_assessment",
            review_status="unreviewed",
            data_origin="inferred",
        )
        provider = QuestionProvider(self.store)
        self.assertEqual(
            provider.find_questions("K2", "independent_assessment"), []
        )
        with self.assertRaises(QuestionUnavailableError):
            provider.select("K2", "independent_assessment")
        register_experiment_questions(self.store)
        question = provider.select("K2", "independent_assessment")
        self.assertEqual(question.review_status, "approved")
        self.assertEqual(question.data_origin, "simulated")

    def test_deterministic_grader_handles_choice_numeric_text_and_empty(self):
        grader = DeterministicGrader()
        choice = Question(
            "q1", "m1", "k1", "practice", "single_choice", "题干",
            ["A", "B"], "B", {"distractor_errors": {"A": "concept"}},
            0.5, "simulated",
        )
        self.assertEqual(grader.grade(choice, "B").outcome, "correct")
        wrong = grader.grade(choice, "A")
        self.assertEqual((wrong.outcome, wrong.error_type), ("incorrect", "concept"))
        empty = grader.grade(choice, " ")
        self.assertEqual((empty.outcome, empty.score, empty.error_type), ("unanswered", 0.0, None))

        numeric = Question(
            "q2", "m2", "k1", "practice", "numeric", "计算",
            [], "2 m/s^2", {"expected_unit": "m/s^2", "tolerance": 0.01},
            0.5, "simulated",
        )
        self.assertEqual(grader.grade(numeric, "2.0 m/s^2").outcome, "correct")
        self.assertEqual(grader.grade(numeric, "2 m/s").error_type, "calculation")

        multiple = Question(
            "q3", "m3", "k1", "practice", "multiple_choice", "多选",
            [], ["A", "C"], {"allow_partial": True},
            0.5, "simulated",
        )
        self.assertEqual(grader.grade(multiple, "A").outcome, "partial")
        keyword = Question(
            "q4", "m4", "k1", "practice", "short", "解释",
            [], "斜率表示加速度", {"required_keywords": ["斜率", "加速度"]},
            0.5, "simulated",
        )
        self.assertEqual(grader.grade(keyword, "图线斜率就是加速度").outcome, "correct")

    def test_autonomous_independent_test_requires_answer_and_is_idempotent(self):
        self._mvp()
        register_experiment_questions(self.store)
        engine = self._student_with_state("loop-s")
        loop = AutonomousLoopService(self.store, engine)
        action = LearningAction(
            "assessment",
            "K2",
            "加速度概念",
            0.5,
            10,
            "独立测验",
            "independent_assessment",
        )
        task = loop.prepare_task(
            "loop-s", action, mode="independent_assessment"
        )
        self.assertEqual(task.status, "pending")
        self.assertEqual(self.store.query_events("loop-s"), [])
        before = engine.get_state("loop-s")
        result = loop.submit_answer(
            task.task_id,
            "loop-s",
            "sub-1",
            "A",
            submitted_at="2026-01-02T10:00:00Z",
            data_origin="simulated",
        )
        after = engine.get_state("loop-s")
        self.assertEqual(result["grade_result"]["outcome"], "incorrect")
        self.assertEqual(result["grade_result"]["error_type"], "concept")
        self.assertEqual(result["grade_result"]["evidence"]["question_id"], "EXP-K2-CONCEPT-01")
        self.assertTrue(result["assessment_only"])
        self.assertEqual(before.knowledge_state, after.knowledge_state)
        self.assertEqual(before.current_day, after.current_day)
        self.assertEqual(before.memory_strength, after.memory_strength)
        self.assertEqual(result["feedback"]["kind"], "independent_test_result")
        repeated = loop.submit_answer(
            task.task_id, "loop-s", "sub-1", "A", data_origin="simulated"
        )
        self.assertEqual(repeated["assessment_id"], result["assessment_id"])
        self.assertEqual(len(self.store.query_events("loop-s")), 1)
        with self.assertRaises(AutonomousLoopError):
            loop.submit_answer(
                task.task_id, "loop-s", "sub-2", "B", data_origin="simulated"
            )

        self.store.close()
        self.store = TyploreStore(self.db_path)
        reopened = AutonomousLoopService(self.store)
        self.assertEqual(reopened.get_task(task.task_id).status, "submitted")
        again = reopened.submit_answer(
            task.task_id, "loop-s", "sub-1", "A", data_origin="simulated"
        )
        self.assertEqual(again["event_id"], result["event_id"])
        self.assertEqual(len(self.store.query_events("loop-s")), 1)

    def test_practice_feedback_updates_state_in_separate_mode(self):
        self._mvp()
        knowledge = KnowledgeEngine(self.store)
        knowledge.add_material(
            "K2",
            "single_choice",
            "加速度练习题",
            "速度变化越快，加速度如何变化？",
            rubric={"distractor_errors": {"A": "concept"}},
            answer="B",
            options=["A. 越小", "B. 越大"],
            purpose="practice",
            review_status="approved",
            data_origin="simulated",
            metadata={"question_id": "PRACTICE-K2-01", "question_type": "single_choice"},
        )
        engine = self._student_with_state("practice-s")
        loop = AutonomousLoopService(self.store, engine)
        action = LearningAction(
            "practice", "K2", "加速度练习", 0.4, 10, "练习", "rule"
        )
        task = loop.prepare_task("practice-s", action, mode="practice")
        before = engine.get_state("practice-s")
        result = loop.submit_answer(
            task.task_id,
            "practice-s",
            "practice-sub",
            "B",
            submitted_at="2026-01-02T10:00:00Z",
            data_origin="simulated",
        )
        after = engine.get_state("practice-s")
        self.assertFalse(result["assessment_only"])
        self.assertEqual(result["feedback"]["kind"], "practice_feedback")
        self.assertEqual(after.current_day, before.current_day + 1)
        self.assertGreater(
            after.knowledge_state["K2"].mastery,
            before.knowledge_state["K2"].mastery,
        )

    def test_ab_experiment_uses_same_question_and_grades_actual_answers(self):
        report = run_ab_experiment(self.store)
        self.assertTrue(report["same_initial_state"])
        self.assertTrue(report["same_question"])
        self.assertEqual(report["comparison"]["A_error_type"], "concept")
        self.assertIsNone(report["comparison"]["B_error_type"])
        self.assertEqual(report["comparison"]["A_next_action"], "error_diagnosis")
        self.assertEqual(report["comparison"]["B_next_action"], "learn_concept")
        self.assertTrue(report["comparison"]["mastery_unchanged_in_both"])
        reports = report["reports"]
        self.assertEqual(reports[0]["question"]["question_id"], reports[1]["question"]["question_id"])
        self.assertEqual(reports[0]["data_origin"], "simulated")
        self.assertEqual(reports[0]["grade"]["evidence"]["response"], "A")
        self.assertEqual(reports[1]["grade"]["evidence"]["response"], "B")

    def test_four_graded_error_types_lead_to_four_correction_actions(self):
        report = run_error_type_experiment(self.store)
        self.assertEqual(
            report["comparison"],
            {
                "concept": "error_diagnosis",
                "formula": "formula_application",
                "calculation": "worked_example",
                "graph": "graph_analysis",
            },
        )
        for item in report["reports"]:
            self.assertEqual(item["grade"]["error_type"], item["case"])
            self.assertEqual(item["data_origin"], "simulated")

    def test_planner_has_no_student_id_route_branch_and_schema_is_unchanged(self):
        root = Path(__file__).resolve().parents[1]
        source = (
            root / "ai_student" / "intelligence" / "strategies" / "rule_strategy.py"
        ).read_text(encoding="utf-8")
        experiment = (
            root / "ai_student" / "experiments" / "single_chapter_autonomous.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn('student_id == "A"', source)
        self.assertNotIn("student_id == " + '"A"', experiment)
        self.assertEqual(DATABASE_SCHEMA_VERSION, 4)


if __name__ == "__main__":
    unittest.main()
