"""V11 UI: keep the V10/V9 look, add diagnosis and memory context."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from ai_student.diagnosis import DiagnosisEngine
from ai_student.knowledge import KnowledgeEngine
from ai_student.memory import LearningMemoryService
from ai_student.ui.v10_app import V10App


class V11App(V10App):
    def __init__(self, root: tk.Tk) -> None:
        # V9App.__init__ calls refresh() before subclass initialization ends.
        self.diagnosis_engine = None
        self.memory_service = None
        self.knowledge_engine = None
        super().__init__(root)
        self.root.title("AI学生 V11 · Typlore 探普龙")
        self.diagnosis_engine = DiagnosisEngine(self.store)
        self.memory_service = LearningMemoryService(self.store)
        self.knowledge_engine = KnowledgeEngine(self.store)
        self.refresh()

    def _import_content(self) -> None:
        """Use the existing import dialog, then register source provenance."""

        paths = filedialog.askopenfilenames(
            title="导入学习资料",
            filetypes=[
                ("学习资料", "*.txt *.md *.json *.jsonl *.csv *.docx *.pptx *.pdf"),
                ("多媒体", "*.mp4 *.mov *.mkv *.mp3 *.wav *.png *.jpg"),
                ("所有文件", "*.*"),
            ],
        )
        if not paths:
            return
        lines = []
        failures = []
        success_count = 0
        for raw in paths:
            path = Path(raw)
            try:
                result = self.knowledge_engine.ingest_material(path, data_origin="real")
                success_count += 1
                lines.append(
                    f"已登记来源：{path.name}（{result['kind']}，"
                    f"来源 ID {result['source_id'][:8]}…）"
                )
                if result["pending_modalities"]:
                    lines.append(
                        "  待解析模态：" + "、".join(result["pending_modalities"])
                    )
                for warning in result["warnings"]:
                    lines.append("  " + warning)
            except Exception as exc:
                failures.append(f"{path.name}：{exc}")
        message = (
            f"已登记 {success_count} 个来源文件。内容仅标记为真实文件来源，"
            "知识结构仍需模型提取、规则校验与人工审核。"
        )
        if lines:
            message += "\n\n" + "\n".join(lines)
        if failures:
            message += "\n\n未导入：\n" + "\n".join(failures)
        messagebox.showinfo("V11 来源登记", message[:6000], parent=self.root)
        self.refresh()

    def _refresh_student(self) -> None:
        super()._refresh_student()
        if self.diagnosis_engine is None or self.memory_service is None:
            return
        try:
            diagnosis = self.diagnosis_engine.diagnose(self.student_id)
            context = self.memory_service.context(self.student_id)
            extra = [
                "",
                "V11 证据诊断（推断，不直接修改学生状态）",
                (
                    f"诊断置信度 {diagnosis['confidence'] * 100:.0f}%"
                    "（表示估计可靠程度，不是掌握度）"
                ),
            ]
            for item in diagnosis["diagnoses"][:4]:
                deficits = "、".join(item["deficits"][:3]) or "证据待补充"
                extra.append(
                    f"• {item['knowledge_id']} {item['name']}：掌握 "
                    f"{item['mastery'] * 100:.0f}%，{deficits}；"
                    f"证据 {item['evidence_count']} 条"
                )
            if not diagnosis["diagnoses"]:
                extra.append("• 当前证据未发现需要优先处理的缺口")
            extra.extend([
                "",
                "V11 分层记忆",
                (
                    f"L0 原始证据：事件 {context['L0']['events']} 条 / "
                    f"评估 {context['L0']['assessments']} 条 / "
                    f"决策 {context['L0']['decisions']} 条"
                ),
                "L1 学习经历数：%d" % len(context["L1"]),
                "L2 阶段摘要数：%d" % len(context["L2"]),
                "L3 长期总结数：%d" % len(context["L3"]),
            ])
            if context["L3"]:
                extra.append(
                    "最近长期总结：" + str(context["L3"][0]["content"])[:240]
                )
            base = self.student_summary.get("1.0", "end-1c")
            self._set_text(self.student_summary, base + "\n".join(extra))
        except Exception as exc:
            base = self.student_summary.get("1.0", "end-1c")
            self._set_text(
                self.student_summary,
                base + "\nV11 诊断读取失败：" + str(exc),
            )
