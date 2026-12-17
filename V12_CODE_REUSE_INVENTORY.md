# Typlore V12 代码复用清单

## 1. 保留边界

V12 来源为独立的 `F:\ai学生\V12`，V11 原目录不修改。复用 V11
统一状态、事件账本、数据库和界面，不新建第二套学生状态。

## 2. 可直接复用

| V11 模块 | 可复用能力 | V12 使用方式 |
|---|---|---|
| `storage/database.py` | SQLite schema 4、事务、WAL、追加证据 | 继续作为唯一权威存储 |
| `services/state_engine.py` | 原子状态更新、重放、历史快照 | 由评估后的统一入口调用 |
| `engine/typlore_engine.py` | `execute_graded_action`、状态更新、下一决策 | V12 闭环复用 |
| `knowledge/engine.py` | 来源、章节、知识点、材料、图校验 | 三知识点题库和教材内容登记 |
| `knowledge/curriculum.py` | 有效前置统一读取 | 规划与诊断复用 |
| `diagnosis/engine.py` | 全覆盖诊断、证据与置信度 | 每次作答后重新诊断 |
| `intelligence/decision_engine.py` | 候选评分、淘汰原因、持久化 | 反馈后重新规划 |
| `intelligence/strategies/rule_strategy.py` | 前置、薄弱、错误类型候选 | 供 V12 学生状态驱动 |
| `assessment/graders.py` | 确定性评分与错误证据 | 独立评估模块复用，不交给学生 |
| `assessment/question_provider.py` | 已审核材料调用 | V12 在此基础上拆分公开题与评分规格 |
| `services/autonomous_loop.py` | 任务持久化、幂等提交框架 | 只能复用其编排思路，不能原样暴露完整答案 |

## 3. V11.2 中不能直接用于学生模块的部分

V11.2 `LearningTask.question` 保存完整 `Question`，其中包含
`expected_answer`、`rubric`、`distractor_errors`。如果学生求解器读取该对象，
它就能在生成本人答案前知道评分标准，不满足 V12 架构要求。

V12 必须拆分：

```text
Student sees:
  PublicQuestion
    question_id
    knowledge_id
    prompt
    options
    question_type
    difficulty

Evaluator only sees:
  EvaluationSpec
    expected_answer
    rubric
    accepted answers
    error type rules
    source and grader version
```

`StudentSolver.solve(public_question)` 的参数中不得出现答案或 rubric。

## 4. V11 尚未满足的 V12 能力

1. 没有独立 Student Solver 和 Student Answer 对象。
2. 没有解释、推导步骤、迁移证据的生成与保存。
3. V11.2 实验仍由外部指定答案字符串，求解器尚未自主生成。
4. 没有“错误→针对学习→新题→复测”的纠错实验。
5. 没有训练题与未见迁移题的身份隔离。
6. 下一次行动没有在数据模型中显式关联到上一作答周期。
7. 没有完整学习周期的聚合查询接口。

## 5. V12 数据库策略

第一阶段保持 SQLite schema 4：

- 事件、评估、转移、快照使用现有表。
- 学生公开题、答案草稿、学习周期与下一行动引用存入现有
  `app_settings` 的结构化版本记录，仅供任务恢复。
- 证据主体继续写入不可变 `learning_events/assessments/state_transitions`。
- 如后续需要 SQL 查询实验批次，再单独提出 schema 5 迁移，不在本阶段擅改。

## 6. 可复用界面

V12 第一阶段先用服务、CLI 和自动化实验验证，不重新设计 V9/V11 UI。原界面
继续可运行；在新闭环通过测试后，才决定是否增加最小任务入口。
