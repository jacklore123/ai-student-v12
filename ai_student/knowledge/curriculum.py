"""Canonical course graph shared by validation, diagnosis and planning."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ai_student.knowledge.engine import KnowledgeEngine
from ai_student.storage.database import TyploreStore


PREREQUISITE_RELATIONS = ("depends_on", "requires")


@dataclass(frozen=True)
class CourseGraph:
    subject: Optional[str]
    points: List[Dict[str, Any]]
    effective_prerequisites: Dict[str, List[str]]
    dependencies: List[Dict[str, Any]]
    validation: Dict[str, Any]

    def point_map(self) -> Dict[str, Dict[str, Any]]:
        return {item["knowledge_id"]: item for item in self.points}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "subject": self.subject,
            "points": self.points,
            "effective_prerequisites": self.effective_prerequisites,
            "dependencies": self.dependencies,
            "validation": self.validation,
        }


class CourseGraphService:
    """Resolve legacy prerequisite JSON and graph edges to one read model."""

    def __init__(self, store: TyploreStore) -> None:
        self.store = store

    def build(self, subject: Optional[str] = None) -> CourseGraph:
        validation = KnowledgeEngine(self.store).validate_graph(subject)
        points = self.store.list_knowledge_points(subject)
        point_ids = {item["knowledge_id"] for item in points}
        raw_graph = self.store.get_knowledge_graph(subject)
        effective: Dict[str, List[str]] = {point_id: [] for point_id in point_ids}
        dependencies: List[Dict[str, Any]] = []

        def add(
            source: str,
            target: str,
            relation: str,
            origin: str,
            review_status: str,
        ) -> None:
            if target not in point_ids or source not in point_ids:
                return
            if source not in effective[target]:
                effective[target].append(source)
            dependencies.append({
                "source_knowledge_id": source,
                "target_knowledge_id": target,
                "relation": relation,
                "origin": origin,
                "review_status": review_status,
            })

        # Legacy JSON is retained as an input source but sorted after reviewed
        # edges so its origin is always visible and deterministic.
        for item in points:
            target = item["knowledge_id"]
            for source in sorted(set(item.get("prerequisites") or [])):
                add(source, target, "depends_on", "legacy_json", "legacy")
        for edge in raw_graph["edges"]:
            relation = str(edge.get("relation") or "")
            if relation not in PREREQUISITE_RELATIONS:
                continue
            add(
                str(edge["source_knowledge_id"]),
                str(edge["target_knowledge_id"]),
                relation,
                "knowledge_edges",
                str(edge.get("review_status") or "unreviewed"),
            )
        for values in effective.values():
            values.sort()
        enriched_points = []
        for item in points:
            point = dict(item)
            point["prerequisites"] = list(effective[item["knowledge_id"]])
            enriched_points.append(point)
        return CourseGraph(
            subject=subject,
            points=enriched_points,
            effective_prerequisites=effective,
            dependencies=dependencies,
            validation=validation,
        )
