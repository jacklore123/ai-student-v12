"""Independent evaluator; this is the only V12 stage that reads rubrics."""

from __future__ import annotations

from typing import Any, Dict

from ai_student.assessment import DeterministicGrader, Question

from .bank import V12QuestionBank
from .contracts import StudentAnswerDraft
from .error_diagnosis import diagnose_answer


class IndependentEvaluator:
    def __init__(
        self,
        bank: V12QuestionBank,
        grader: DeterministicGrader | None = None,
    ) -> None:
        self._bank = bank
        self._grader = grader or DeterministicGrader()

    def evaluate(
        self,
        student_answer: StudentAnswerDraft,
    ) -> Dict[str, Any]:
        """Grade a frozen student answer after the student has submitted it."""

        spec = self._bank.get_evaluation_spec(student_answer.question_id)
        question = Question(
            question_id=spec.public.question_id,
            material_id=spec.material_id,
            knowledge_id=spec.public.knowledge_id,
            purpose=spec.public.purpose,
            question_type=spec.public.question_type,
            prompt=spec.public.prompt,
            options=list(spec.public.options),
            expected_answer=spec.expected_answer,
            rubric=dict(spec.rubric),
            difficulty=spec.public.difficulty,
            data_origin="simulated",
            review_status="approved",
            source_id=spec.source_id,
            page=spec.page,
            locator=spec.locator,
        )
        result = self._grader.grade(question, student_answer.answer_text)
        value = result.to_dict()
        diagnosis = diagnose_answer(
            response=student_answer.answer_text,
            expected_answer=spec.expected_answer,
            rubric=spec.rubric,
            grading_evidence=result.evidence,
            outcome=result.outcome,
        )
        value.update({
            "evaluation_method": "deterministic_rule",
            "evaluator_data_origin": "inferred",
            "submission_id": student_answer.submission_id,
            "student_answer_explanation": student_answer.explanation,
            "student_derivation_steps": list(student_answer.derivation_steps),
            "student_strategy": student_answer.strategy,
            "diagnostic_error_type": diagnosis["error_type"],
            "error_basis": diagnosis["basis"],
            "recommended_correction_action": diagnosis["recommended_action"],
        })
        return value
