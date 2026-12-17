"""Value objects for unattended task preparation and answer grading."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional
from uuid import uuid4

from ai_student.trajectory.events import utc_now


class QuestionUnavailableError(LookupError):
    pass


@dataclass(frozen=True)
class Question:
    question_id: str
    material_id: str
    knowledge_id: str
    purpose: str
    question_type: str
    prompt: str
    options: List[str]
    expected_answer: Any
    rubric: Dict[str, Any]
    difficulty: float
    data_origin: str
    review_status: str = "approved"
    source_id: Optional[str] = None
    page: Optional[int] = None
    locator: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        value = asdict(self)
        value["options"] = list(self.options)
        value["rubric"] = dict(self.rubric)
        value["metadata"] = dict(self.metadata)
        return value

    @classmethod
    def from_dict(cls, value: Dict[str, Any]) -> "Question":
        return cls(
            question_id=str(value["question_id"]),
            material_id=str(value["material_id"]),
            knowledge_id=str(value["knowledge_id"]),
            purpose=str(value.get("purpose") or "practice"),
            question_type=str(value.get("question_type") or "short"),
            prompt=str(value.get("prompt") or ""),
            options=list(value.get("options") or []),
            expected_answer=value.get("expected_answer"),
            rubric=dict(value.get("rubric") or {}),
            difficulty=float(value.get("difficulty", 0.5)),
            data_origin=str(value.get("data_origin") or "inferred"),
            review_status=str(value.get("review_status") or "unreviewed"),
            source_id=value.get("source_id"),
            page=value.get("page"),
            locator=str(value.get("locator") or ""),
            metadata=dict(value.get("metadata") or {}),
        )


@dataclass(frozen=True)
class AnswerSubmission:
    submission_id: str
    question_id: str
    student_id: str
    response: Any
    submitted_at: str = field(default_factory=utc_now)
    started_at: Optional[str] = None
    attempt_number: int = 1
    hints_used: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GradeResult:
    score: float
    max_score: float
    normalized_score: float
    outcome: str
    error_type: Optional[str]
    evidence: Dict[str, Any]
    confidence: float
    grader_version: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": self.score,
            "max_score": self.max_score,
            "normalized_score": self.normalized_score,
            "outcome": self.outcome,
            "error_type": self.error_type,
            "evidence": dict(self.evidence),
            "confidence": self.confidence,
            "grader_version": self.grader_version,
        }


@dataclass
class LearningTask:
    task_id: str
    student_id: str
    mode: str
    action: Dict[str, Any]
    question: Question
    status: str = "pending"
    created_at: str = field(default_factory=utc_now)
    submission_id: Optional[str] = None
    result: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "student_id": self.student_id,
            "mode": self.mode,
            "action": dict(self.action),
            "question": self.question.to_dict(),
            "status": self.status,
            "created_at": self.created_at,
            "submission_id": self.submission_id,
            "result": self.result,
        }

    @classmethod
    def new(
        cls,
        student_id: str,
        mode: str,
        action: Dict[str, Any],
        question: Question,
    ) -> "LearningTask":
        return cls(
            task_id=uuid4().hex,
            student_id=student_id,
            mode=mode,
            action=dict(action),
            question=question,
        )

    @classmethod
    def from_dict(cls, value: Dict[str, Any]) -> "LearningTask":
        return cls(
            task_id=str(value["task_id"]),
            student_id=str(value["student_id"]),
            mode=str(value["mode"]),
            action=dict(value["action"]),
            question=Question.from_dict(value["question"]),
            status=str(value.get("status") or "pending"),
            created_at=str(value.get("created_at") or utc_now()),
            submission_id=value.get("submission_id"),
            result=value.get("result"),
        )
