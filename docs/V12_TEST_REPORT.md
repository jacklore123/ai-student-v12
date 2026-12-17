# Typlore V12 自动化测试报告

## 1. 完整回归

```text
python -X utf8 -m unittest discover -s tests
Ran 114 tests
OK
```

V11 原有 95 项继续通过；V12 原有 13 项与后续 6 项模型/重复性测试全部通过。

## 2. V12 测试覆盖

`tests/test_v12_closed_loop.py`：

1. PublicQuestion 不含答案、rubric、错误映射；pending task 不泄漏私有字段。
2. StudentSolver 不导入题库或评估器，函数签名无标准答案输入。
3. 学生在评估前真实生成答案、解释、推导步骤与策略。
4. 独立评估器读取私有规格并识别 concept/formula/calculation 错误。
5. 只准备任务和生成答案但不提交，不改变掌握度。
6. 练习评分证据保存后才更新知识状态与日计数。
7. 独立测验不增加掌握度，但概念错误改变下一行动为 error_diagnosis。
8. 重复提交幂等，事件和评估不重复。
9. 完整周期轨迹联合事件、评估、转移、快照和下一决策。
10. 三个知识点均包含训练、独立和迁移题，均为 simulated/approved。
11. 实验 A 的答案由两个求解器策略实际生成并独立评分。
12. 实验 B 使用不同新题复测，确认错误纠正。
13. 实验 C 使用不同题号、情境和选项验证迁移。

## 3. 其他验证

```text
python -m compileall -q ai_student tools ai学生V12.py  → PASS
python ai学生V12.py --version                           → AI学生 V12.0.0
python ai学生V12.py --selftest-v12                      → 5 项 PASS
python ai学生V12.py --smoke                             → 退出码 0
```

V12.1 模型与重复性增补详见
[V12.1 模型与重复性报告](V12_1_MODEL_AND_REPEAT_REPORT.md)。

## 4. 数据安全

- 全部测试使用临时 SQLite。
- schema 保持 4，没有迁移或删列。
- 追加触发器继续通过。
- simulated 没有转成 real。
