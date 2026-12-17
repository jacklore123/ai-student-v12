"""Full-course, evidence-aware diagnosis for Typlore V11.2."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional

from ai_student.knowledge.curriculum import CourseGraphService
from ai_student.services.state_engine import StateEngine
from ai_student.student.state import UnifiedStudentState
from ai_student.storage.database import TyploreStore


DIAGNOSIS_VERSION = "typlore-diagnosis/2"
ACCEPTED_OUTCOMES = {
    "correct": 1.0,
    "partial": 0.5,
    "incorrect": 0.0,
}


class DiagnosisEngine:
    def __init__(
        self,
        store: TyploreStore,
        *,
        minimum_evidence: int = 2,
        minimum_confidence: float = 0.50,
    ) -> None:
        self.store = store
        self.state_reader = StateEngine(store)
        self.minimum_evidence = max(1, int(minimum_evidence))
        self.minimum_confidence = max(0.0, min(1.0, float(minimum_confidence)))

    def diagnose(
        self,
        student_id: str,
        mastery_threshold: float = 0.80,
        persist: bool = False,
        prerequisite_threshold: float = 0.55,
        course_subject: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Diagnose every course point without changing student state."""

        current = self.store.get_current_state(student_id)
        try:
            state = (
                UnifiedStudentState.from_dict(current.state)
                if current is not None and current.state
                else self.state_reader.build_state(student_id)
            )
        except (TypeError, ValueError):
            state = self.state_reader.build_state(student_id)
        graph = CourseGraphService(self.store).build(course_subject)
        points = graph.point_map()
        assessments = self.store.query_assessments(student_id)
        evidence_by_knowledge: Dict[str, List[str]] = defaultdict(list)
        evidence_refs: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        errors_by_knowledge: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        scores_by_knowledge: Dict[str, List[float]] = defaultdict(list)
        origins_by_knowledge: Dict[str, List[str]] = defaultdict(list)
        for item in assessments:
            if not item.knowledge_id:
                continue
            evidence_by_knowledge[item.knowledge_id].append(item.assessment_id)
            origins_by_knowledge[item.knowledge_id].append(item.data_origin)
            evidence_refs[item.knowledge_id].append({
                "assessment_id": item.assessment_id,
                "event_id": item.event_id,
                "outcome": item.outcome,
                "data_origin": item.data_origin,
                "timestamp": item.timestamp,
            })
            if item.outcome in ACCEPTED_OUTCOMES:
                scores_by_knowledge[item.knowledge_id].append(
                    ACCEPTED_OUTCOMES[item.outcome]
                )
            if item.outcome in ("incorrect", "partial"):
                evidence = item.evidence if isinstance(item.evidence, dict) else {}
                errors_by_knowledge[item.knowledge_id].append({
                    "assessment_id": item.assessment_id,
                    "outcome": item.outcome,
                    "error_type": evidence.get("error_type", "unspecified"),
                    "data_origin": item.data_origin,
                })

        def evidence_confidence(knowledge_id: str) -> float:
            count = len(evidence_by_knowledge[knowledge_id])
            if count == 0:
                return 0.0
            origins = origins_by_knowledge[knowledge_id]
            real_ratio = sum(1 for item in origins if item == "real") / count
            return min(0.95, 0.35 + 0.10 * min(count, 5) + 0.05 * real_ratio)

        preliminary: Dict[str, Dict[str, Any]] = {}
        for knowledge_id in sorted(points):
            point = points[knowledge_id]
            item = state.knowledge_state.get(knowledge_id)
            evidence_count = len(evidence_by_knowledge[knowledge_id])
            if item is None and evidence_count == 0:
                status = "not_started"
                estimate = None
                confidence = 0.0
                source = "inferred"
                updated_at = None
            else:
                scores = scores_by_knowledge[knowledge_id]
                estimate = (
                    float(item.mastery)
                    if item is not None
                    else sum(scores) / len(scores)
                    if scores
                    else None
                )
                confidence = max(
                    float(item.confidence) if item is not None else 0.0,
                    evidence_confidence(knowledge_id),
                )
                source = item.source if item is not None else "inferred"
                updated_at = item.timestamp if item is not None else None
                if (
                    evidence_count < self.minimum_evidence
                    or confidence < self.minimum_confidence
                    or estimate is None
                ):
                    status = "insufficient_evidence"
                elif estimate < mastery_threshold:
                    status = "below_target"
                else:
                    status = "meets_target"
            preliminary[knowledge_id] = {
                "status": status,
                "mastery": round(float(estimate), 6) if estimate is not None else None,
                "confidence": round(float(confidence), 6),
                "source": source,
                "updated_at": updated_at,
            }

        diagnoses: List[Dict[str, Any]] = []
        for knowledge_id in sorted(points):
            point = points[knowledge_id]
            item = state.knowledge_state.get(knowledge_id)
            name = str(point.get("name") or (item.name if item else knowledge_id))
            base = preliminary[knowledge_id]
            status = base["status"]
            evidence_count = len(evidence_by_knowledge[knowledge_id])
            deficits: List[str] = []
            prerequisite_status: List[Dict[str, str]] = []
            if status == "below_target":
                mastery = float(base["mastery"] or 0.0)
                understanding = float(item.understanding) if item is not None else mastery
                application = float(item.application) if item is not None else mastery
                transfer = float(item.transfer) if item is not None else mastery
                if understanding < 0.55:
                    deficits.append("concept_understanding_gap")
                if application < 0.55:
                    deficits.append(
                        "formula_application_gap"
                        if any(word in name for word in ("公式", "关系"))
                        else "application_gap"
                    )
                if transfer < 0.50:
                    deficits.append("transfer_gap")
                if (
                    any(word in name for word in ("图像", "v-t"))
                    and (application < 0.65 or transfer < 0.55)
                ):
                    deficits.append("graph_analysis_gap")
                if item is not None and item.forgetting_level >= 0.30:
                    deficits.append("review_due")
            elif status == "insufficient_evidence":
                deficits.append("insufficient_evidence")
            elif status == "not_started":
                deficits.append("not_started")

            for prerequisite in graph.effective_prerequisites.get(knowledge_id, []):
                prerequisite_base = preliminary.get(prerequisite)
                prerequisite_state = (
                    prerequisite_base["status"]
                    if prerequisite_base is not None
                    else "not_started"
                )
                if prerequisite_state in ("not_started", "insufficient_evidence"):
                    relation = "prerequisite_unknown"
                elif prerequisite_state == "below_target" or (
                    prerequisite_base is not None
                    and prerequisite_base["mastery"] is not None
                    and prerequisite_base["mastery"] < prerequisite_threshold
                ):
                    relation = "prerequisite_gap"
                else:
                    relation = "met"
                prerequisite_status.append({
                    "knowledge_id": prerequisite,
                    "status": relation,
                })
                if relation == "prerequisite_gap" and status == "below_target":
                    deficits.append("prerequisite_gap:" + prerequisite)

            diagnoses.append({
                "knowledge_id": knowledge_id,
                "name": name,
                "status": status,
                "mastery": base["mastery"],
                "understanding": (
                    item.understanding if item is not None else None
                ),
                "application": item.application if item is not None else None,
                "transfer": item.transfer if item is not None else None,
                "confidence": base["confidence"],
                "confidence_meaning": "系统对该状态估计的置信度，不是掌握度",
                "evidence_status": (
                    "evidence_backed" if evidence_count else "no_assessment_evidence"
                ),
                "source": base["source"],
                "updated_at": base["updated_at"],
                "evidence_ids": evidence_by_knowledge[knowledge_id],
                "evidence_refs": evidence_refs[knowledge_id],
                "evidence_count": evidence_count,
                "errors": errors_by_knowledge[knowledge_id],
                "prerequisite_status": prerequisite_status,
                "deficits": deficits,
                "data_origin": "inferred",
            })

        coverage = {
            "total": len(points),
            "not_started": sum(
                1 for item in preliminary.values() if item["status"] == "not_started"
            ),
            "insufficient_evidence": sum(
                1
                for item in preliminary.values()
                if item["status"] == "insufficient_evidence"
            ),
            "below_target": sum(
                1 for item in preliminary.values() if item["status"] == "below_target"
            ),
            "meets_target": sum(
                1 for item in preliminary.values() if item["status"] == "meets_target"
            ),
        }
        data_origins = sorted({
            evidence["data_origin"]
            for refs in evidence_refs.values()
            for evidence in refs
        })
        all_evidence_ids = sorted({
            evidence_id
            for ids in evidence_by_knowledge.values()
            for evidence_id in ids
        })
        confidence = (
            sum(item["confidence"] for item in diagnoses) / len(diagnoses)
            if diagnoses else 0.0
        )
        result = {
            "student_id": student_id,
            "course_subject": course_subject,
            "generated_from_state_at": state.updated_at,
            "generated_at": self.state_reader.now_factory(),
            "data_origins": data_origins,
            "coverage": coverage,
            "diagnoses": diagnoses,
            "algorithm_version": DIAGNOSIS_VERSION,
            "policy": {
                "minimum_evidence": self.minimum_evidence,
                "minimum_confidence": self.minimum_confidence,
                "mastery_threshold": mastery_threshold,
                "prerequisite_threshold": prerequisite_threshold,
            },
            "confidence": round(confidence, 6),
            "confidence_meaning": "系统对诊断估计的置信度，不是学生掌握度",
            "evidence_ids": all_evidence_ids,
            "data_origin": "inferred",
            "state_changed_by_diagnosis": False,
            "diagnosis_id": None,
            "note": "诊断是基于当前规则与证据的推断，不代表真实心理测量。",
        }
        if persist:
            result["diagnosis_id"] = self.store.save_diagnosis_record(
                student_id=student_id,
                algorithm_version=result["algorithm_version"],
                data_origin="inferred",
                confidence=confidence,
                evidence_ids=all_evidence_ids,
                diagnoses=diagnoses,
                generated_at=result["generated_at"],
            )
        return result

    def history(self, student_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        return self.store.list_diagnosis_records(student_id, limit=limit)
