"""Strict public/private contracts separating solving from evaluation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional
from uuid import uuid4

from ai_student.trajectory.events import utc_now


@dataclass(frozen=True)
class PublicQuestion:
    """Everything a student solver is allowed to see."""

    question_id: str
    knowledge_id: str
    purpose: str
    question_type: str
    prompt: str
    options: List[str]
    difficulty: float
    reasoning_key: str
    public_context: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "question_id": self.question_id,
            "knowledge_id": self.knowledge_id,
            "purpose": self.purpose,
            "question_type": self.question_type,
            "prompt": self.prompt,
            "options": list(self.options),
            "difficulty": self.difficulty,
            "reasoning_key": self.reasoning_key,
            "public_context": dict(self.public_context),
        }

    @classmethod
    def from_dict(cls, value: Dict[str, Any]) -> "PublicQuestion":
        forbidden = {"expected_answer", "answer", "rubric", "distractor_errors"}
        leaked = sorted(forbidden.intersection(value))
        if leaked:
            raise ValueError(
                "private evaluation fields leaked into PublicQuestion: "
                + ", ".join(leaked)
            )
        return cls(
            question_id=str(value["question_id"]),
            knowledge_id=str(value["knowledge_id"]),
            purpose=str(value.get("purpose") or "practice"),
            question_type=str(value.get("question_type") or "single_choice"),
            prompt=str(value.get("prompt") or ""),
            options=list(value.get("options") or []),
            difficulty=float(value.get("difficulty", 0.5)),
            reasoning_key=str(value.get("reasoning_key") or ""),
            public_context=dict(value.get("public_context") or {}),
        )


@dataclass(frozen=True)
class EvaluationSpec:
    """Private grading specification available only to the evaluator."""

    public: PublicQuestion
    material_id: str
    expected_answer: Any
    rubric: Dict[str, Any]
    source_id: Optional[str] = None
    page: Optional[int] = None
    locator: str = ""


@dataclass(frozen=True)
class StudentAnswerDraft:
    submission_id: str
    question_id: str
    student_id: str
    answer_text: str
    explanation: str
    derivation_steps: List[str]
    strategy: str
    confidence: float
    data_origin: str = "simulated"
    generation_source: str = "program_simulated"
    model_version: Optional[str] = None
    model_provider: Optional[str] = None
    prompt_hash: Optional[str] = None
    submitted_at: str = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Dict[str, Any]) -> "StudentAnswerDraft":
        return cls(
            submission_id=str(value["submission_id"]),
            question_id=str(value["question_id"]),
            student_id=str(value["student_id"]),
            answer_text=str(value.get("answer_text") or ""),
            explanation=str(value.get("explanation") or ""),
            derivation_steps=list(value.get("derivation_steps") or []),
            strategy=str(value.get("strategy") or ""),
            confidence=float(value.get("confidence", 0.0)),
            data_origin=str(value.get("data_origin") or "simulated"),
            generation_source=str(
                value.get("generation_source") or "program_simulated"
            ),
            model_version=value.get("model_version"),
            model_provider=value.get("model_provider"),
            prompt_hash=value.get("prompt_hash"),
            submitted_at=str(value.get("submitted_at") or utc_now()),
        )

    @classmethod
    def new(
        cls,
        student_id: str,
        question_id: str,
        answer_text: str,
        explanation: str,
        derivation_steps: List[str],
        strategy: str,
        confidence: float,
    ) -> "StudentAnswerDraft":
        return cls(
            submission_id=uuid4().hex,
            question_id=question_id,
            student_id=student_id,
            answer_text=answer_text,
            explanation=explanation,
            derivation_steps=list(derivation_steps),
            strategy=strategy,
            confidence=confidence,
        )
