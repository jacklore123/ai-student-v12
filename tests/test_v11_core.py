import sqlite3
import tempfile
import unittest
from pathlib import Path

from ai_student.diagnosis import DiagnosisEngine
from ai_student.domain import LearningAction
from ai_student.engine import TyploreEngine
from ai_student.knowledge import KnowledgeEngine, KnowledgeGraphValidationError
from ai_student.memory import LearningMemoryService, MemoryEvidenceError
from ai_student.storage.database import TyploreStore
from tools.migrate_v10_to_v11 import migrate_database


class V11CoreTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.db_path = self.root / "v11.db"
        self.store = TyploreStore(self.db_path)
        self.store.create_student("student-v11", "V11测试学生")
        self.knowledge = KnowledgeEngine(self.store)

    def tearDown(self):
        self.store.close()
        self.tempdir.cleanup()

    def _build_mvp(self):
        return self.knowledge.build_uniform_acceleration_mvp()

    def _engine(self):
        return TyploreEngine(self.store, seed=11)

    def _seed_knowledge(self, engine, values):
        engine.state_engine.ensure_state("student-v11")
        for point_id, mastery in values.items():
            self.store.seed_knowledge_state(
                "student-v11",
                point_id,
                mastery=mastery,
                data_origin="simulated",
            )

    def _mastery_map(self, engine):
        return {
            key: item.mastery
            for key, item in engine.get_state("student-v11").knowledge_state.items()
        }

    def test_source_edition_page_anchor_and_materials_are_structured(self):
        textbook = self.root / "physics.txt"
        textbook.write_text("匀变速直线运动教材原文", encoding="utf-8")
        source_id = self.knowledge.register_source(
            "高中物理必修一",
            textbook,
            source_type="textbook",
            edition="人教版 2019",
            source_version="第 3 次印刷",
            data_origin="real",
        )
        repeated = self.knowledge.register_source(
            "高中物理必修一",
            textbook,
            source_type="textbook",
            edition="人教版 2019",
            source_version="第 3 次印刷",
            data_origin="real",
        )
        self.assertEqual(source_id, repeated)
        self.knowledge.add_chapter(
            "C1", "第二章 匀变速直线运动", 1, source_id, ["理解速度与加速度"]
        )
        self.knowledge.add_knowledge_point(
            "S1",
            "物理",
            "第二章 匀变速直线运动",
            "v-t 图像斜率",
            source_id=source_id,
            chapter_id="C1",
            page_start=31,
            page_end=33,
            locator="p31/paragraph2",
            quote="速度—时间图像的斜率表示加速度",
            data_origin="real",
        )
        example_id = self.knowledge.add_material(
            "S1",
            "worked_example",
            "读取图像斜率",
            "例 2-3",
            source_id=source_id,
            page=32,
            locator="example-2-3",
            answer="a=2 m/s²",
            data_origin="real",
        )
        repeated_id = self.knowledge.add_material(
            "S1",
            "worked_example",
            "读取图像斜率",
            "例 2-3",
            source_id=source_id,
            page=32,
            locator="example-2-3",
            answer="a=2 m/s²",
            data_origin="real",
        )
        self.knowledge.add_material(
            "S1",
            "image",
            "图 2-5 v-t 图像",
            "assets/figure-2-5.png",
            source_id=source_id,
            page=32,
            locator="figure-2-5",
            data_origin="real",
        )
        self.assertEqual(example_id, repeated_id)

        graph = self.store.get_knowledge_graph("物理")
        anchor = graph["anchors"][0]
        self.assertEqual(anchor["source_title"], "高中物理必修一")
        self.assertEqual(anchor["edition"], "人教版 2019")
        self.assertEqual((anchor["page_start"], anchor["page_end"]), (31, 33))
        self.assertEqual(anchor["locator"], "p31/paragraph2")
        self.assertEqual(
            {item["material_type"] for item in graph["materials"]},
            {"worked_example", "image"},
        )
        source = self.store.connection.execute(
            "SELECT edition, source_version, content_sha256, data_origin "
            "FROM knowledge_sources WHERE source_id=?",
            (source_id,),
        ).fetchone()
        self.assertEqual(source["source_version"], "第 3 次印刷")
        self.assertEqual(len(source["content_sha256"]), 64)
        self.assertEqual(source["data_origin"], "real")

    def test_invalid_page_anchor_is_rejected(self):
        source_id = self.knowledge.register_source("测试教材", data_origin="inferred")
        self.knowledge.add_knowledge_point("P1", "物理", "第一章", "测试点")
        with self.assertRaises(ValueError):
            self.knowledge.add_knowledge_point(
                "P1",
                "物理",
                "第一章",
                "测试点",
                source_id=source_id,
                page_start=9,
                page_end=4,
                locator="bad-page",
            )
        graph = self.store.get_knowledge_graph("物理")
        self.assertEqual(graph["anchors"], [])

    def test_graph_rejects_missing_prerequisite_and_rolls_back_point(self):
        with self.assertRaises(KnowledgeGraphValidationError):
            self.knowledge.add_knowledge_point(
                "BAD",
                "物理",
                "测试",
                "缺失前置的知识点",
                prerequisites=["DOES-NOT-EXIST"],
            )
        self.assertNotIn(
            "BAD",
            {item["knowledge_id"] for item in self.store.list_knowledge_points()},
        )

    def test_graph_rejects_cycles_and_self_dependency(self):
        for point_id in ("A", "B", "C"):
            self.knowledge.add_knowledge_point(
                point_id, "物理", "图测试", "知识点" + point_id
            )
        self.knowledge.add_edge("A", "B")
        self.knowledge.add_edge("B", "C")
        with self.assertRaises(KnowledgeGraphValidationError):
            self.knowledge.add_edge("C", "A")
        with self.assertRaises(ValueError):
            self.knowledge.add_edge("A", "A")
        graph = self.store.get_knowledge_graph("物理")
        pairs = {
            (item["source_knowledge_id"], item["target_knowledge_id"])
            for item in graph["edges"]
        }
        self.assertEqual(pairs, {("A", "B"), ("B", "C")})
        self.assertTrue(self.knowledge.validate_graph("物理")["ok"])

    def test_mvp_is_a_validated_six_node_source_grounded_graph(self):
        result = self._build_mvp()
        self.assertTrue(result["validation"]["ok"])
        self.assertEqual(result["validation"]["nodes"], 6)
        graph = self.store.get_knowledge_graph("物理")
        self.assertEqual(len(graph["points"]), 6)
        self.assertEqual(len(graph["anchors"]), 6)
        self.assertEqual(len(graph["materials"]), 12)
        self.assertEqual(len(graph["chapters"]), 1)
        self.assertTrue(all(p["data_origin"] == "inferred" for p in graph["points"]))

    def test_decision_persists_real_candidates_scores_and_elimination_reasons(self):
        self._build_mvp()
        engine = self._engine()
        self._seed_knowledge(engine, {
            "K1": 0.45, "K2": 0.20, "K3": 0.60,
            "K4": 0.60, "K5": 0.65, "K6": 0.50,
        })
        before = self.store.get_current_state("student-v11").state
        selected = engine.select_next_action("student-v11", strategy="rule")
        self.assertEqual(
            self.store.get_current_state("student-v11").state, before,
            "决策只能读取状态，不能修改学生状态",
        )
        records = self.store.list_decision_records("student-v11", limit=1)
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["selected_action"]["action_id"], selected.action_id)
        self.assertGreaterEqual(len(record["candidates"]), 2)
        accepted = [item for item in record["candidates"] if item["selected"]]
        rejected = [item for item in record["candidates"] if not item["selected"]]
        self.assertEqual(len(accepted), 1)
        self.assertTrue(rejected)
        for candidate in record["candidates"]:
            self.assertIn("action_type", candidate)
            self.assertIn("score", candidate)
            self.assertIn("score_components", candidate)
            self.assertIn("status", candidate)
        self.assertEqual(accepted[0]["action_type"], selected.action_type)
        self.assertIsNone(accepted[0]["elimination_reason"])
        self.assertTrue(all(item["elimination_reason"] for item in rejected))
        self.assertEqual(record["context"]["state_day_index"], 0)
        self.assertIn("rule-policy/3", record["model_version"])

    def test_error_evidence_changes_next_decision_and_reason(self):
        self._build_mvp()
        engine = self._engine()
        self._seed_knowledge(engine, {
            "K1": 0.90, "K2": 0.90, "K3": 0.90,
            "K4": 0.40, "K5": 0.45, "K6": 0.50,
        })
        action = LearningAction(
            action_type="formula_application",
            knowledge_point_id="K4",
            target="匀变速直线运动基本公式",
            difficulty=0.7,
            duration_minutes=20,
            reason="错误诊断测试",
            strategy="rule",
        )
        engine.execute_action(
            "student-v11",
            action,
            outcome="incorrect",
            data_origin="simulated",
            evidence={"error_type": "formula_substitution"},
        )
        next_action = engine.select_next_action("student-v11", strategy="rule")
        record = self.store.list_decision_records("student-v11", limit=1)[0]
        chosen = next(item for item in record["candidates"] if item["selected"])
        self.assertEqual(next_action.knowledge_point_id, "K4")
        self.assertEqual(chosen["action_type"], "formula_application")
        self.assertIn("最近错误类型 formula_substitution", next_action.reason)
        self.assertIn("历史错误/部分掌握 1 次", next_action.reason)
        self.assertGreater(chosen["score_components"]["error_history_weight"], 0)

    def test_independent_assessment_does_not_create_learning_gain(self):
        self._build_mvp()
        engine = self._engine()
        self._seed_knowledge(engine, {
            "K1": 0.80, "K2": 0.60, "K3": 0.60,
            "K4": 0.35, "K5": 0.60, "K6": 0.40,
        })
        warmup = LearningAction(
            action_type="learn_concept",
            knowledge_point_id="K1",
            target="基本概念",
            difficulty=0.4,
            duration_minutes=15,
            reason="建立可比较的学习前状态",
            strategy="rule",
        )
        engine.execute_action("student-v11", warmup, outcome="correct")
        before_state = engine.get_state("student-v11")
        before_knowledge = {
            key: item.to_dict()
            for key, item in before_state.knowledge_state.items()
        }
        before_cognitive = before_state.cognitive_state.to_dict()
        before_memory_strength = before_state.memory_strength
        before_day = before_state.current_day
        action = LearningAction(
            action_type="assessment",
            knowledge_point_id="K4",
            target="基本公式独立测验",
            difficulty=0.6,
            duration_minutes=30,
            reason="无反馈延迟/独立测验",
            strategy="independent_test",
        )
        result = engine.run_independent_assessment(
            "student-v11",
            action,
            outcome="correct",
            timestamp="2026-12-17T10:00:00Z",
            data_origin="simulated",
        )
        after_state = engine.get_state("student-v11")
        after_knowledge = {
            key: item.to_dict()
            for key, item in after_state.knowledge_state.items()
        }
        self.assertEqual(before_knowledge, after_knowledge)
        self.assertEqual(before_cognitive, after_state.cognitive_state.to_dict())
        self.assertEqual(before_memory_strength, after_state.memory_strength)
        self.assertEqual(before_day, after_state.current_day)
        self.assertTrue(result["assessment_only"])
        event = [
            item for item in self.store.query_events("student-v11")
            if item.event_id == result["event_id"]
        ][0]
        self.assertEqual(event.event_type, "assessment")
        self.assertTrue(event.observation["assessment_only"])
        assessment = [
            item for item in self.store.query_assessments("student-v11")
            if item.assessment_id == result["assessment_id"]
        ][0]
        self.assertEqual(assessment.outcome, "correct")

    def test_diagnosis_has_evidence_confidence_and_persists_without_state_change(self):
        self._build_mvp()
        engine = self._engine()
        self._seed_knowledge(engine, {
            "K1": 0.75, "K2": 0.60, "K3": 0.60,
            "K4": 0.30, "K5": 0.55, "K6": 0.30,
        })
        action = LearningAction(
            action_type="formula_application",
            knowledge_point_id="K4",
            target="匀变速直线运动基本公式",
            difficulty=0.7,
            duration_minutes=20,
            reason="诊断证据",
            strategy="rule",
        )
        executed = engine.execute_action(
            "student-v11",
            action,
            outcome="incorrect",
            data_origin="simulated",
            evidence={"error_type": "formula_selection"},
        )
        engine.execute_action(
            "student-v11",
            action,
            outcome="incorrect",
            data_origin="simulated",
            evidence={"error_type": "formula_selection"},
        )
        before = self.store.get_current_state("student-v11").state
        diagnosis = DiagnosisEngine(self.store)
        first = diagnosis.diagnose("student-v11")
        self.assertEqual(self.store.get_current_state("student-v11").state, before)
        item = next(
            entry for entry in first["diagnoses"]
            if entry["knowledge_id"] == "K4"
        )
        self.assertIn(executed["assessment_id"], item["evidence_ids"])
        self.assertGreater(item["evidence_count"], 0)
        self.assertIn("formula_application_gap", item["deficits"])
        self.assertGreater(item["confidence"], 0)
        self.assertEqual(item["evidence_refs"][-1]["data_origin"], "simulated")
        self.assertEqual(item["data_origin"], "inferred")
        self.assertEqual(first["diagnosis_id"], None)
        stored = diagnosis.diagnose("student-v11", persist=True)
        self.assertTrue(stored["diagnosis_id"])
        history = diagnosis.history("student-v11")
        self.assertEqual(history[0]["diagnosis_id"], stored["diagnosis_id"])
        self.assertIn(executed["assessment_id"], history[0]["evidence_ids"])
        self.assertEqual(history[0]["data_origin"], "inferred")

    def test_l0_to_l3_memory_is_traceable_versioned_and_rejects_missing_evidence(self):
        self._build_mvp()
        engine = self._engine()
        self._seed_knowledge(engine, {"K1": 0.5, "K2": 0.5})
        first_action = LearningAction(
            "learn_concept", "K1", "基本概念", 0.4, 15, "测试", "rule"
        )
        second_action = LearningAction(
            "practice", "K1", "基本概念练习", 0.5, 20, "测试", "rule"
        )
        first = engine.execute_action("student-v11", first_action, outcome="correct")
        second = engine.execute_action("student-v11", second_action, outcome="partial")
        memory = LearningMemoryService(self.store)
        episode_id = memory.record_episode_from_events(
            "student-v11", [first["event_id"], second["event_id"]]
        )
        stage_id = memory.build_stage_summary("student-v11")
        long_id = memory.consolidate_long_term("student-v11")
        context = memory.context("student-v11")
        self.assertEqual(context["L0"]["events"], 2)
        self.assertEqual(len(context["L1"]), 1)
        self.assertEqual(len(context["L2"]), 1)
        self.assertEqual(len(context["L3"]), 1)
        self.assertEqual(context["L1"][0]["memory_id"], episode_id)
        self.assertEqual(context["L2"][0]["memory_id"], stage_id)
        self.assertTrue(set(context["L3"][0]["evidence_ids"]).issubset(
            {first["event_id"], second["event_id"]}
        ))
        self.assertTrue(
            {item["event_id"] for item in memory.l0("student-v11")["events"]}
            .issuperset(context["L3"][0]["evidence_ids"])
        )

        revised_id = memory.record_long_term(
            "student-v11",
            "新证据形成的长期总结",
            [second["event_id"]],
            source="inferred",
            confidence=0.7,
            supersedes_id=long_id,
        )
        long_records = memory.context("student-v11")["L3"]
        self.assertEqual(len(long_records), 2)
        revised = next(item for item in long_records if item["memory_id"] == revised_id)
        self.assertEqual(revised["version"], 2)
        self.assertEqual(revised["supersedes_id"], long_id)
        self.assertTrue(any(item["memory_id"] == long_id for item in long_records))
        with self.assertRaises(MemoryEvidenceError):
            memory.record_episode("student-v11", "无证据", [])
        with self.assertRaises(MemoryEvidenceError):
            memory.record_episode("student-v11", "只有决策", [
                first["assessment_id"]
            ])

    def test_v11_data_survives_database_reopen(self):
        self._build_mvp()
        engine = self._engine()
        self._seed_knowledge(engine, {"K1": 0.5})
        action = engine.select_next_action("student-v11")
        executed = engine.execute_action("student-v11", action, outcome="correct")
        memory = LearningMemoryService(self.store)
        memory.record_episode_from_events("student-v11", [executed["event_id"]])
        DiagnosisEngine(self.store).diagnose("student-v11", persist=True)
        self.store.close()
        reopened = TyploreStore(self.db_path)
        self.store = reopened
        self.assertEqual(len(reopened.query_events("student-v11")), 1)
        self.assertEqual(len(reopened.list_decision_records("student-v11")), 1)
        self.assertEqual(len(reopened.list_memory_records("student-v11")), 1)
        self.assertEqual(len(reopened.list_diagnosis_records("student-v11")), 1)
        self.assertIn(
            "K1",
            {item["knowledge_id"] for item in reopened.get_knowledge_graph("物理")["points"]},
        )

    def test_v3_database_is_backed_up_and_all_rows_survive_v4_upgrade(self):
        source_id = self.knowledge.register_source("V10教材", data_origin="inferred")
        self.knowledge.add_knowledge_point(
            "OLD-K", "物理", "旧章节", "旧知识点",
            source_id=source_id, locator="old-anchor",
        )
        engine = self._engine()
        self._seed_knowledge(engine, {"OLD-K": 0.5})
        action = LearningAction(
            "practice", "OLD-K", "旧知识点", 0.5, 10, "迁移测试", "rule"
        )
        executed = engine.execute_action("student-v11", action, outcome="correct")
        self.store.close()
        connection = sqlite3.connect(str(self.db_path))
        try:
            connection.execute("PRAGMA foreign_keys=OFF")
            for table in (
                "memory_records", "decision_records", "diagnosis_records",
                "learning_materials", "knowledge_point_sources",
                "knowledge_edges", "knowledge_chapters", "knowledge_sources",
            ):
                connection.execute("DROP TABLE IF EXISTS " + table)
            connection.execute("PRAGMA user_version=3")
            connection.commit()
            before = {
                table: connection.execute(
                    "SELECT COUNT(*) FROM " + table
                ).fetchone()[0]
                for table in (
                    "students", "learning_events", "assessments",
                    "knowledge_points", "state_transitions", "state_snapshots",
                )
            }
        finally:
            connection.close()
        upgraded = TyploreStore(self.db_path)
        self.store = upgraded
        backup = Path(str(self.db_path) + ".pre_v3.bak")
        self.assertTrue(backup.is_file())
        self.assertEqual(upgraded.validate_schema()["schema_version"], 4)
        self.assertEqual(
            upgraded.list_decision_records("student-v11"), []
        )
        for table, count in before.items():
            actual = upgraded.connection.execute(
                "SELECT COUNT(*) FROM " + table
            ).fetchone()[0]
            self.assertEqual(actual, count, "迁移不得丢失或伪造 " + table)
        self.assertTrue(any(
            event.event_id == executed["event_id"]
            for event in upgraded.query_events("student-v11")
        ))
        self.assertTrue(upgraded.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_records'"
        ).fetchone())

    def test_backup_first_migration_tool_is_lossless(self):
        self.store.close()
        target = self.root / "migrated.db"
        report = migrate_database(self.db_path, target)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["schema_version"], 4)
        self.assertTrue(Path(report["backup"]).is_file())
        self.assertEqual(report["row_counts_before"]["students"], 1)
        migrated = TyploreStore(target)
        self.store = migrated
        self.assertIsNotNone(migrated.get_student("student-v11"))


if __name__ == "__main__":
    unittest.main()
