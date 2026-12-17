"""Offline simulated student solver that never receives grading secrets."""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from .contracts import PublicQuestion, StudentAnswerDraft


NUMBER_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)")


def _numbers(text: str) -> List[float]:
    return [float(item) for item in NUMBER_RE.findall(text)]


def _capture(text: str, patterns: Tuple[str, ...]) -> Optional[float]:
    for pattern in patterns:
        match = re.search(
            pattern + r"[^\d+\-]{0,8}([-+]?(?:\d+(?:\.\d*)?|\.\d+))",
            text,
            flags=re.IGNORECASE,
        )
        if match:
            return float(match.group(1))
    return None


def _label(option: str) -> str:
    match = re.match(r"\s*([A-Za-z])[\.、:：)]", option)
    return match.group(1).upper() if match else option.strip()


def _numeric_option(options: List[str], value: float) -> Tuple[str, str]:
    for option in options:
        numbers = _numbers(option)
        if numbers and abs(numbers[-1] - value) < 1e-6:
            return _label(option), option
    raise LookupError("student solver could not find its computed value in options")


class SimulatedStudentSolver:
    """A deterministic simulated student reasoning process.

    Input is only ``PublicQuestion``. There is intentionally no QuestionBank,
    expected answer, rubric, or evaluator dependency in this module.
    """

    POLICIES = {
        "accurate",
        "concept_misconception",
        "formula_misconception",
    }

    def solve(
        self,
        public_question: PublicQuestion,
        *,
        student_id: str,
        strategy: str = "accurate",
        seed: int = 0,
    ) -> StudentAnswerDraft:
        if strategy not in self.POLICIES:
            raise ValueError("unsupported simulated student strategy: " + strategy)
        if strategy == "concept_misconception":
            label, option, explanation, steps = self._misconception(
                public_question,
                preferred=("速度越大", "加速度就是速度", "位移越大"),
                strategy=strategy,
            )
        elif strategy == "formula_misconception":
            label, option, explanation, steps = self._misconception(
                public_question,
                preferred=("x=vt", "x = v0t", "v = at²", "不必检查单位"),
                strategy=strategy,
            )
        else:
            label, option, explanation, steps = self._accurate(public_question)
        return StudentAnswerDraft.new(
            student_id=student_id,
            question_id=public_question.question_id,
            answer_text=label,
            explanation=f"依据“{option}”作答。{explanation}",
            derivation_steps=steps,
            strategy=strategy,
            confidence=0.82 if strategy == "accurate" else 0.48,
        )

    def _misconception(
        self,
        question: PublicQuestion,
        *,
        preferred: Tuple[str, ...],
        strategy: str,
    ) -> Tuple[str, str, str, List[str]]:
        for option in question.options:
            if any(phrase.casefold() in option.casefold() for phrase in preferred):
                return (
                    _label(option),
                    option,
                    "这是模拟学生当前持有的错误观念，尚未使用独立评分结果。",
                    [
                        "读取公开题干和全部可见选项",
                        "按照自身错误观念筛选最符合的选项",
                        "提交答案与解释，等待独立评估",
                    ],
                )
        # Formula misconception uses the first option only when its own belief
        # phrase does not occur. This is still generated before evaluation.
        option = question.options[0]
        return (
            _label(option),
            option,
            "未能形成正确关系式，按第一直觉选择。",
            ["读取公开题干", "按直觉选择", "提交等待独立评估"],
        )

    def _accurate(
        self, question: PublicQuestion
    ) -> Tuple[str, str, str, List[str]]:
        key = question.reasoning_key
        if key == "acceleration_concept":
            phrases = (
                "速度变化越快",
                "每秒速度约增加",
                "速度变化率",
                "速度变化的快慢",
                "加速度",
            )
            option = self._first_option(question.options, phrases)
            return (
                _label(option),
                option,
                "加速度表示速度变化快慢，是速度对时间的变化率。",
                [
                    "识别题干讨论的是速度变化的快慢",
                    "区分速度、位移与速度变化率",
                    "选择描述速度变化率的选项",
                ],
            )
        if key == "vt_relation":
            option = self._first_option(
                question.options, ("v = v0 + at", "v=v0+at")
            )
            return (
                _label(option),
                option,
                "匀变速直线运动的速度随时间线性变化。",
                ["写出速度定义与加速度关系", "移项得到 v=v0+at", "选择该关系式"],
            )
        if key == "vt_numeric":
            v0 = _capture(question.prompt, (r"初速度", r"v\s*0"))
            acceleration = _capture(question.prompt, (r"加速度", r"斜率", r"a\s*="))
            time = _capture(question.prompt, (r"t\s*=", r"经", r"运动", r"持续"))
            numbers = _numbers(question.prompt)
            if v0 is None or acceleration is None or time is None:
                if len(numbers) < 3:
                    raise ValueError("v-t numeric question needs v0, a and t")
                v0, acceleration, time = numbers[:3]
            if len(numbers) < 3:
                raise ValueError("v-t numeric question needs v0, a and t")
            value = v0 + acceleration * time
            label, option = _numeric_option(question.options, value)
            return (
                label,
                option,
                f"由 v=v0+at 得 {v0}+{acceleration}×{time}={value:g}。",
                [
                    "从公开题干提取初速度、加速度和时间",
                    "代入 v=v0+at",
                    f"计算得到 {value:g} 并匹配可见选项",
                ],
            )
        if key == "displacement_time":
            option = self._first_option(question.options, ("½at²", "1/2at²"))
            return (
                _label(option),
                option,
                "匀变速位移由初速度项和加速度二次项共同决定。",
                ["写出位移公式", "保留 v0t 与 ½at² 两项", "选择对应表达式"],
            )
        if key == "displacement_numeric":
            numbers = _numbers(question.prompt)
            from_rest = "静止" in question.prompt
            acceleration = _capture(question.prompt, (r"加速度", r"a\s*="))
            time = _capture(question.prompt, (r"t\s*=", r"经", r"运动", r"持续"))
            if from_rest:
                if acceleration is None or time is None:
                    if len(numbers) < 2:
                        raise ValueError("displacement question needs a and t")
                    acceleration, time = numbers[:2]
                if len(numbers) < 2:
                    raise ValueError("displacement question needs a and t")
                initial = 0.0
            else:
                initial = _capture(question.prompt, (r"初速度", r"v\s*0"))
                if initial is None or acceleration is None or time is None:
                    if len(numbers) < 3:
                        raise ValueError("displacement question needs v0, a and t")
                    initial, acceleration, time = numbers[:3]
                if len(numbers) < 3:
                    raise ValueError("displacement question needs v0, a and t")
            value = initial * time + 0.5 * acceleration * time * time
            label, option = _numeric_option(question.options, value)
            return (
                label,
                option,
                f"代入 x=v0t+½at² 得 {value:g}。",
                [
                    "从公开题干辨认可用参数",
                    "代入 x=v0t+½at²",
                    f"计算位移 {value:g} 并匹配可见选项",
                ],
            )
        raise ValueError("student solver has no reasoning rule for " + key)

    @staticmethod
    def _first_option(options: List[str], phrases: Tuple[str, ...]) -> str:
        for phrase in phrases:
            for option in options:
                if phrase.casefold() in option.casefold():
                    return option
        raise LookupError("student could not derive an option from public prompt")
