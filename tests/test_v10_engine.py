import tempfile
import unittest
from pathlib import Path

from ai_student.engine import TyploreEngine
from ai_student.storage.database import TyploreStore


NOW = "2026-12-17T08:00:00Z"


class V10EngineTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.store = TyploreStore(Path(self.tempdir.name) / "v10.db")
        self.store.create_student("s1", "V10学生", metadata={"age": 15.0})
        self.store.upsert_knowledge_point(
            "k1", "物理", "第一章", "加速度", difficulty=0.4, data_origin="simulated"
        )
        self.store.seed_knowledge_state(
            "s1", "k1", mastery=0.1, data_origin="simulated", timestamp=NOW
        )
        self.engine = TyploreEngine(self.store, now_factory=lambda: NOW, seed=7)
        self.engine.state_engine.ensure_state("s1", NOW)

    def tearDown(self):
        self.store.close()
        self.tempdir.cleanup()

    def test_unified_state_is_single_authoritative_view(self):
        state = self.engine.get_state("s1")
        self.assertEqual(state.student_id, "s1")
        self.assertEqual(state.current_day, 0)
        self.assertIn("k1", state.knowledge_state)
        self.assertGreaterEqual(len(self.store.query_snapshots("s1")), 1)

    def test_complete_learning_cycle_updates_state_and_next_decision(self):
        before = self.engine.get_state("s1")
        result = self.engine.run_learning_cycle("s1", outcome="correct")
        after = self.engine.get_state("s1")
        self.assertEqual(after.current_day, before.current_day + 1)
        self.assertEqual(len(self.store.query_events("s1")), 1)
        self.assertEqual(len(self.store.query_assessments("s1")), 1)
        self.assertEqual(len(self.store.query_snapshots("s1")), 2)
        self.assertGreater(
            after.knowledge_state["k1"].mastery,
            before.knowledge_state["k1"].mastery,
        )
        self.assertEqual(result["next_state"]["current_day"], 1)
        self.assertEqual(result["next_action"]["strategy"], "rule")
        self.assertTrue(result["next_action"]["reason"])

    def test_mcts_strategy_uses_unified_state_input(self):
        action = self.engine.select_next_action("s1", strategy="legacy_mcts")
        self.assertEqual(action.strategy, "legacy_mcts")
        self.assertIn(
            action.action_type, ("learn", "example", "review", "practice", "rest")
        )
        self.assertTrue(action.reason)

    def test_simulation_can_resume_and_keeps_events(self):
        first = self.engine.simulate_days("s1", 3, seed=11)
        second = self.engine.simulate_days("s1", 2, seed=11)
        self.assertEqual(first["completed_days"], 3)
        self.assertEqual(second["completed_days"], 2)
        self.assertEqual(self.engine.get_state("s1").current_day, 5)
        self.assertEqual(len(self.store.query_events("s1")), 5)
        self.assertTrue(
            all(event.data_origin == "simulated" for event in self.store.query_events("s1"))
        )

    def test_4380_day_simulation_is_persisted_and_replayable(self):
        result = self.engine.simulate_days("s1", 4380, seed=7)
        self.assertEqual(result["completed_days"], 4380)
        self.assertEqual(self.engine.get_state("s1").current_day, 4380)
        self.assertEqual(len(self.store.query_events("s1")), 4380)
        self.assertEqual(len(self.store.query_assessments("s1")), 4380)
        self.assertEqual(len(self.store.query_snapshots("s1")), 4381)


if __name__ == "__main__":
    unittest.main()
