import tempfile
import unittest
from pathlib import Path

from ai_student.domain import LearningAction
from ai_student.engine import TyploreEngine
from ai_student.storage.database import TyploreStore


NOW = "2026-12-17T08:00:00Z"


class V101QualityTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "v101.db"
        self.store = TyploreStore(self.db_path)
        self.store.upsert_knowledge_point(
            "k1", "物理", "第一章", "加速度", difficulty=0.4,
            data_origin="simulated",
        )
        self.engine = TyploreEngine(self.store, now_factory=lambda: NOW, seed=7)

    def tearDown(self):
        self.store.close()
        self.tempdir.cleanup()

    def _new_student(self, student_id, mastery=0.1, metadata=None):
        self.store.create_student(
            student_id, student_id, metadata=metadata or {"age": 15.0}
        )
        self.store.seed_knowledge_state(
            student_id, "k1", mastery=mastery,
            data_origin="simulated", timestamp=NOW, last_practiced_at=NOW,
        )
        self.engine.state_engine.ensure_state(student_id, NOW)

    def test_state_update_persists_after_database_reopen(self):
        self._new_student("s1", mastery=0.1)
        before = self.engine.get_state("s1")
        action = LearningAction(
            action_type="practice",
            knowledge_point_id="k1",
            target="加速度",
            difficulty=0.4,
            duration_minutes=20,
            reason="测试",
            strategy="rule",
        )
        self.engine.execute_action(
            "s1",
            action,
            outcome="correct",
            evidence={"attention": 0.66, "fatigue": 0.51},
        )
        after = self.engine.get_state("s1")
        self.assertGreater(after.knowledge_state["k1"].mastery, before.knowledge_state["k1"].mastery)
        self.assertAlmostEqual(after.cognitive_state.attention, 0.66)
        self.assertAlmostEqual(after.cognitive_state.fatigue, 0.51)
        self.assertGreater(after.memory_strength, before.memory_strength)
        self.store.close()
        self.store = TyploreStore(self.db_path)
        self.engine = TyploreEngine(self.store, now_factory=lambda: NOW, seed=7)
        restored = self.engine.get_state("s1")
        self.assertEqual(restored.to_dict(), after.to_dict())

    def test_rule_and_mcts_return_same_action_contract(self):
        self._new_student("s1", mastery=0.1)
        rule = self.engine.select_next_action("s1", strategy="rule")
        mcts = self.engine.select_next_action("s1", strategy="legacy_mcts")
        self.assertIsInstance(rule, LearningAction)
        self.assertIsInstance(mcts, LearningAction)
        self.assertEqual(set(rule.to_dict()), set(mcts.to_dict()))
        self.assertEqual(rule.strategy, "rule")
        self.assertEqual(mcts.strategy, "legacy_mcts")
        self.assertEqual(mcts.knowledge_point_id, "k1")

    def test_three_students_with_different_initial_states_get_different_routes(self):
        points = [
            ("k-concept", "概念理解", 0.1, 0.65, 0.65),
            ("k-formula", "公式应用", 0.65, 0.1, 0.65),
            ("k-graph", "图像分析", 0.65, 0.65, 0.1),
        ]
        for point_id, name, *_ in points:
            self.store.upsert_knowledge_point(
                point_id, "物理", "运动学", name, data_origin="simulated"
            )
        routes = {}
        for sid, values in zip(("A", "B", "C"), ((0.1, 0.65, 0.65), (0.65, 0.1, 0.65), (0.65, 0.65, 0.1))):
            self.store.create_student(sid, "学生" + sid, metadata={"age": 15.0})
            self.store.seed_knowledge_state(
                sid, "k1", mastery=0.90, data_origin="simulated", timestamp=NOW
            )
            for (point_id, _name, *_), mastery in zip(points, values):
                self.store.seed_knowledge_state(
                    sid, point_id, mastery=mastery, data_origin="simulated", timestamp=NOW
                )
            self.engine.state_engine.ensure_state(sid, NOW)
            first = self.engine.select_next_action(sid, strategy="rule")
            routes[sid] = first.knowledge_point_id
        self.assertEqual(routes, {"A": "k-concept", "B": "k-formula", "C": "k-graph"})

    def test_feedback_rest_and_forgetting(self):
        self._new_student("correct-s", mastery=0.2)
        action = self.engine.select_next_action("correct-s")
        before = self.engine.get_state("correct-s").knowledge_state["k1"].mastery
        self.engine.execute_action("correct-s", action, outcome="correct")
        after = self.engine.get_state("correct-s").knowledge_state["k1"].mastery
        self.assertGreater(after, before)

        self._new_student("wrong-s", mastery=0.2)
        action = self.engine.select_next_action("wrong-s")
        self.engine.execute_action("wrong-s", action, outcome="incorrect")
        self.assertEqual(
            self.store.query_assessments("wrong-s")[-1].evidence["error_type"],
            "unspecified_error",
        )
        self.assertLess(
            self.engine.get_state("wrong-s").knowledge_state["k1"].mastery, 0.2
        )

        self._new_student(
            "rest-s", mastery=0.2,
            metadata={
                "age": 15.0,
                "cognitive_state": {
                    "attention": 0.5, "fatigue": 0.8,
                    "motivation": 0.5, "confusion": 0.5,
                    "source": "simulated",
                },
            },
        )
        rest = LearningAction(
            action_type="rest", knowledge_point_id="k1", target="休息",
            difficulty=0.0, duration_minutes=10, reason="疲劳", strategy="rule",
        )
        self.engine.execute_action("rest-s", rest, outcome="rest")
        rest_state = self.engine.get_state("rest-s")
        self.assertLess(rest_state.cognitive_state.fatigue, 0.8)
        self.assertGreater(rest_state.cognitive_state.attention, 0.5)

        self._new_student("same-day", mastery=0.6)
        self._new_student("delayed", mastery=0.6)
        action = LearningAction(
            action_type="review", knowledge_point_id="k1", target="加速度",
            difficulty=0.3, duration_minutes=10, reason="复习", strategy="rule",
        )
        self.engine.execute_action("same-day", action, outcome="correct", timestamp=NOW)
        self.engine.execute_action(
            "delayed", action, outcome="correct", timestamp="2027-03-27T08:00:00Z"
        )
        same = self.engine.get_state("same-day").knowledge_state["k1"].mastery
        delayed = self.engine.get_state("delayed").knowledge_state["k1"].mastery
        self.assertLess(delayed, same)
        self.assertGreater(self.store.query_assessments("delayed")[-1].normalized_score(), 0.9)

    def test_simulation_seed_resume_and_timestamp_integrity(self):
        self._new_student("s1", mastery=0.1)
        first = self.engine.simulate_days("s1", 10, seed=42)
        self.assertEqual(first["completed_days"], 10)
        self.assertEqual(self.engine.get_state("s1").current_day, 10)
        events = self.store.query_events("s1")
        self.assertEqual([event.day_index for event in events], list(range(10)))
        self.assertTrue(all(event.data_origin == "simulated" for event in events))
        self.assertEqual(len(self.store.query_snapshots("s1")), 11)
        self.engine.simulate_days("s1", 5, seed=42)
        self.assertEqual(self.engine.get_state("s1").current_day, 15)
        self.assertEqual(len(self.store.query_events("s1")), 15)
        self.assertEqual(
            [event.day_index for event in self.store.query_events("s1")],
            list(range(15)),
        )

    def test_same_seed_is_reproducible_and_different_seed_differs(self):
        self._new_student("seed-a", mastery=0.1)
        self._new_student("seed-b", mastery=0.1)
        self._new_student("seed-c", mastery=0.1)
        self.engine.simulate_days("seed-a", 40, seed=99)
        self.engine.simulate_days("seed-b", 40, seed=99)
        self.engine.simulate_days("seed-c", 40, seed=100)
        a = self.engine.get_state("seed-a")
        b = self.engine.get_state("seed-b")
        c = self.engine.get_state("seed-c")
        self.assertEqual(
            a.knowledge_state["k1"].mastery,
            b.knowledge_state["k1"].mastery,
        )
        self.assertNotEqual(
            a.knowledge_state["k1"].mastery,
            c.knowledge_state["k1"].mastery,
        )


if __name__ == "__main__":
    unittest.main()
