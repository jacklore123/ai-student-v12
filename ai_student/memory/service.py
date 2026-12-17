"""Layered, evidence-traceable learning memory for V11.

L0 is the immutable LearningEvent/Assessment/Transition ledger.  This
service stores L1 episodes, L2 stage summaries and L3 long-term summaries.
Every memory record must cite existing raw evidence ids.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional

from ai_student.storage.database import TyploreStore
from ai_student.trajectory.events import normalize_timestamp, utc_now


class MemoryEvidenceError(ValueError):
    pass


class LearningMemoryService:
    ALGORITHM_VERSION = "typlore-memory/1"

    def __init__(self, store: TyploreStore) -> None:
        self.store = store

    def _valid_evidence_ids(self, student_id: str) -> tuple[set[str], set[str]]:
        event_ids = {event.event_id for event in self.store.query_events(student_id)}
        ids = set(event_ids)
        ids.update(item.assessment_id for item in self.store.query_assessments(student_id))
        ids.update(
            item["decision_id"]
            for item in self.store.list_decision_records(student_id, limit=100000)
        )
        return ids, event_ids

    def _validate(self, student_id: str, evidence_ids: List[str]) -> None:
        evidence_ids = [str(item).strip() for item in evidence_ids if str(item).strip()]
        if not evidence_ids:
            raise MemoryEvidenceError("memory must cite at least one evidence id")
        valid, event_ids = self._valid_evidence_ids(student_id)
        missing = sorted(set(evidence_ids) - valid)
        if missing:
            raise MemoryEvidenceError("unknown evidence ids: " + ", ".join(missing))
        if not any(item in event_ids for item in evidence_ids):
            raise MemoryEvidenceError(
                "memory must ultimately cite at least one raw learning event"
            )

    def record_episode(
        self,
        student_id: str,
        summary: str,
        evidence_ids: List[str],
        source: str = "simulated",
        confidence: float = 0.7,
    ) -> str:
        evidence_ids = list(dict.fromkeys(
            str(item).strip() for item in evidence_ids if str(item).strip()
        ))
        self._validate(student_id, evidence_ids)
        return self.store.add_memory_record(
            student_id, "L1", "learning_episode", summary, evidence_ids,
            source, confidence, self.ALGORITHM_VERSION,
        )

    def record_episode_from_events(
        self,
        student_id: str,
        event_ids: List[str],
        summary: Optional[str] = None,
        source: str = "inferred",
        confidence: float = 0.7,
    ) -> str:
        """Create an L1 episode whose evidence is a concrete event subset."""

        clean_ids = sorted({str(item).strip() for item in event_ids if str(item).strip()})
        if not clean_ids:
            raise MemoryEvidenceError("an episode requires at least one event")
        events_by_id = {
            event.event_id: event for event in self.store.query_events(student_id)
        }
        missing = [item for item in clean_ids if item not in events_by_id]
        if missing:
            raise MemoryEvidenceError("unknown event ids: " + ", ".join(missing))
        selected = sorted(
            (events_by_id[item] for item in clean_ids),
            key=lambda event: (event.timestamp, event.event_id),
        )
        if summary is None:
            topics = list(dict.fromkeys(
                event.knowledge_id or "未指定" for event in selected
            ))
            actions = list(dict.fromkeys(event.action for event in selected))
            summary = (
                f"完成 {len(selected)} 条学习事件；行动：{'、'.join(actions)}；"
                f"知识点：{'、'.join(topics[:4])}。"
            )
        return self.record_episode(
            student_id, summary, clean_ids, source=source, confidence=confidence
        )

    def build_stage_summary(
        self,
        student_id: str,
        start: Optional[str] = None,
        end: Optional[str] = None,
    ) -> str:
        events = self.store.query_events(
            student_id,
            start=normalize_timestamp(start) if start else None,
            end=normalize_timestamp(end) if end else None,
        )
        if not events:
            raise MemoryEvidenceError("no raw events in the requested period")
        assessments = self.store.query_assessments(student_id)
        assessment_by_event = {item.event_id: item for item in assessments if item.event_id}
        outcomes = Counter()
        knowledge = Counter()
        errors = Counter()
        for event in events:
            knowledge[event.knowledge_id or "未指定"] += 1
            assessment = assessment_by_event.get(event.event_id)
            if assessment:
                outcomes[assessment.outcome] += 1
                evidence = assessment.evidence if isinstance(assessment.evidence, dict) else {}
                if evidence.get("error_type"):
                    errors[str(evidence["error_type"])] += 1
        top_knowledge = "、".join(f"{key}({value})" for key, value in knowledge.most_common(3))
        top_errors = "、".join(f"{key}({value})" for key, value in errors.most_common(3)) or "无"
        content = (
            f"阶段共 {len(events)} 条学习事件，涉及 {top_knowledge or '无知识点'}；"
            f"评估结果 {dict(outcomes)}；主要错误类型：{top_errors}。"
        )
        evidence_ids = [event.event_id for event in events]
        return self.store.add_memory_record(
            student_id, "L2", "stage_summary", content, evidence_ids,
            "rule_summary", 0.8, self.ALGORITHM_VERSION,
        )

    def record_long_term(
        self,
        student_id: str,
        content: str,
        evidence_ids: List[str],
        source: str = "inferred",
        confidence: float = 0.6,
        supersedes_id: Optional[str] = None,
    ) -> str:
        evidence_ids = list(dict.fromkeys(
            str(item).strip() for item in evidence_ids if str(item).strip()
        ))
        self._validate(student_id, evidence_ids)
        version = 1
        if supersedes_id:
            records = self.store.list_memory_records(student_id, "L3", 10000)
            old = next((item for item in records if item["memory_id"] == supersedes_id), None)
            if old is None:
                raise MemoryEvidenceError("supersedes_id does not exist")
            version = int(old["version"]) + 1
        return self.store.add_memory_record(
            student_id, "L3", "long_term_summary", content, evidence_ids,
            source, confidence, self.ALGORITHM_VERSION,
            version=version, supersedes_id=supersedes_id,
        )

    def consolidate_long_term(
        self,
        student_id: str,
        stage_ids: Optional[List[str]] = None,
    ) -> str:
        """Derive a versioned L3 summary from L1/L2 evidence.

        Only raw evidence ids are copied into L3, so every long-term statement
        can still be traced to immutable events even if an intermediate
        summary is later superseded.
        """

        all_records = self.store.list_memory_records(student_id, limit=100000)
        if stage_ids is not None:
            wanted = set(stage_ids)
            records = [
                item for item in all_records
                if item["memory_id"] in wanted and item["layer"] in ("L1", "L2")
            ]
        else:
            records = [
                item for item in all_records if item["layer"] in ("L1", "L2")
            ]
        if not records:
            raise MemoryEvidenceError("no L1 or L2 summaries are available")
        event_ids = {
            event.event_id for event in self.store.query_events(student_id)
        }
        raw_ids = sorted({
            evidence_id
            for item in records
            for evidence_id in item["evidence_ids"]
            if evidence_id in event_ids
        })
        if not raw_ids:
            raise MemoryEvidenceError(
                "the selected summaries do not resolve to raw learning events"
            )
        latest = sorted(
            records, key=lambda item: (item["created_at"], item["memory_id"])
        )[-1]
        content = (
            f"基于 {len(records)} 条分层摘要和 {len(raw_ids)} 条原始证据形成长期总结。"
            f"最近阶段摘要：{latest['content']}"
        )
        previous = self.store.list_memory_records(student_id, "L3", limit=1)
        supersedes_id = previous[0]["memory_id"] if previous else None
        return self.record_long_term(
            student_id,
            content,
            raw_ids,
            source="inferred",
            confidence=min(0.85, 0.55 + 0.03 * min(len(raw_ids), 10)),
            supersedes_id=supersedes_id,
        )

    def l0(self, student_id: str) -> Dict[str, Any]:
        """Return references to the immutable raw evidence ledger."""

        events = self.store.query_events(student_id)
        return {
            "events": [
                {
                    "event_id": event.event_id,
                    "timestamp": event.timestamp,
                    "knowledge_id": event.knowledge_id,
                    "event_type": event.event_type,
                    "data_origin": event.data_origin,
                }
                for event in events
            ],
            "event_count": len(events),
            "assessment_ids": [
                item.assessment_id for item in self.store.query_assessments(student_id)
            ],
            "decision_ids": [
                item["decision_id"]
                for item in self.store.list_decision_records(student_id, limit=100000)
            ],
        }

    def context(self, student_id: str) -> Dict[str, Any]:
        l0 = self.l0(student_id)
        return {
            "L0": {
                "events": l0["event_count"],
                "assessments": len(l0["assessment_ids"]),
                "decisions": len(l0["decision_ids"]),
            },
            "L1": self.store.list_memory_records(student_id, "L1"),
            "L2": self.store.list_memory_records(student_id, "L2"),
            "L3": self.store.list_memory_records(student_id, "L3"),
        }
