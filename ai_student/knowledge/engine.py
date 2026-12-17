"""Source-grounded Knowledge Engine for V11."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional

from ai_student.importers.content_input import ContentIngestor
from ai_student.storage.database import TyploreStore


class KnowledgeGraphValidationError(ValueError):
    pass


class KnowledgeEngine:
    def __init__(self, store: TyploreStore) -> None:
        self.store = store

    def register_source(
        self,
        title: str,
        path: Optional[Path] = None,
        source_type: str = "textbook",
        edition: str = "MVP",
        source_version: str = "",
        data_origin: str = "real",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        path = Path(path).resolve() if path else None
        if path and path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            file_path = str(path)
        else:
            digest = hashlib.sha256((title + "|" + edition).encode("utf-8")).hexdigest()
            file_path = ""
        return self.store.add_knowledge_source(
            title=title,
            source_type=source_type,
            content_sha256=digest,
            file_path=file_path,
            edition=edition,
            source_version=source_version,
            review_status="unreviewed",
            metadata=metadata,
            data_origin=data_origin,
        )

    def add_chapter(
        self,
        chapter_id: str,
        title: str,
        order_index: int,
        source_id: Optional[str] = None,
        learning_goals: Optional[List[str]] = None,
    ) -> None:
        self.store.add_knowledge_chapter(
            chapter_id, title, order_index, source_id, learning_goals
        )

    def add_knowledge_point(
        self,
        knowledge_id: str,
        subject: str,
        chapter: str,
        name: str,
        source_id: Optional[str] = None,
        chapter_id: Optional[str] = None,
        page_start: Optional[int] = None,
        page_end: Optional[int] = None,
        locator: str = "",
        quote: str = "",
        difficulty: float = 0.5,
        prerequisites: Optional[List[str]] = None,
        data_origin: str = "inferred",
        description: str = "",
    ) -> None:
        with self.store.atomic():
            self.store.upsert_knowledge_point(
                knowledge_id=knowledge_id,
                subject=subject,
                chapter=chapter,
                name=name,
                description=description,
                difficulty=difficulty,
                prerequisites=prerequisites or [],
                metadata={"grounded_in": source_id},
                data_origin=data_origin,
            )
            if source_id:
                self.store.add_knowledge_point_source(
                    knowledge_id=knowledge_id,
                    source_id=source_id,
                    chapter_id=chapter_id,
                    page_start=page_start,
                    page_end=page_end,
                    locator=locator,
                    quote=quote,
                    anchor_type="textbook" if page_start else "manual",
                    review_status="unreviewed",
                )
            # A point may arrive with prerequisite ids directly rather than
            # through add_edge(). Validate both representations before commit.
            self.validate_graph(subject)

    def add_edge(
        self,
        prerequisite_id: str,
        dependent_id: str,
        relation: str = "depends_on",
        rationale: str = "",
        data_origin: str = "inferred",
    ) -> None:
        if relation.strip() not in ("depends_on", "requires"):
            raise KnowledgeGraphValidationError(
                "unsupported dependency relation: " + relation
            )
        with self.store.atomic():
            self.store.add_knowledge_edge(
                prerequisite_id, dependent_id, relation, rationale,
                data_origin=data_origin,
            )
            # Reject missing prerequisites and cycles at the write boundary,
            # not only when a later screen happens to run validate_graph().
            self.validate_graph()

    def add_material(
        self,
        knowledge_id: str,
        material_type: str,
        title: str,
        content: str,
        source_id: Optional[str] = None,
        page: Optional[int] = None,
        locator: str = "",
        answer: str = "",
        rubric: Optional[Dict[str, Any]] = None,
        difficulty: float = 0.5,
        data_origin: str = "inferred",
        purpose: str = "practice",
        options: Optional[List[str]] = None,
        review_status: str = "unreviewed",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        identity = "\x1f".join((
            knowledge_id,
            material_type.strip(),
            title.strip(),
            source_id or "",
            str(page or ""),
            locator.strip(),
        ))
        material_id = "mat-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
        material_metadata = dict(metadata or {})
        material_metadata.update({
            "purpose": purpose,
            "options": list(options or []),
            "review_status": review_status,
        })
        return self.store.add_learning_material(
            knowledge_id, material_type, title, content, answer, rubric,
            difficulty, source_id, page, locator, data_origin,
            material_id=material_id,
            metadata=material_metadata,
        )

    def validate_graph(self, subject: Optional[str] = None) -> Dict[str, Any]:
        graph = self.store.get_knowledge_graph(subject)
        points = {item["knowledge_id"]: item for item in graph["points"]}
        prerequisites: Dict[str, List[str]] = {
            key: list(item.get("prerequisites") or []) for key, item in points.items()
        }
        for edge in graph["edges"]:
            if edge["relation"] in ("depends_on", "requires"):
                prerequisites.setdefault(edge["target_knowledge_id"], []).append(
                    edge["source_knowledge_id"]
                )
        prerequisites = {
            key: sorted(set(values)) for key, values in prerequisites.items()
        }
        errors = []
        for point_id, needed in prerequisites.items():
            for prerequisite in needed:
                if prerequisite not in points:
                    errors.append(f"{point_id} 缺少前置知识点 {prerequisite}")
        visiting, visited = set(), set()
        cycles = []

        def visit(node: str, path: List[str]) -> None:
            if node in visiting:
                start = path.index(node) if node in path else 0
                cycles.append(" → ".join(path[start:] + [node]))
                return
            if node in visited:
                return
            visiting.add(node)
            for parent in prerequisites.get(node, []):
                if parent in points:
                    visit(parent, path + [node])
            visiting.remove(node)
            visited.add(node)

        for node in points:
            visit(node, [])
        if errors:
            raise KnowledgeGraphValidationError("；".join(errors))
        if cycles:
            raise KnowledgeGraphValidationError("知识依赖图存在环：" + "；".join(cycles))
        return {
            "ok": True,
            "nodes": len(points),
            "edges": sum(len(values) for values in prerequisites.values()),
            "dependencies": prerequisites,
            "anchors": len(graph.get("anchors", [])),
            "materials": len(graph.get("materials", [])),
        }

    def ingest_material(
        self,
        path: Path,
        title: Optional[str] = None,
        data_origin: str = "real",
    ) -> Dict[str, Any]:
        document = ContentIngestor().inspect(Path(path))
        if document.kind == "unsupported":
            raise ValueError(document.warnings[0] if document.warnings else "不支持的内容")
        source_id = self.register_source(
            title=title or Path(path).name,
            path=Path(path),
            source_type=document.kind,
            data_origin=data_origin,
            metadata=document.to_dict(),
        )
        return {
            "source_id": source_id,
            "kind": document.kind,
            "ingestion_status": "source_registered_text_extracted",
            "segments": len(document.segments),
            "text_chars": len(document.text),
            "pending_modalities": document.pending_modalities,
            "warnings": document.warnings,
            "review_status": "unreviewed",
        }

    def build_uniform_acceleration_mvp(
        self, source_id: Optional[str] = None
    ) -> Dict[str, Any]:
        if source_id is None:
            source_id = self.register_source(
                "高中物理必修一·匀变速直线运动 MVP 模板",
                source_type="curriculum_template",
                data_origin="inferred",
                metadata={"note": "内置教学模板，不是已核验教材原文"},
            )
        with self.store.atomic():
            self.add_chapter(
                "CH-KINEMATICS", "匀变速直线运动", 0, source_id,
                learning_goals=["理解加速度", "应用运动学公式", "分析 v-t 图像", "解决迁移问题"],
            )
            points = [
                ("K1", "位移、速度和加速度的基本概念", 0.35, [], []),
                ("K2", "加速度的物理意义", 0.40, ["K1"], ["K1"]),
                ("K3", "速度与时间的关系", 0.50, ["K2"], ["K2"]),
                ("K4", "匀变速直线运动基本公式", 0.65, ["K3"], ["K3"]),
                ("K5", "v-t 图像分析", 0.65, ["K2", "K3"], ["K2", "K3"]),
                ("K6", "综合问题解决与知识迁移", 0.80, ["K4", "K5"], ["K4", "K5"]),
            ]
            for point_id, name, difficulty, prerequisites, _edges in points:
                self.add_knowledge_point(
                    point_id, "物理", "匀变速直线运动", name,
                    source_id=source_id, chapter_id="CH-KINEMATICS",
                    page_start=None, locator="MVP/" + point_id,
                    quote="内置教学模板，待教材审核", difficulty=difficulty,
                    prerequisites=prerequisites, data_origin="inferred",
                )
            for prerequisite, dependent in (
                ("K1", "K2"), ("K2", "K3"), ("K3", "K4"),
                ("K2", "K5"), ("K3", "K5"), ("K4", "K6"), ("K5", "K6"),
            ):
                self.add_edge(
                    prerequisite, dependent, "depends_on",
                    "教学模板前置关系", "inferred",
                )
            for point_id, name, difficulty, _pre, _edges in points:
                self.add_material(
                    point_id, "worked_example", name + "例题",
                    "待审核例题", source_id=source_id,
                    difficulty=difficulty, data_origin="inferred",
                )
                self.add_material(
                    point_id, "practice", name + "练习",
                    "待审核练习题", source_id=source_id,
                    difficulty=difficulty, data_origin="inferred",
                )
            validation = self.validate_graph("物理")
        return {"source_id": source_id, "validation": validation}
