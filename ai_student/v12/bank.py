"""Three-knowledge-point physics bank with public/private separation."""

from __future__ import annotations

from typing import Any, Dict, List

from ai_student.knowledge import KnowledgeEngine
from ai_student.storage.database import TyploreStore

from .contracts import EvaluationSpec, PublicQuestion


CHAPTER_POINTS = {
    "K2": "加速度概念",
    "K3": "速度与时间关系",
    "K4": "位移与时间关系",
}


def _dimension_weights(knowledge_id: str, role: str) -> Dict[str, float]:
    if knowledge_id == "K2":
        base = {
            "concept_understanding": 1.0,
            "formula_understanding": 0.2,
            "reasoning": 0.5,
            "application": 0.35,
        }
    elif knowledge_id == "K3":
        base = {
            "concept_understanding": 0.35,
            "formula_understanding": 1.0,
            "calculation": 0.7,
            "reasoning": 0.6,
        }
    else:
        base = {
            "formula_understanding": 0.8,
            "calculation": 1.0,
            "application": 0.8,
            "reasoning": 0.6,
        }
    if role == "transfer":
        base["transfer"] = 1.0
        base["application"] = max(0.8, base.get("application", 0.0))
    if role == "delayed":
        base["retention"] = 1.0
        base["transfer"] = 0.5
    return base


def _mcq(
    question_id: str,
    knowledge_id: str,
    role: str,
    prompt: str,
    options: List[str],
    answer: str,
    distractors: Dict[str, str],
    reasoning_key: str,
    difficulty: float = 0.45,
) -> Dict[str, Any]:
    return {
        "question_id": question_id,
        "knowledge_id": knowledge_id,
        "role": role,
        "prompt": prompt,
        "options": options,
        "answer": answer,
        "distractors": distractors,
        "reasoning_key": reasoning_key,
        "difficulty": difficulty,
    }


BANK_QUESTIONS = [
    _mcq(
        "V12-K2-TRAIN",
        "K2",
        "training",
        "关于加速度的物理意义，下列说法正确的是？",
        [
            "A. 速度越大，加速度一定越大",
            "B. 速度变化越快，加速度越大",
            "C. 位移越大，加速度越大",
            "D. 加速度方向一定与速度方向相同",
        ],
        "B",
        {"A": "velocity_acceleration_confusion", "C": "concept_confusion", "D": "sign_error"},
        "acceleration_concept",
    ),
    _mcq(
        "V12-K2-IND-PRE",
        "K2",
        "independent_pre",
        "汽车在 2 s 内速度由 4 m/s 增大到 10 m/s。最能说明其加速度含义的是？",
        [
            "A. 汽车的速度一直很大",
            "B. 每秒速度约增加 3 m/s",
            "C. 汽车每秒前进 3 m",
            "D. 加速度方向与速度变化方向相反",
        ],
        "B",
        {"A": "velocity_acceleration_confusion", "C": "formula_selection_error", "D": "sign_error"},
        "acceleration_concept",
        0.50,
    ),
    _mcq(
        "V12-K2-IND-POST",
        "K2",
        "independent_post",
        "列车从静止开始加速，下列说法中正确表示加速度概念的是？",
        [
            "A. 列车速度越大，加速度必然越大",
            "B. 列车速度变化越快，加速度越大",
            "C. 列车位移越大，加速度必然越大",
            "D. 加速度只由物体速度决定",
        ],
        "B",
        {"A": "velocity_acceleration_confusion", "C": "concept_confusion", "D": "concept_confusion"},
        "acceleration_concept",
        0.48,
    ),
    _mcq(
        "V12-K2-TRANSFER",
        "K2",
        "transfer",
        "火箭点火后某一阶段，速度变化率逐渐增大。这个“速度变化率”描述的是？",
        [
            "A. 火箭的平均速度",
            "B. 火箭的加速度",
            "C. 火箭的位移",
            "D. 火箭运动的时间",
        ],
        "B",
        {"A": "concept_confusion", "C": "concept_confusion", "D": "concept_confusion"},
        "acceleration_concept",
        0.62,
    ),
    _mcq(
        "V12-K2-DELAYED",
        "K2",
        "delayed",
        "电梯启动后，在相同时间内速度变化得越来越快。下列判断正确的是？",
        [
            "A. 电梯速度越大，加速度一定越小",
            "B. 加速度描述速度变化的快慢",
            "C. 电梯位移越大，加速度一定为零",
            "D. 加速度方向一定与速度方向相反",
        ],
        "B",
        {"A": "velocity_acceleration_confusion", "C": "concept_confusion", "D": "sign_error"},
        "acceleration_concept",
        0.58,
    ),
    _mcq(
        "V12-K3-TRAIN",
        "K3",
        "training",
        "初速度为 v0、加速度为 a 的匀变速直线运动，速度随时间的关系是？",
        [
            "A. v = v0",
            "B. v = v0 + at",
            "C. v = v0 + x/t",
            "D. v = at²",
        ],
        "B",
        {"A": "formula", "C": "formula", "D": "formula"},
        "vt_relation",
    ),
    _mcq(
        "V12-K3-IND",
        "K3",
        "independent",
        "物体初速度 2 m/s、加速度 3 m/s²，经 4 s 后的速度是？",
        ["A. 5 m/s", "B. 12 m/s", "C. 14 m/s", "D. 20 m/s"],
        "C",
        {"A": "formula", "B": "calculation", "D": "calculation"},
        "vt_numeric",
        0.52,
    ),
    _mcq(
        "V12-K3-TRANSFER",
        "K3",
        "transfer",
        "无人机的 v-t 图是一条斜率 2 m/s² 的直线，初速度 1 m/s，t=3 s 时速度应为？",
        ["A. 5 m/s", "B. 6 m/s", "C. 7 m/s", "D. 9 m/s"],
        "C",
        {"A": "calculation", "B": "formula", "D": "calculation"},
        "vt_numeric",
        0.65,
    ),
    _mcq(
        "V12-K4-TRAIN",
        "K4",
        "training",
        "匀变速直线运动中，位移与时间的关系是？",
        [
            "A. x = v0t",
            "B. x = v0t + ½at²",
            "C. x = at",
            "D. x = v0 + at",
        ],
        "B",
        {"A": "formula", "C": "formula", "D": "formula"},
        "displacement_time",
    ),
    _mcq(
        "V12-K4-IND",
        "K4",
        "independent",
        "物体从静止开始以 2 m/s² 匀加速 3 s，位移是多少？",
        ["A. 3 m", "B. 6 m", "C. 9 m", "D. 18 m"],
        "C",
        {"A": "formula", "B": "calculation", "D": "calculation"},
        "displacement_numeric",
        0.55,
    ),
    _mcq(
        "V12-K4-TRANSFER",
        "K4",
        "transfer",
        "汽车初速度 4 m/s、加速度 2 m/s²，经 3 s 的位移是？",
        ["A. 15 m", "B. 18 m", "C. 21 m", "D. 30 m"],
        "C",
        {"A": "calculation", "B": "formula", "D": "calculation"},
        "displacement_numeric",
        0.68,
    ),
]


EXPLANATIONS = {
    "K2": "加速度是速度对时间的变化率，描述速度变化快慢，不直接由速度或位移大小决定。",
    "K3": "匀变速直线运动的速度公式为 v=v0+at，v-t 图斜率表示加速度。",
    "K4": "匀变速直线运动的位移公式为 x=v0t+½at²，从静止开始且 v0=0 时只剩二次项。",
}


class V12QuestionBank:
    def __init__(self, store: TyploreStore) -> None:
        self.store = store

    def register_course(self) -> Dict[str, int]:
        knowledge = KnowledgeEngine(self.store)
        existing = {item["knowledge_id"] for item in self.store.list_knowledge_points("物理")}
        if not {"K1", "K2", "K3", "K4", "K5", "K6"}.issubset(existing):
            knowledge.build_uniform_acceleration_mvp()
        graph = self.store.get_knowledge_graph("物理")
        source_id = graph["chapters"][0]["source_id"] if graph["chapters"] else None
        for knowledge_id, text in EXPLANATIONS.items():
            knowledge.add_material(
                knowledge_id,
                "textbook_excerpt",
                CHAPTER_POINTS[knowledge_id] + "教材要点",
                text,
                source_id=source_id,
                locator=f"synthetic/chapter/{knowledge_id}/explanation",
                difficulty=0.3,
                data_origin="simulated",
                purpose="learning",
                review_status="approved",
                metadata={
                    "v12_role": "explanation",
                    "synthetic_experiment_fixture": True,
                },
            )
        for item in BANK_QUESTIONS:
            purpose = (
                "practice"
                if item["role"] == "training"
                else "independent_assessment"
            )
            knowledge.add_material(
                item["knowledge_id"],
                "single_choice",
                item["question_id"],
                item["prompt"],
                rubric={
                    "expected_answer": item["answer"],
                    "distractor_errors": dict(item["distractors"]),
                    "dimension_weights": _dimension_weights(
                        item["knowledge_id"], item["role"]
                    ),
                },
                answer=item["answer"],
                source_id=source_id,
                locator="synthetic/question/" + item["question_id"],
                difficulty=item["difficulty"],
                data_origin="simulated",
                purpose=purpose,
                options=list(item["options"]),
                review_status="approved",
                metadata={
                    "v12_question_id": item["question_id"],
                    "v12_role": item["role"],
                    "v12_knowledge_id": item["knowledge_id"],
                    "question_type": "single_choice",
                    "purpose": purpose,
                    "reasoning_key": item["reasoning_key"],
                    "public_context": {"synthetic": True},
                    "review_status": "approved",
                    "synthetic_experiment_fixture": True,
                },
            )
        return {
            "materials": len(self.store.list_learning_materials()),
            "questions": len(BANK_QUESTIONS),
            "knowledge_points": 6,
        }

    def _rows_by_question_id(self) -> Dict[str, Dict[str, Any]]:
        rows = {}
        for row in self.store.list_learning_materials():
            metadata = row.get("metadata") or {}
            question_id = metadata.get("v12_question_id")
            if question_id:
                rows[str(question_id)] = row
        return rows

    def _public_from_row(self, row: Dict[str, Any]) -> PublicQuestion:
        metadata = row.get("metadata") or {}
        return PublicQuestion(
            question_id=str(metadata["v12_question_id"]),
            knowledge_id=str(metadata.get("v12_knowledge_id") or row["knowledge_id"]),
            purpose=str(metadata.get("purpose") or row["material_type"]),
            question_type=str(metadata.get("question_type") or "single_choice"),
            prompt=str(row["content"]),
            options=list(metadata.get("options") or []),
            difficulty=float(row["difficulty"]),
            reasoning_key=str(metadata.get("reasoning_key") or ""),
            public_context=dict(metadata.get("public_context") or {}),
        )

    def get_public(self, question_id: str) -> PublicQuestion:
        row = self._rows_by_question_id().get(question_id)
        if row is None:
            raise KeyError("unknown V12 question: " + question_id)
        return self._public_from_row(row)

    def get_evaluation_spec(self, question_id: str) -> EvaluationSpec:
        row = self._rows_by_question_id().get(question_id)
        if row is None:
            raise KeyError("unknown V12 question: " + question_id)
        return EvaluationSpec(
            public=self._public_from_row(row),
            material_id=row["material_id"],
            expected_answer=row["answer"],
            rubric=dict(row.get("rubric") or {}),
            source_id=row.get("source_id"),
            page=row.get("page"),
            locator=str(row.get("locator") or ""),
        )

    def select_public(
        self,
        knowledge_id: str,
        *,
        role: str,
        exclude_question_ids: List[str] | None = None,
    ) -> PublicQuestion:
        excluded = set(exclude_question_ids or [])
        candidates = []
        for question_id, row in self._rows_by_question_id().items():
            metadata = row.get("metadata") or {}
            if question_id in excluded:
                continue
            if metadata.get("v12_knowledge_id") != knowledge_id:
                continue
            if metadata.get("v12_role") != role:
                continue
            if metadata.get("review_status") != "approved":
                continue
            candidates.append((question_id, row))
        if not candidates:
            raise LookupError(
                f"no approved V12 question for {knowledge_id}/{role}"
            )
        question_id, row = sorted(candidates, key=lambda item: item[0])[0]
        return self._public_from_row(row)
