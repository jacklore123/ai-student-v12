"""Select reviewed questions from the existing learning-materials table."""

from __future__ import annotations

import random
from typing import List, Optional

from ai_student.storage.database import TyploreStore

from .models import Question, QuestionUnavailableError


class QuestionProvider:
    def __init__(self, store: TyploreStore) -> None:
        self.store = store

    def find_questions(
        self,
        knowledge_id: str,
        purpose: str,
        *,
        question_type: Optional[str] = None,
    ) -> List[Question]:
        questions: List[Question] = []
        for row in self.store.list_learning_materials(knowledge_id):
            metadata = row.get("metadata") or {}
            if str(metadata.get("review_status") or "") != "approved":
                continue
            if str(metadata.get("purpose") or "practice") != purpose:
                continue
            if question_type and row["material_type"] != question_type:
                continue
            if not str(row.get("content") or "").strip():
                continue
            questions.append(Question(
                question_id=str(metadata.get("question_id") or row["material_id"]),
                material_id=row["material_id"],
                knowledge_id=row["knowledge_id"],
                purpose=purpose,
                question_type=str(metadata.get("question_type") or row["material_type"]),
                prompt=row["content"],
                options=list(metadata.get("options") or []),
                expected_answer=row["answer"],
                rubric=dict(row.get("rubric") or {}),
                difficulty=float(row["difficulty"]),
                data_origin=row["data_origin"],
                review_status="approved",
                source_id=row.get("source_id"),
                page=row.get("page"),
                locator=str(row.get("locator") or ""),
                metadata=metadata,
            ))
        return questions

    def select(
        self,
        knowledge_id: str,
        purpose: str = "practice",
        *,
        question_type: Optional[str] = None,
        seed: int = 0,
        exclude_question_ids: Optional[List[str]] = None,
    ) -> Question:
        excluded = set(exclude_question_ids or [])
        candidates = [
            item
            for item in self.find_questions(
                knowledge_id, purpose, question_type=question_type
            )
            if item.question_id not in excluded
        ]
        if not candidates:
            raise QuestionUnavailableError(
                f"no reviewed {purpose} question for knowledge point {knowledge_id}"
            )
        candidates.sort(key=lambda item: (item.difficulty, item.question_id))
        return random.Random(int(seed)).choice(candidates)
