"""Optional external-model student solver with a public-question-only prompt."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Callable, Dict, List, Optional

from ai_student.intelligence.contracts import parse_json_object
from ai_student.intelligence.mentor import (
    MentorConfig,
    MentorUnavailable,
    default_transport,
)
from ai_student.storage.database import TyploreStore

from .contracts import PublicQuestion, StudentAnswerDraft


ModelTransport = Callable[[MentorConfig, List[Dict[str, str]]], str]


class ModelStudentUnavailable(RuntimeError):
    pass


def config_from_store(store: TyploreStore) -> MentorConfig:
    """Reuse the model configuration entered in the existing settings page."""

    saved = store.get_setting("llm_provider", {})
    if not isinstance(saved, dict):
        saved = {}
    return MentorConfig(
        provider=str(saved.get("provider") or "remote"),
        base_url=str(saved.get("base_url") or ""),
        model=str(saved.get("model") or ""),
        api_key=str(saved.get("api_key") or ""),
        source="typlore-settings",
    )


class ModelBackedStudentSolver:
    """A model acting as the student; it never receives grading secrets."""

    SYSTEM_PROMPT = """你是 Typlore 的模拟学生。你正在独立完成一道公开题。
你只能看到题干、选项和题型，不知道评分标准。请用你当前模拟的解题能力作答。
不要声称访问过标准答案，不要输出隐藏字段，只输出一个 JSON 对象：
{
  "answer_text": "单选/判断题只填选项字母，如 A",
  "explanation": "简短解释你的选择",
  "derivation_steps": ["步骤1", "步骤2"],
  "confidence": 0.0到1.0之间
}
"""

    def __init__(
        self,
        config: MentorConfig,
        transport: Optional[ModelTransport] = None,
    ) -> None:
        self.config = config
        self.transport = transport or default_transport

    def build_messages(self, public_question: PublicQuestion) -> List[Dict[str, str]]:
        public_payload = public_question.to_dict()
        # This is deliberately the only dynamic payload. No question bank or
        # evaluation specification is accepted by this method.
        return [
            {"role": "system", "content": self.SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(public_payload, ensure_ascii=False),
            },
        ]

    def solve(
        self,
        public_question: PublicQuestion,
        *,
        student_id: str,
        strategy: str = "model",
        seed: int = 0,
    ) -> StudentAnswerDraft:
        try:
            self.config.validate()
        except (MentorUnavailable, ValueError) as exc:
            raise ModelStudentUnavailable(str(exc)) from exc
        messages = self.build_messages(public_question)
        prompt_hash = hashlib.sha256(
            json.dumps(messages, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        try:
            raw = self.transport(self.config, messages)
            parsed = parse_json_object(raw)
            answer_text = self._validated_option(
                public_question, str(parsed.get("answer_text") or "")
            )
            explanation = str(parsed.get("explanation") or "").strip()
            steps = [
                str(item).strip()
                for item in parsed.get("derivation_steps") or []
                if str(item).strip()
            ]
            if not explanation or not steps:
                raise ValueError("model answer needs explanation and derivation_steps")
            confidence = max(0.0, min(1.0, float(parsed.get("confidence", 0.5))))
        except (MentorUnavailable, ValueError, TypeError, KeyError) as exc:
            raise ModelStudentUnavailable(
                "model student output could not be validated: " + str(exc)[:200]
            ) from exc
        return StudentAnswerDraft(
            submission_id=uuid.uuid4().hex,
            question_id=public_question.question_id,
            student_id=student_id,
            answer_text=answer_text,
            explanation=explanation,
            derivation_steps=steps,
            strategy="model:" + self.config.provider,
            confidence=confidence,
            data_origin="simulated",
            generation_source="model_generated",
            model_version=self.config.model_version,
            model_provider=self.config.provider,
            prompt_hash=prompt_hash,
        )

    @staticmethod
    def _validated_option(
        public_question: PublicQuestion, raw_answer: str
    ) -> str:
        text = raw_answer.strip()
        if public_question.question_type not in ("single_choice", "true_false"):
            if not text:
                raise ValueError("answer_text is empty")
            return text
        visible_labels = {
            option.strip()[0].upper()
            for option in public_question.options
            if option.strip() and option.strip()[0].isalpha()
        }
        answer = text[0].upper()
        if answer not in visible_labels:
            raise ValueError("answer is not one of the public option labels")
        return answer
