"""Deterministic, reproducible grading for V11.2 MVP question types."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from .errors import classify_error
from .models import GradeResult, Question


NUMBER_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")


def _text(value: Any) -> str:
    if isinstance(value, (list, tuple, set)):
        return ",".join(sorted(str(item).strip() for item in value))
    return str(value if value is not None else "").strip()


def _choice_set(value: Any) -> set[str]:
    if isinstance(value, (list, tuple, set)):
        items = [str(item).strip().upper() for item in value]
    else:
        items = re.split(r"[\s,，;；]+", _text(value).upper())
    return {item for item in items if item}


def _number_and_unit(value: Any) -> Tuple[Optional[float], str]:
    text = _text(value).replace("−", "-").replace("×", "x")
    match = NUMBER_RE.search(text)
    if match is None:
        return None, ""
    try:
        number = float(match.group(0))
    except ValueError:
        return None, ""
    unit = (text[:match.start()] + text[match.end():]).strip().lower()
    unit = re.sub(r"\s+", "", unit).replace("²", "^2").replace("³", "^3")
    return number, unit


class DeterministicGrader:
    VERSION = "typlore-deterministic-grader/1"

    def grade(self, question: Question, response: Any) -> GradeResult:
        max_score = float(question.rubric.get("max_score", 1.0))
        if max_score <= 0:
            raise ValueError("question max_score must be positive")
        answer_text = _text(response)
        if answer_text == "":
            return self._result(
                question,
                normalized=0.0,
                max_score=max_score,
                outcome="unanswered",
                error_type=None,
                evidence={"rule": "empty_answer", "response": answer_text},
                confidence=1.0,
            )

        kind = question.question_type.strip().lower()
        if kind in ("single_choice", "true_false"):
            expected = _text(question.expected_answer).upper()
            actual = answer_text.upper()
            normalized = 1.0 if actual == expected else 0.0
            rule = "exact_choice"
        elif kind == "multiple_choice":
            expected_set = _choice_set(question.expected_answer)
            actual_set = _choice_set(response)
            if actual_set == expected_set:
                normalized = 1.0
                rule = "exact_set"
            elif (
                bool(question.rubric.get("allow_partial", True))
                and actual_set
                and actual_set.issubset(expected_set)
            ):
                normalized = 0.5
                rule = "partial_subset"
            else:
                normalized = 0.0
                rule = "set_mismatch"
        elif kind == "numeric":
            normalized, rule, detail = self._grade_numeric(question, response)
        else:
            normalized, rule, detail = self._grade_keywords(question, answer_text)
        outcome = (
            "correct"
            if normalized >= 1.0
            else "partial"
            if 0.0 < normalized < 1.0
            else "incorrect"
        )
        error_type = classify_error(question, response, normalized)
        evidence: Dict[str, Any] = {
            "rule": rule,
            "response": answer_text,
            "expected_answer": question.expected_answer,
            "normalized_score": normalized,
        }
        if kind == "numeric":
            evidence.update(detail)
        return self._result(
            question,
            normalized=normalized,
            max_score=max_score,
            outcome=outcome,
            error_type=error_type,
            evidence=evidence,
            confidence=0.99 if kind != "short" else 0.85,
        )

    def _result(
        self,
        question: Question,
        *,
        normalized: float,
        max_score: float,
        outcome: str,
        error_type: Optional[str],
        evidence: Dict[str, Any],
        confidence: float,
    ) -> GradeResult:
        score = round(max(0.0, min(1.0, normalized)) * max_score, 6)
        return GradeResult(
            score=score,
            max_score=max_score,
            normalized_score=max(0.0, min(1.0, normalized)),
            outcome=outcome,
            error_type=error_type,
            evidence={
                "question_id": question.question_id,
                "material_id": question.material_id,
                "question_type": question.question_type,
                **evidence,
            },
            confidence=confidence,
            grader_version=self.VERSION,
        )

    def _grade_numeric(
        self, question: Question, response: Any
    ) -> Tuple[float, str, Dict[str, Any]]:
        actual, actual_unit = _number_and_unit(response)
        expected_raw = (
            (question.rubric.get("accepted_numbers") or [question.expected_answer])[0]
            if isinstance(question.rubric.get("accepted_numbers"), list)
            and question.rubric.get("accepted_numbers")
            else question.expected_answer
        )
        expected, expected_unit = _number_and_unit(expected_raw)
        if expected is None:
            raise ValueError("numeric question requires a numeric expected_answer")
        expected_unit = str(
            question.rubric.get("expected_unit") or expected_unit
        ).strip().lower().replace("²", "^2").replace("³", "^3")
        tolerance = float(question.rubric.get("tolerance", 1e-9))
        if actual is None:
            return 0.0, "numeric_parse_failed", {
                "expected_number": expected,
                "expected_unit": expected_unit,
                "parsed_number": None,
                "parsed_unit": actual_unit,
                "tolerance": tolerance,
            }
        unit_ok = not expected_unit or actual_unit == expected_unit
        number_ok = math.isclose(
            actual, expected, rel_tol=float(question.rubric.get("relative_tolerance", 0.0)),
            abs_tol=tolerance,
        )
        normalized = 1.0 if number_ok and unit_ok else 0.0
        rule = "numeric_and_unit" if normalized else (
            "unit_mismatch" if number_ok and not unit_ok else "numeric_mismatch"
        )
        return normalized, rule, {
            "expected_number": expected,
            "expected_unit": expected_unit,
            "parsed_number": actual,
            "parsed_unit": actual_unit,
            "tolerance": tolerance,
        }

    def _grade_keywords(
        self, question: Question, response: str
    ) -> Tuple[float, str, Dict[str, Any]]:
        expected = _text(question.expected_answer)
        if expected and response.casefold() == expected.casefold():
            return 1.0, "exact_text", {}
        keywords = [
            str(item).strip().casefold()
            for item in question.rubric.get("required_keywords") or []
            if str(item).strip()
        ]
        if not keywords:
            return 0.0, "text_mismatch", {}
        matched = [word for word in keywords if word in response.casefold()]
        normalized = len(matched) / len(keywords)
        if normalized >= float(question.rubric.get("pass_ratio", 1.0)):
            normalized = 1.0
        return normalized, "keyword_rubric", {
            "required_keywords": keywords,
            "matched_keywords": matched,
        }
