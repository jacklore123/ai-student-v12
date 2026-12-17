import tempfile
import unittest
from pathlib import Path

from ai_student.experiments.adaptive_learning import (
    INITIAL_PROFILES,
    run_experiment,
)
from ai_student.storage.database import TyploreStore


class AdaptiveExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tempdir = tempfile.TemporaryDirectory()
        cls.output = Path(cls.tempdir.name) / "run1"
        cls.result = run_experiment(cls.output, repeats=1, seed=7)
        cls.representative = {
            item["profile"]: item
            for item in cls.result["results"]
            if item["condition"] == "adaptive" and item["repeat"] == 0
        }

    @classmethod
    def tearDownClass(cls):
        cls.tempdir.cleanup()

    def test_three_students_have_equal_total_and_different_distribution(self):
        totals = {sum(values.values()) for values in INITIAL_PROFILES.values()}
        self.assertEqual(totals, {3.0})
        self.assertEqual(len({tuple(sorted(values.items())) for values in INITIAL_PROFILES.values()}), 3)

    def test_all_students_share_course_goal_and_structure(self):
        knowledge_sets = {
            tuple(sorted(item["final_mastery"])) for item in self.representative.values()
        }
        self.assertEqual(len(knowledge_sets), 1)
        self.assertEqual(next(iter(knowledge_sets)), ("K1", "K2", "K3", "K4", "K5", "K6"))

    def test_no_student_id_route_branching_in_experiment_source(self):
        source = Path("ai_student/experiments/adaptive_learning.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn('student_id == "A"', source)
        self.assertNotIn("student_id == 'A'", source)
        self.assertNotIn('if profile == "A"', source)

    def test_adaptive_routes_differ_and_read_latest_state(self):
        signatures = {
            profile: tuple(
                route["action"]["knowledge_point_id"]
                for route in item["routes"]
            )
            for profile, item in self.representative.items()
        }
        self.assertEqual(len(set(signatures.values())), 3)
        for item in self.representative.values():
            for previous, current in zip(item["routes"], item["routes"][1:]):
                self.assertEqual(
                    previous["masteries_after"], current["masteries_before"]
                )

    def test_events_transitions_and_routes_can_be_replayed(self):
        store = TyploreStore(self.output / "adaptive_experiment.db")
        try:
            for item in self.representative.values():
                events = store.query_events(item["student_id"])
                records = store.query_assessments(item["student_id"])
                self.assertEqual(len(events), len(item["routes"]))
                self.assertEqual(len(records), len(item["routes"]))
                self.assertEqual(
                    [event.event_id for event in events],
                    [route["event_id"] for route in item["routes"]],
                )
                self.assertTrue(
                    all(event.data_origin == "simulated" for event in events)
                )
        finally:
            store.close()

    def test_adaptive_and_fixed_conditions_export_metrics(self):
        adaptive = self.result["summary"]["adaptive"]
        fixed = self.result["summary"]["fixed"]
        self.assertEqual(adaptive["students"], 3)
        self.assertEqual(fixed["students"], 3)
        self.assertGreaterEqual(
            adaptive["route_diversity_mean"], fixed["route_diversity_mean"]
        )
        self.assertEqual(adaptive["prerequisite_violations_mean"], 0.0)
        for name in (
            "students.csv", "learning_events.csv", "learning_routes.csv",
            "knowledge_mastery.csv", "experiment_metrics.csv",
            "adaptive_learning_experiment_report.md",
        ):
            self.assertTrue((self.output / name).is_file(), name)

    def test_same_seed_is_reproducible(self):
        second = run_experiment(
            Path(self.tempdir.name) / "run2", repeats=1, seed=7
        )
        first_signatures = {
            (item["condition"], item["profile"], item["route_signature"])
            for item in self.result["results"]
        }
        second_signatures = {
            (item["condition"], item["profile"], item["route_signature"])
            for item in second["results"]
        }
        self.assertEqual(first_signatures, second_signatures)


if __name__ == "__main__":
    unittest.main()
