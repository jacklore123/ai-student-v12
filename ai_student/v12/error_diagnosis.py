"""Detailed acceleration error diagnosis derived from answer evidence."""

from __future__ import annotations

from typing import Any, Dict, Optional


ERROR_TYPES = {
    "concept_confusion",
    "velocity_acceleration_confusion",
    "formula_selection_error",
    "formula_condition_error",
    "sign_error",
    "unit_error",
    "calculation_error",
    "incomplete_reasoning",
    "unknown",
}

RECOMMENDED_ACTIONS = {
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


def normalize_detailed_error(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return "unknown"
    aliases = {
        "concept": "concept_confusion",
        "formula": "formula_selection_error",
        "calculation": "calculation_error",
        "velocity_acceleration": "velocity_acceleration_confusion",
    }
    return text if text in ERROR_TYPES else aliases.get(text, "unknown")


def diagnose_answer(
    *,
    response: Any,
    expected_answer: Any,
    rubric: Dict[str, Any],
    grading_evidence: Dict[str, Any],
    outcome: str,
) -> Dict[str, Any]:
    """Return detailed error type plus answer-based basis."""

    if outcome == "correct":
        return {
            "error_type": None,
            "basis": "independent_evaluator_marked_correct",
            "recommended_action": None,
        }
    answer = str(response if response is not None else "").strip()
    if outcome == "unanswered" or not answer:
        error_type = "unknown"
        basis = "empty_answer_no_error_claim"
    else:
        distractors = rubric.get("distractor_errors") or {}
        mapped = distractors.get(answer) if isinstance(distractors, dict) else None
        if mapped:
            error_type = normalize_detailed_error(mapped)
            basis = "answer_matched_rubric_error_rule"
        else:
            rule = str(grading_evidence.get("rule") or "")
            numeric_rule = rubric.get("numeric_mismatch_error_type")
            if rule == "unit_mismatch":
                error_type = "unit_error"
                basis = "grader_detected_unit_mismatch"
            elif rule == "numeric_mismatch":
                error_type = normalize_detailed_error(numeric_rule or "calculation_error")
                basis = "grader_detected_numeric_mismatch"
            elif rule in ("numeric_parse_failed", "set_mismatch", "text_mismatch"):
                error_type = "incomplete_reasoning"
                basis = "grader_rule_" + rule
            elif str(rubric.get("default_error_type") or ""):
                error_type = normalize_detailed_error(rubric["default_error_type"])
                basis = "rubric_default_error_type"
            else:
                error_type = "unknown"
                basis = "insufficient_evidence_for_specific_error"
    return {
        "error_type": error_type,
        "basis": basis,
        "recommended_action": RECOMMENDED_ACTIONS.get(error_type, "diagnose"),
    }
