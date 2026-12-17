"""Evidence-bound error classification for deterministic grading."""

from __future__ import annotations

from typing import Any, Optional

from .models import Question


ERROR_TYPES = {
    "concept",
    "formula",
    "calculation",
    "graph",
    "prerequisite",
    "unspecified",
}


def normalize_error_type(value: Any) -> Optional[str]:
    text = str(value or "").strip().lower()
    if not text:
        return None
    if (
        "concept" in text
        or "misconception" in text
        or text == "velocity_acceleration_confusion"
    ):
        return "concept"
    if "formula" in text or "equation" in text:
        return "formula"
    if "calc" in text or "arithmetic" in text or "unit" in text:
        return "calculation"
    if "graph" in text or "image" in text or "plot" in text:
        return "graph"
    if "prerequisite" in text:
        return "prerequisite"
    return "unspecified"


def classify_error(
    question: Question,
    response: Any,
    normalized_score: float,
) -> Optional[str]:
    """Classify a wrong answer only from the question rubric/evidence."""

    if normalized_score >= 1.0:
        return None
    normalized = str(response if response is not None else "").strip()
    if not normalized:
        return None
    distractor_errors = question.rubric.get("distractor_errors") or {}
    if isinstance(distractor_errors, dict) and normalized in distractor_errors:
        return normalize_error_type(distractor_errors[normalized])
    error_rules = question.rubric.get("error_rules") or []
    if isinstance(error_rules, list):
        for rule in error_rules:
            if not isinstance(rule, dict):
                continue
            if str(rule.get("answer") or "").strip() == normalized:
                return normalize_error_type(rule.get("error_type"))
    if question.question_type == "numeric" and normalized_score < 1.0:
        return normalize_error_type(
            question.rubric.get("numeric_mismatch_error_type")
            or question.rubric.get("error_type")
            or "calculation"
        )
    return normalize_error_type(question.rubric.get("default_error_type")) or "unspecified"
