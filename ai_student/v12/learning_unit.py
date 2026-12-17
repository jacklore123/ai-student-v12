"""Acceleration LearningUnit with explicit synthetic_demo provenance."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List


UNIT_SCHEMA_VERSION = "typlore.learning_unit/1"


@dataclass(frozen=True)
class LearningUnit:
    unit_id: str
    subject: str
    chapter: str
    knowledge_point: str
    textbook_content: str
    concept_definition: str
    formula: str
    formula_conditions: List[str]
    formula_derivation: List[str]
    positive_examples: List[str]
    counter_examples: List[str]
    common_errors: List[Dict[str, str]]
    practice_questions: List[str]
    assessment_questions: List[str]
    transfer_questions: List[str]
    delayed_questions: List[str]
    source_reference: Dict[str, Any]
    provenance: Dict[str, str]
    schema_version: str = UNIT_SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def acceleration_learning_unit() -> LearningUnit:
    """Return a transparent demo unit; no fake textbook page is claimed."""

    return LearningUnit(
        unit_id="PHY-UNIFORM-ACCEL-K2",
        subject="物理",
        chapter="匀变速直线运动",
        knowledge_point="加速度",
        textbook_content=(
            "速度变化量与发生这一变化所用时间的比值表示速度变化的快慢。"
            "该比值在物理学中称为加速度。本段是 synthetic_demo 内容，不是教材原文。"
        ),
        concept_definition=(
            "加速度是速度对时间的变化率，描述速度变化快慢和方向；"
            "它不由速度大小或位移大小单独决定。"
        ),
        formula="a = Δv / Δt",
        formula_conditions=[
            "Δt 不为零",
            "Δv 是末速度减初速度，必须包含方向",
            "平均加速度与瞬时加速度需区分",
        ],
        formula_derivation=[
            "取初速度 v0 与末速度 v",
            "速度变化量为 Δv = v - v0",
            "除以所用时间 Δt 得平均加速度 a = Δv/Δt",
        ],
        positive_examples=[
            "2 s 内速度由 4 m/s 增到 10 m/s，加速度为 3 m/s²",
            "速度变化越快，相同方向的加速度越大",
        ],
        counter_examples=[
            "速度很大但保持不变时，加速度为零",
            "位移很大不代表加速度一定大",
        ],
        common_errors=[
            {"error_type": "velocity_acceleration_confusion", "description": "把速度大小等同于加速度"},
            {"error_type": "sign_error", "description": "忽略速度变化方向"},
            {"error_type": "unit_error", "description": "加速度单位写成 m/s"},
        ],
        practice_questions=["V12-K2-TRAIN"],
        assessment_questions=["V12-K2-IND-PRE", "V12-K2-IND-POST"],
        transfer_questions=["V12-K2-TRANSFER"],
        delayed_questions=["V12-K2-DELAYED"],
        source_reference={
            "kind": "synthetic_demo",
            "locator": "V12/learning_units/acceleration/synthetic_demo",
            "textbook_page": None,
            "note": "未伪造真实教材页码；用户提供教材后可替换为 real 来源。",
        },
        provenance={
            "textbook_content": "synthetic_demo",
            "knowledge_structure": "rule_inferred",
            "learning_material": "synthetic_demo",
            "questions": "human_fixture_simulated",
        },
    )
