"""V12.1: model-backed student boundary and repeated experiment checks."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ai_student.engine import TyploreEngine
from ai_student.intelligence.mentor import MentorConfig
from ai_student.storage.database import TyploreStore
from ai_student.v12 import (
    ModelBackedStudentSolver,
    ModelStudentUnavailable,
    V12LearningCoordinator,
    V12QuestionBank,
)
from ai_student.v12.experiments import (
    BASE_STATE,
    run_repeated_experiments,
    write_v12_experiment_reports,
)
from ai_student.v12.model_solver import config_from_store


class V12ModelAndRepeatTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "model.db"
        self.store = TyploreStore(self.db_path)
        self.bank = V12QuestionBank(self.store)
        self.bank.register_course()

    def tearDown(self):
        self.store.close()
        self.tempdir.cleanup()

    def _config(self):
        return MentorConfig(
            provider="deepseek",
            base_url="https://api.deepseek.com",
            model="deepseek-chat",
            api_key="test-secret-not-sent",
        )

    def test_model_student_only_receives_public_payload(self):
        captured = {}

        def transport(config, messages):
            captured["config"] = config
            captured["messages"] = messages
            return json.dumps({
                "answer_text": "A",
                "explanation": "我依据当前理解选择 A。",
                "derivation_steps": ["读取公开题干", "比较公开选项", "提交 A"],
                "confidence": 0.63,
            }, ensure_ascii=False)

        public = self.bank.get_public("V12-K2-IND-PRE")
        solver = ModelBackedStudentSolver(self._config(), transport=transport)
        draft = solver.solve(public, student_id="model-student")
        payload = json.dumps(captured["messages"], ensure_ascii=False)
        for forbidden in (
            "expected_answer",
            "distractor_errors",
            '"rubric"',
            "test-secret-not-sent",
        ):
            self.assertNotIn(forbidden, payload)
        self.assertIn("V12-K2-IND-PRE", payload)
        self.assertEqual(draft.answer_text, "A")
        self.assertEqual(draft.generation_source, "model_generated")
        self.assertEqual(draft.data_origin, "simulated")
        self.assertEqual(draft.model_version, "deepseek:deepseek-chat")
        self.assertEqual(len(draft.prompt_hash), 64)
        self.assertEqual(len(draft.derivation_steps), 3)

    def test_model_generated_wrong_answer_is_graded_by_independent_evaluator(self):
        self.store.create_student("model-student", "模拟模型学生")
        for knowledge_id, mastery in BASE_STATE.items():
            self.store.seed_knowledge_state(
                "model-student",
                knowledge_id,
                mastery,
                data_origin="simulated",
                timestamp="2026-02-01T00:00:00Z",
            )
        engine = TyploreEngine(self.store, seed=1201)
        engine.state_engine.ensure_state(
            "model-student", "2026-02-01T00:00:00Z"
        )
        coordinator = V12LearningCoordinator(self.store, engine=engine)
        task = coordinator.prepare_task(
            "model-student",
            "K2",
            role="independent_pre",
            mode="independent_assessment",
        )

        def wrong_transport(config, messages):
            return json.dumps({
                "answer_text": "A",
                "explanation": "模型学生持错误概念。",
                "derivation_steps": ["阅读选项", "按当前概念判断", "提交"],
                "confidence": 0.58,
            }, ensure_ascii=False)

        solver = ModelBackedStudentSolver(self._config(), transport=wrong_transport)
        draft = solver.solve(
            self.bank.get_public("V12-K2-IND-PRE"),
            student_id="model-student",
        )
        cycle = coordinator.submit_answer(task["task_id"], draft)
        self.assertEqual(cycle["evaluation"]["outcome"], "incorrect")
        self.assertEqual(cycle["evaluation"]["error_type"], "concept")
        self.assertEqual(
            cycle["data_origins"]["student_solver"], "model_generated"
        )
        self.assertEqual(
            cycle["data_origins"]["model_version"], "deepseek:deepseek-chat"
        )
        row = self.store.connection.execute(
            "SELECT provider, purpose, metadata_json FROM model_versions "
            "WHERE model_version=?",
            ("deepseek:deepseek-chat",),
        ).fetchone()
        self.assertEqual(row["provider"], "deepseek")
        self.assertEqual(row["purpose"], "v12-student-solver")
        self.assertEqual(
            json.loads(row["metadata_json"])["generation_source"],
            "model_generated",
        )

    def test_invalid_model_output_fails_closed_without_answer_or_state_change(self):
        solver = ModelBackedStudentSolver(
            self._config(),
            transport=lambda config, messages: '{"answer_text":"Z","explanation":"x","derivation_steps":["x"],"confidence":1}',
        )
        with self.assertRaises(ModelStudentUnavailable):
            solver.solve(
                self.bank.get_public("V12-K2-IND-PRE"),
                student_id="no-state-write",
            )

    def test_existing_settings_are_reused_without_logging_secret(self):
        self.store.set_setting("llm_provider", {
            "provider": "deepseek",
            "base_url": "https://api.deepseek.com",
            "model": "deepseek-chat",
            "api_key": "saved-secret",
        })
        config = config_from_store(self.store)
        self.assertEqual(config.model_version, "deepseek:deepseek-chat")
        self.assertEqual(config.api_key, "saved-secret")
        self.assertNotIn("saved-secret", json.dumps(config.redacted()))

    def test_repeated_experiments_are_reproducible_and_summarized(self):
        first = run_repeated_experiments(
            self.store, repeats=3, run_id="detone", seed=50
        )
        self.assertEqual(first["repeats"], 3)
        self.assertEqual(len(first["records"]), 3)
        self.assertEqual(first["summary"]["a_action_changed"]["successes"], 3)
        self.assertEqual(first["summary"]["b_error_corrected"]["successes"], 3)
        self.assertEqual(first["summary"]["c_transfer_correct"]["successes"], 3)
        self.assertEqual(first["records"][0]["seed"], 50)
        self.assertEqual(first["data_origin"], "simulated")
        self.assertEqual(
            first["summary"]["b_error_corrected"]["wilson_95"],
            [0.438494, 1.0],
        )

    def test_report_writer_includes_repeated_run_summary(self):
        output = Path(self.tempdir.name) / "report"
        paths = write_v12_experiment_reports(
            self.store,
            output,
            run_id="summary",
            repeats=2,
            seed=9,
        )
        payload = json.loads(Path(paths["json"]).read_text(encoding="utf-8"))
        self.assertEqual(payload["repeated_runs"]["repeats"], 2)
        markdown = Path(paths["markdown"]).read_text(encoding="utf-8")
        self.assertIn("重复 2 次", markdown)
        self.assertIn("simulated", markdown)


if __name__ == "__main__":
    unittest.main()
