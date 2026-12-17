"""Transparent V12 rule strategy driven by scored error and dimension evidence."""

from __future__ import annotations

from typing import Any, Dict
from uuid import uuid4

from .knowledge_profile import V12KnowledgeProfileService
from .memory import V12LearningMemoryService


ERROR_ACTION_MAP = {
    "concept_confusion": "explain",
    "velocity_acceleration_confusion": "explain",
    "formula_selection_error": "derive",
    "formula_condition_error": "derive",
    "sign_error": "example",
    "unit_error": "practice",
    "calculation_error": "practice",
    "incomplete_reasoning": "derive",
    "unknown": "diagnose",
}


class V12LearningStrategy:
    VERSION = "v12-rule-strategy/1"

    def __init__(
        self,
        profile_service: V12KnowledgeProfileService,
        memory_service: V12LearningMemoryService,
    ) -> None:
        self.profile_service = profile_service
        self.memory_service = memory_service

    def choose(
        self,
        student_id: str,
        unit_id: str,
        knowledge_point_id: str,
        *,
        persist: bool = True,
    ) -> Dict[str, Any]:
        memory = self.memory_service.error_memory(student_id, unit_id)
        latest_error = self.memory_service.latest_active_error(student_id, unit_id)
        profile = self.profile_service.get(student_id, unit_id)
        used_evidence = []
        if latest_error:
            action = ERROR_ACTION_MAP.get(
                latest_error["error_type"], "diagnose"
            )
            used_evidence.extend(latest_error.get("evidence_ids") or [])
            reason = (
                f"最近未纠正错误为 {latest_error['error_type']}，"
                f"累计出现 {latest_error['occurrences']} 次；"
                f"该错误证据建议使用 {action}。"
            )
            target_issue = latest_error["error_type"]
            verification_role = "independent_post"
        else:
            concept = profile["dimensions"]["concept_understanding"]
            transfer = profile["dimensions"]["transfer"]
            if concept["evidence_count"] == 0:
                action = "diagnose"
                reason = "加速度概念尚无答题证据，先用诊断题获得证据。"
                target_issue = "missing_evidence"
                verification_role = "independent_pre"
            elif concept["status"] == "stable" and transfer["status"] != "stable":
                action = "transfer"
                reason = "概念已有多次验证且保持稳定，下一步验证新情境迁移。"
                target_issue = "unverified_transfer"
                verification_role = "transfer"
                used_evidence.extend(
                    update["evidence_id"]
                    for update in concept.get("updates", [])[-3:]
                )
            elif concept["status"] in ("not_mastered", "touched_insufficient_evidence"):
                action = "practice"
                reason = "概念证据显示尚未稳定，安排针对性练习后重新测验。"
                target_issue = "concept_not_stable"
                verification_role = "practice"
            else:
                action = "review"
                reason = "已有初步掌握证据，安排间隔复习防止遗忘。"
                target_issue = "retention"
                verification_role = "independent_post"
        decision = {
            "strategy_id": uuid4().hex,
            "strategy_version": self.VERSION,
            "student_id": student_id,
            "unit_id": unit_id,
            "knowledge_point_id": knowledge_point_id,
            "action": action,
            "reason": reason,
            "used_evidence": list(dict.fromkeys(used_evidence)),
            "target_issue": target_issue,
            "expected_effect": (
                f"执行 {action} 后使用 {verification_role} 的新证据验证改进，"
                "不以学习动作次数直接增加掌握度。"
            ),
            "verification_role": verification_role,
            "error_history_checked": list(memory.get("errors", {}).keys()),
        }
        if persist:
            self.memory_service.record_strategy(student_id, unit_id, decision)
        return decision
