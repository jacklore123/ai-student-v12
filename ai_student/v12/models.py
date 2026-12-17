"""Versioned V12 contracts required by the autonomous-learning task."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from ai_student.trajectory.events import utc_now


SCHEMA_VERSION = "typlore.v12/1"


@dataclass(frozen=True)
class Question:
    question_id: str
    knowledge_point_id: str
    question_type: str
    difficulty: float
    question_content: str
    expected_answer: Any
    grading_rubric: Dict[str, Any]
    source_reference: Dict[str, Any]
    question_version: str = "1.0"
    schema_version: str = SCHEMA_VERSION


@dataclass(frozen=True)
class StudentResponse:
    response_id: str
    question_id: str
    student_id: str
    student_answer: Any
    answer_time: str = field(default_factory=utc_now)
    reasoning_process: Optional[str] = None
    derivation_steps: List[str] = field(default_factory=list)
    response_source: str = "simulated"
    schema_version: str = SCHEMA_VERSION


@dataclass(frozen=True)
class GradingResult:
    grading_id: str
    response_id: str
    question_id: str
    score: float
    max_score: float
    outcome: str
    error_type: Optional[str]
    evidence: Dict[str, Any]
    uncertainty: float
    grader_version: str
    schema_version: str = SCHEMA_VERSION


@dataclass(frozen=True)
class LearningEvidence:
    evidence_id: str
    student_id: str
    question_id: str
    response_id: str
    grading_id: str
    knowledge_point_id: str
    dimensions: Dict[str, float]
    data_origin: str
    timestamp: str
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
