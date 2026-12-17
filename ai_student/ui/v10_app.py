"""V10 UI: the V9 look with a single TyploreEngine behind every action."""

from __future__ import annotations

import json
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import List

import ai_student_legacy as legacy
from ai_student.engine import TyploreEngine
from ai_student.experiments.adaptive_learning import run_experiment
from ai_student.importers.content_input import ContentIngestor
from ai_student.importers.multimodal import MultimodalDatasetImporter
from ai_student.services.planner import LearningPlanner
from ai_student.services.trajectory import TrajectoryService
from ai_student.storage.database import TyploreStore
from ai_student.ui.v9_app import V9App


class V10App(V9App):
    """Preserve the V9 interface and route all learning through TyploreEngine."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.store = TyploreStore()
        self.v10_engine = TyploreEngine(self.store)
        self.trajectory = TrajectoryService(self.store)
        self.planner = LearningPlanner(self.store)
        self.content = ContentIngestor()
        self.multimodal = MultimodalDatasetImporter(self.store)
        self.student_id = "student-local"
        self._classic_window = None
        self._student_busy = False
        self._build()
        self.root.title("AI学生 V10")
        self.show_page("home")
        self.refresh()

    def _refresh_classic_progress(self) -> None:
        state = self.v10_engine.get_state(self.student_id)
        day = max(0, min(4380, int(state.current_day)))
        self.student_progress.configure(value=day)
        self.progress_text.configure(text=f"{day} / 4380 天")
        values = [item.mastery for item in state.knowledge_state.values()]
        mastery = sum(values) / max(1, len(values))
        try:
            equiv = legacy.GrowthCurve.inverse(max(1e-6, min(4.999999, mastery * 5.0)))
            ideal = legacy.GrowthCurve.ideal(day) / 5.0
            self.timeline_text.configure(
                text=(
                    f"统一学生状态 · 当前第 {day} 天 · 平均掌握度 {mastery * 100:.1f}% · "
                    f"同龄理想 {ideal * 100:.1f}% · 等效榜样 {legacy.age_str(equiv)} · "
                    f"专注 {state.cognitive_state.attention * 100:.0f}% · "
                    f"疲劳 {state.cognitive_state.fatigue * 100:.0f}%"
                )
            )
        except Exception as exc:
            self.timeline_text.configure(text="统一成长状态读取失败：" + str(exc))

    def _run_classic_simulation(self, days: int) -> None:
        if self._student_busy:
            return
        self._student_busy = True
        self.student_action_status.configure(
            text=f"TyploreEngine 正在逐日模拟 {days} 天，并写入事件与快照……"
        )

        def work() -> None:
            try:
                result = self.v10_engine.simulate_days(self.student_id, int(days))
                message = (
                    f"统一引擎完成 {result['completed_days']} 天模拟，"
                    f"当前第 {result['current_day']} 天。"
                )
            except Exception as exc:
                message = "模拟失败：" + str(exc)
            self.root.after(0, lambda: self._finish_classic_simulation(message))

        threading.Thread(target=work, daemon=True).start()

    def _sync_classic_to_v9(self) -> None:
        self.student_action_status.configure(
            text="V10 使用 TyploreStore 作为唯一数据源，学习循环已自动持久化，无需双写。"
        )

    def _generate_4380_dataset(self) -> None:
        if self._student_busy:
            return
        folder = filedialog.askdirectory(title="选择 V10 成长轨迹导出目录")
        if not folder:
            return
        self._student_busy = True
        self.student_action_status.configure(
            text="正在补齐 4380 天统一学习轨迹并导出……"
        )

        def work() -> None:
            try:
                current = self.v10_engine.get_state(self.student_id).current_day
                remaining = max(0, 4380 - current)
                if remaining:
                    self.v10_engine.simulate_days(self.student_id, remaining)
                paths = self.v10_engine.export_trajectory(
                    self.student_id, Path(folder)
                )
                message = (
                    "V10 4380 天统一轨迹已生成：\n"
                    + "\n".join(f"{key}: {value}" for key, value in paths.items())
                )
            except Exception as exc:
                message = "V10 数据集生成失败：" + str(exc)
            self.root.after(0, lambda: self._finish_classic_simulation(message))

        threading.Thread(target=work, daemon=True).start()

    def _refresh_plan(self) -> None:
        try:
            state = self.v10_engine.get_state(self.student_id)
            action = self.v10_engine.decision_engine.select_next_action(
                state, {"strategy": "rule"}
            )
            lines = [
                "TyploreEngine 今日学习计划",
                "=" * 38,
                f"行动：{action.action_type}",
                f"目标：{action.target}",
                f"知识点：{action.knowledge_point_id or '由引擎自动选择'}",
                f"预计时长：{action.duration_minutes} 分钟",
                f"策略：{action.strategy}（规则决策，不是强化学习）",
                f"原因：{action.reason}",
                f"预期效果：{action.expected_effect}",
                f"评估方式：{action.evaluation}",
                f"状态更新依据：{action.update_basis}",
                "",
                "执行学习后，结果会进入 LearningEvent、AssessmentRecord、",
                "StateTransition、StateSnapshot 和下一次决策。",
            ]
            self._set_text(self.plan_text, "\n".join(lines))
        except Exception as exc:
            self._set_text(self.plan_text, "V10 计划读取失败：" + str(exc))

    def open_classic(self) -> None:
        """Old runtime is intentionally not started from V10 learning UI."""

        messagebox.showinfo(
            "V10 统一引擎",
            "V10 的学习、记忆、决策和轨迹均由 TyploreEngine 统一处理。\n\n"
            "旧 AIStudentEngine 不再作为第二套学生运行时启动；"
            "其中 MCTS 仍作为可选策略适配器保留。\n\n"
            "教材、九字、视频等旧模块源码与兼容导入能力仍保留在项目中。",
            parent=self.root,
        )

    def _build_experiment_center(self, page: tk.Frame) -> None:
        tk.Label(page, text="实验中心", bg="#F5F7FB", fg="#17202A",
                 font=("Microsoft YaHei UI", 20, "bold")).pack(anchor="w")
        tk.Label(
            page,
            text="自适应学习轨迹实验：同教材、同目标、不同初始知识状态。",
            bg="#F5F7FB", fg="#667085", font=("Microsoft YaHei UI", 10),
        ).pack(anchor="w", pady=(4, 12))
        controls = tk.Frame(page, bg="#F5F7FB")
        controls.pack(fill="x")
        self.experiment_repeats = tk.StringVar(value="30")
        self.experiment_seed = tk.StringVar(value="20261217")
        self.experiment_threshold = tk.StringVar(value="0.80")
        for label, variable, width in (
            ("重复次数", self.experiment_repeats, 6),
            ("随机种子", self.experiment_seed, 12),
            ("掌握阈值", self.experiment_threshold, 6),
        ):
            tk.Label(controls, text=label, bg="#F5F7FB", fg="#667085",
                     font=("Microsoft YaHei UI", 9)).pack(side="left", padx=(0, 4))
            tk.Entry(controls, textvariable=variable, width=width,
                     relief="flat").pack(side="left", padx=(0, 12))
        tk.Button(
            controls, text="运行实验", command=self._run_adaptive_experiment_ui,
            bg="#2F6BFF", fg="white", relief="flat", padx=16, pady=8,
            font=("Microsoft YaHei UI", 9, "bold"),
        ).pack(side="left")
        self.experiment_status = tk.Label(
            page, text="", bg="#F5F7FB", fg="#667085",
            font=("Microsoft YaHei UI", 9),
        )
        self.experiment_status.pack(anchor="w", pady=(10, 6))
        self.experiment_text = tk.Text(
            page, bg="white", fg="#17202A", relief="flat",
            font=("Microsoft YaHei UI", 9), wrap="word",
            highlightbackground="#E5E9F2", highlightthickness=1,
        )
        self.experiment_text.pack(fill="both", expand=True)
        self.experiment_text.configure(state="disabled")

    def _run_adaptive_experiment_ui(self) -> None:
        if self._student_busy:
            return
        folder = filedialog.askdirectory(title="选择实验结果目录")
        if not folder:
            return
        try:
            repeats = int(self.experiment_repeats.get())
            seed = int(self.experiment_seed.get())
            threshold = float(self.experiment_threshold.get())
        except ValueError:
            self.experiment_status.configure(text="实验参数必须是数字。", fg="#C65B5B")
            return
        self._student_busy = True
        self.experiment_status.configure(
            text="实验运行中：逐轮调用 TyploreEngine 并写入 SQLite……", fg="#667085"
        )

        def work() -> None:
            try:
                result = run_experiment(
                    Path(folder),
                    repeats=repeats,
                    seed=seed,
                    mastery_threshold=threshold,
                )
                lines = [
                    "自适应学习轨迹实验完成",
                    "",
                    "汇总：",
                    json.dumps(result["summary"], ensure_ascii=False, indent=2),
                    "",
                    "第 1 次重复的实际路线：",
                ]
                for item in result["results"]:
                    if item["repeat"] != 0:
                        continue
                    route = " → ".join(
                        f"{r['action']['knowledge_point_id']}({r['action']['action_type']})"
                        for r in item["routes"]
                    )
                    lines.append(
                        f"{item['condition']} / 学生{item['profile']}：{route}"
                    )
                lines.extend([
                    "",
                    "报告：" + result["artifacts"]["report"],
                    "数据目录：" + str(folder),
                ])
                message = "\n".join(lines)
            except Exception as exc:
                message = "实验失败：" + str(exc)
            self.root.after(0, lambda: self._finish_experiment_ui(message))

        threading.Thread(target=work, daemon=True).start()

    def _finish_experiment_ui(self, message: str) -> None:
        self._student_busy = False
        self._set_text(self.experiment_text, message)
        self.experiment_status.configure(text="实验结束。", fg="#2E9E6B")
