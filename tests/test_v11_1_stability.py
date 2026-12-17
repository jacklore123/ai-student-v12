"""V11.1 engineering stability: replay idempotence and transaction atomicity."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from ai_student.domain import LearningAction
from ai_student.engine import TyploreEngine
from ai_student.services.state_engine import StateEngine
from ai_student.storage.database import TyploreStore
from ai_student.trajectory.assessments import AssessmentRecord
from ai_student.trajectory.events import LearningEvent


class V111StabilityTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "stability.db"
        self.store = TyploreStore(self.db_path)
        self.store.create_student(
            "stability-student",
            "工程稳定性测试学生",
            metadata={"age": 15.0, "data_origin": "simulated"},
        )
        self.store.upsert_knowledge_point(
            "k1",
            "物理",
            "第一章",
            "匀变速直线运动",
            data_origin="simulated",
        )
        self.engine = StateEngine(self.store)

    def tearDown(self):
        if self.store is not None:
            self.store.close()
        self.tempdir.cleanup()

    def _event(
        self,
        event_id: str,
        timestamp: str,
        outcome: str,
        day_index: int,
        assessment_only: bool = False,
    ) -> tuple[LearningEvent, AssessmentRecord]:
        score = 1.0 if outcome == "correct" else 0.5 if outcome == "partial" else 0.0
        event = LearningEvent(
            event_id=event_id,
            student_id="stability-student",
            timestamp=timestamp,
            day_index=day_index,
            session_id="stability-session",
            event_type="assessment" if assessment_only else "practice",
            subject="物理",
            knowledge_id="k1",
            action="assessment" if assessment_only else "practice",
            input={"question": event_id, "assessment_only": assessment_only},
            observation={
                "outcome": outcome,
                "assessment_only": assessment_only,
            },
            evidence_source="stability-test",
            data_origin="simulated",
            duration_seconds=900.0,
        )
        assessment = AssessmentRecord(
            student_id="stability-student",
            knowledge_id="k1",
            event_id=event_id,
            timestamp=timestamp,
            outcome=outcome,
            score=score,
            max_score=1.0,
            evidence={"difficulty": 0.5},
            data_origin="simulated",
            model_version="stability-test/v1",
            correctness=outcome == "correct",
        )
        return event, assessment

    def _record(
        self,
        event_id: str,
        timestamp: str,
        outcome: str,
        day_index: int,
        assessment_only: bool = False,
    ):
        event, assessment = self._event(
            event_id, timestamp, outcome, day_index, assessment_only
        )
        return self.engine.record_learning(
            "stability-student",
            event,
            assessment,
            update_knowledge=not assessment_only,
            update_cognitive=not assessment_only,
        )

    @staticmethod
    def _count(store: TyploreStore, table: str, student_id: str) -> int:
        return int(
            store.connection.execute(
                "SELECT COUNT(*) FROM " + table + " WHERE student_id=?",
                (student_id,),
            ).fetchone()[0]
        )

    def test_repeated_replay_before_and_after_restart_is_idempotent(self):
        self._record("e1", "2026-12-15T08:00:00Z", "correct", 1)
        self._record("e2", "2026-12-16T08:00:00Z", "partial", 2)
        at = "2026-12-16T08:00:00Z"
        events_before = [
            event.to_dict()
            for event in self.store.query_events("stability-student")
        ]
        assessments_before = [
            item.to_dict()
            for item in self.store.query_assessments("stability-student")
        ]
        transitions_before = self._count(
            self.store, "state_transitions", "stability-student"
        )
        current_before = self.store.get_current_state("stability-student").state

        first = self.engine.recompute_state(
            "stability-student", at=at, persist_snapshot=True
        )
        second = self.engine.recompute_state(
            "stability-student", at=at, persist_snapshot=True
        )
        third = self.engine.recompute_state(
            "stability-student", at=at, persist_snapshot=True
        )
        self.assertEqual(first["state"], second["state"])
        self.assertEqual(second["state"], third["state"])
        self.assertEqual(first["replayed_events"], 2)
        self.assertEqual(second["replayed_events"], 2)
        self.assertEqual(third["replayed_events"], 2)
        self.assertEqual(first["algorithm_version"], "typlore-state-replay/2")
        self.assertEqual(
            [item.to_dict() for item in self.store.query_events("stability-student")],
            events_before,
        )
        self.assertEqual(
            [
                item.to_dict()
                for item in self.store.query_assessments("stability-student")
            ],
            assessments_before,
        )
        self.assertEqual(
            self._count(self.store, "state_transitions", "stability-student"),
            transitions_before,
        )
        self.assertEqual(
            self.store.get_current_state("stability-student").state,
            current_before,
            "诊断性重算不能覆盖权威当前状态",
        )

        self.store.close()
        self.store = TyploreStore(self.db_path)
        reopened = StateEngine(self.store).recompute_state(
            "stability-student", at=at, persist_snapshot=False
        )
        self.assertEqual(first["state"], reopened["state"])

    def test_replay_does_not_turn_assessment_only_into_learning_gain(self):
        self._record(
            "test-only",
            "2026-12-15T08:00:00Z",
            "correct",
            0,
            assessment_only=True,
        )
        replayed = self.engine.recompute_state(
            "stability-student",
            at="2026-12-15T08:00:00Z",
            persist_snapshot=False,
        )
        self.assertEqual(replayed["replayed_events"], 1)
        self.assertEqual(replayed["replayed_assessments"], 0)
        self.assertEqual(replayed["state"]["knowledge_state"], {})

    def test_replay_reconstructs_full_engine_owned_state_without_new_formula(self):
        engine = TyploreEngine(self.store, seed=11)
        actions = (
            LearningAction(
                "practice",
                "k1",
                "匀变速直线运动",
                0.4,
                25,
                "正确练习",
                "rule",
            ),
            LearningAction(
                "practice",
                "k1",
                "匀变速直线运动",
                0.5,
                20,
                "错误练习",
                "rule",
            ),
            LearningAction(
                "rest",
                "",
                "休息",
                0.0,
                10,
                "恢复",
                "rule",
            ),
        )
        for action, timestamp, outcome in zip(
            actions,
            (
                "2026-12-15T08:00:00Z",
                "2026-12-15T09:00:00Z",
                "2026-12-15T09:30:00Z",
            ),
            ("correct", "incorrect", "rest"),
        ):
            engine.execute_action(
                "stability-student",
                action,
                outcome=outcome,
                timestamp=timestamp,
                data_origin="simulated",
            )

        current = self.store.get_current_state("stability-student").state
        replayed = self.engine.recompute_state(
            "stability-student",
            at="2026-12-15T09:30:00Z",
            persist_snapshot=False,
        )["state"]

        # Knowledge uses the separately versioned diagnostic replay formula,
        # so it is deliberately not compared with the live adaptive estimator.
        for field in (
            "cognitive_state",
            "learning_state",
            "memory_state",
            "memory_strength",
            "current_day",
            "age",
            "current_goal",
        ):
            self.assertEqual(
                replayed[field],
                current[field],
                "完整重放应与实时引擎的 " + field + " 一致",
            )
        self.assertEqual(replayed["current_day"], 3)
        self.assertLess(replayed["cognitive_state"]["fatigue"], 0.1)
        self.assertAlmostEqual(replayed["memory_strength"], 0.97)

    def test_failure_while_writing_snapshot_rolls_back_all_state_writes(self):
        event, assessment = self._event(
            "rollback-event",
            "2026-12-15T08:00:00Z",
            "correct",
            1,
        )
        with mock.patch.object(
            self.store,
            "_insert_transition_snapshot",
            side_effect=RuntimeError("injected snapshot write failure"),
        ):
            with self.assertRaisesRegex(RuntimeError, "injected snapshot"):
                self.engine.record_learning(
                    "stability-student", event, assessment
                )

        for table in (
            "learning_events",
            "assessments",
            "state_transitions",
            "state_snapshots",
            "student_states",
            "knowledge_states",
        ):
            self.assertEqual(
                self._count(self.store, table, "stability-student"),
                0,
                table + " 出现未回滚的部分写入",
            )

    def test_two_concurrent_learning_transactions_lose_no_evidence(self):
        # Use independent connections to exercise SQLite, not only the
        # process-local RLock of one TyploreStore instance.
        store_a = TyploreStore(self.db_path)
        store_b = TyploreStore(self.db_path)
        reader_store = TyploreStore(self.db_path)
        engines = [
            (TyploreEngine(store_a, seed=101), "2026-12-15T08:00:00Z", "correct"),
            (TyploreEngine(store_b, seed=202), "2026-12-15T08:01:00Z", "incorrect"),
        ]
        barrier = threading.Barrier(2)
        outcomes: list[dict] = []
        failures: list[BaseException] = []
        lock = threading.Lock()
        reader_stop = threading.Event()
        reader_errors: list[BaseException] = []
        reader_versions: list[int] = []

        def read_state():
            try:
                while not reader_stop.is_set():
                    current = reader_store.get_current_state("stability-student")
                    if current is not None:
                        reader_versions.append(current.state_version)
                    time.sleep(0.001)
            except BaseException as exc:
                reader_errors.append(exc)

        def write(engine, timestamp, outcome):
            try:
                barrier.wait(timeout=10)
                action = LearningAction(
                    action_type="practice",
                    knowledge_point_id="k1",
                    target="并发练习",
                    difficulty=0.5,
                    duration_minutes=10,
                    reason="并发事务测试",
                    strategy="stability-test",
                )
                result = engine.execute_action(
                    "stability-student",
                    action,
                    outcome=outcome,
                    timestamp=timestamp,
                    data_origin="simulated",
                )
                with lock:
                    outcomes.append(result)
            except BaseException as exc:
                with lock:
                    failures.append(exc)

        try:
            reader = threading.Thread(target=read_state, daemon=True)
            reader.start()
            threads = [
                threading.Thread(
                    target=write,
                    args=item,
                    daemon=True,
                )
                for item in engines
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=20)
            self.assertTrue(all(not thread.is_alive() for thread in threads))
            reader_stop.set()
            reader.join(timeout=10)
            self.assertFalse(reader.is_alive())
            self.assertEqual(reader_errors, [])
            self.assertEqual(reader_versions, sorted(reader_versions))
            self.assertEqual(failures, [])
            self.assertEqual(len(outcomes), 2)
        finally:
            reader_stop.set()
            store_a.close()
            store_b.close()
            reader_store.close()

        self.assertEqual(
            self._count(self.store, "learning_events", "stability-student"), 2
        )
        self.assertEqual(
            self._count(self.store, "assessments", "stability-student"), 2
        )
        self.assertEqual(
            self._count(self.store, "state_transitions", "stability-student"), 2
        )
        self.assertEqual(
            self._count(self.store, "student_states", "stability-student"), 1
        )
        knowledge = self.store.get_knowledge_states("stability-student")
        self.assertEqual(len(knowledge), 1)
        self.assertEqual(knowledge[0].attempts, 2)
        self.assertEqual(knowledge[0].correct_count, 1)
        self.assertEqual(knowledge[0].error_count, 1)
        current = self.store.get_current_state("stability-student")
        self.assertEqual(current.state["current_day"], 2)
        transition_days = [
            (
                item["after_state_json"],
                item["timestamp"],
            )
            for item in self.store.connection.execute(
                "SELECT after_state_json, timestamp FROM state_transitions "
                "WHERE student_id=? ORDER BY rowid",
                ("stability-student",),
            ).fetchall()
        ]
        self.assertEqual(
            [json.loads(state_json)["current_day"] for state_json, _ in transition_days],
            [1, 2],
            "并发转移必须读取前一个已提交事务的状态，不能都从 0 开始",
        )
        snapshots = self.store.query_snapshots("stability-student")
        self.assertEqual(
            len([item for item in snapshots if item.source == "state_engine_initial"]),
            1,
            "并发首次使用只能建立一个初始状态基准",
        )


if __name__ == "__main__":
    unittest.main()
