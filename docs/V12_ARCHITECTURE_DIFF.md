# Typlore V11 与 V12 架构差异

## 1. 总体关系

V12 是独立目录 `F:\ai学生\V12`，从 V11.2 基线复制，不修改 V11 原目录。
统一状态、SQLite 证据账本、诊断、规则策略、消息和 V9/V11 界面继续复用。

## 2. V11.2 任务模型

V11.2 的 `LearningTask.question` 是完整 `Question`，含：

- expected_answer
- rubric
- distractor_errors
- question_id 和 material_id

该模型适合内部编排，但学生求解器若读取它，就可能在作答前知道标准答案和评分
规则，不满足 V12 的学生/评估隔离要求。

## 3. V12 分离模型

```text
PublicQuestion
  question_id
  knowledge_id
  prompt
  options
  question_type
  difficulty
  reasoning_key
  public_context

EvaluationSpec（受保护）
  PublicQuestion
  material_id
  expected_answer
  rubric
  source/locator
```

`PublicQuestion.from_dict()` 会拒绝 `expected_answer`、`answer`、`rubric`、
`distractor_errors` 字段。V12 持久化的 pending task 只含 PublicQuestion。

## 4. 学生答案生成

V11.2 闭环由实验脚本向任务提交答案字符串；系统没有真正的学生生成阶段。

V12 新增 `SimulatedStudentSolver`：

```text
PublicQuestion
+ 学生自己的推理策略
+ 随机种子
→ StudentAnswerDraft
   answer_text
   explanation
   derivation_steps[]
   strategy
   confidence
```

求解器源码不依赖 QuestionBank、IndependentEvaluator 或 EvaluationSpec，不读取
参考答案。它基于公开题干和自身领域推理计算答案，错误策略选择符合错误观念的
公开选项。

## 5. 独立评估

V12 新增 `IndependentEvaluator`：

```text
StudentAnswerDraft
→ 按 question_id 取 EvaluationSpec
→ DeterministicGrader
→ GradeResult + 评分证据
```

只有答案对象创建后，协调器才调用评估器。学生答案与评分方法在事件证据中分别
保存。

## 6. 学习周期

V12 `V12LearningCoordinator` 的一个周期包括：

1. 选知识点、角色与公开题。
2. 保存仅含公开题的 pending task。
3. 学生求解器生成答案草稿。
4. 评估器独立评分。
5. `TyploreEngine.execute_graded_action()` 原子保存事件、评估、转移、快照。
6. `DiagnosisEngine` 可从新证据重新读取。
7. `DecisionEngine` 生成下一行动，决策上下文关联 `previous_event_id`。
8. cycle 索引保存题目、材料、答案、评分、错误类型、前后状态、下一行动。

V12Trace 可从 cycle 联查事件、评估、转移、快照和下一决策。

## 7. 练习与独立测验

- Practice：学生提交并评分后，可以更新知识状态；本轮周期记录学习来源。
- Independent assessment：保存答案与独立评分，但更新知识时
  `assessment_only=true`，不增加掌握度、学习天数或记忆强度。
- 概念错误会改变后续规则候选为 `error_diagnosis`。
- 测验后的针对性练习是另一个 cycle，不能混入原测验。

## 8. 数据库与兼容

- 数据库 schema 仍为 4。
- 事件、评估、转移、快照只追加。
- Task/cycle 索引用现有 `app_settings` 保存，证据主体仍在原证据表。
- V5—V11 模块和 UI 保留。
- V12 入口 `ai学生V12.py` 使用 V12App，布局仍继承 V11。

## 9. 数据来源

- 模拟题、模拟学生答案和模拟学生策略：`simulated`。
- 确定性评分规则和诊断：`inferred_rule/inferred`。
- 没有真实用户提交，因此不产生 `real` 标签。
