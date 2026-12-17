# Typlore AI学生 V12

V12 第一阶段在独立目录中验证《匀变速直线运动》的完整自主学习闭环，重点覆盖：

- K2 加速度概念
- K3 速度与时间关系
- K4 位移与时间关系

## 运行

```powershell
cd "F:\ai学生\V12"
python ai学生V12.py
```

命令行验证：

```powershell
python -X utf8 ai学生V12.py --version
python -X utf8 ai学生V12.py --selftest-v12
python -X utf8 ai学生V12.py --smoke
```

## 测试

```powershell
python -X utf8 -m unittest discover -s tests -v
```

## 实验 A/B/C

```powershell
python -X utf8 tools\run_v12_experiments.py --output reports\v12_first_phase
```

实验包括：

- A：相同初始知识状态，不同自主答案被独立评分，反馈后行动不同。
- B：概念错误→针对性学习→不同新题复测。
- C：训练题→不同题号、不同情境的未见迁移题。

## 架构重点

学生求解器只接收 `PublicQuestion`，不能获得参考答案、rubric 或错误映射。
标准答案和评分标准只由 `IndependentEvaluator` 在答案提交后读取。

核心模块位于：

```text
ai_student/v12/
  bank.py          三知识点教材要点与题库
  contracts.py     PublicQuestion、EvaluationSpec、StudentAnswerDraft
  solver.py        模拟学生推理与答案生成
  evaluator.py     独立评分
  coordinator.py   学习周期、状态保存和下一行动
  trajectory.py    完整周期回放
  experiments.py   A/B/C 实验
```

## 数据边界

- 模拟学生答案和模拟题目：`simulated`。
- 确定性规则评估方法与诊断：`inferred_rule`。
- 没有真实学生数据时，不标记 `real`。
- 模拟学生策略是透明离线规则，不是经外部大模型生成的真实答案。

数据库 schema 保持 V11 的 4，不破坏 V11 数据。完整说明见：

- [V12 与 V11 架构差异](docs/V12_ARCHITECTURE_DIFF.md)
- [V12 测试报告](docs/V12_TEST_REPORT.md)
- [V12 三项实验报告](docs/V12_EXPERIMENT_REPORT.md)
- [V12.1 模型学生与重复性报告](docs/V12_1_MODEL_AND_REPEAT_REPORT.md)
