# Typlore V12 第一阶段实施方案

## 1. 范围

章节：《匀变速直线运动》

知识点：

```text
K2 加速度概念
K3 速度与时间关系
K4 位移与时间关系
```

课程图继续使用现有 K1—K6，其中实验重点为 K2、K3、K4。

## 2. 模块边界

```text
V12LearningCoordinator
  ├─ StudentStateReader（只读公开状态）
  ├─ DecisionEngine
  ├─ QuestionBank
  │    ├─ PublicQuestion → StudentSolver
  │    └─ EvaluationSpec → IndependentEvaluator
  ├─ StudentSolver
  ├─ IndependentEvaluator
  ├─ TyploreEngine / StateEngine
  ├─ DiagnosisEngine
  └─ V12TrajectoryService
```

### StudentSolver

- 输入只有 PublicQuestion、学生自己的推理配置和随机种子。
- 不接收 expected_answer、rubric、error_type 规则。
- 输出 StudentAnswerDraft：答案、解释、推导步骤、使用策略和生成来源。
- 模拟学生使用明确规则的物理推理器；结果标记 `simulated`。
- 如果接入真实模型，模型输出标记 `model_generated`，不标成规则推断。

### IndependentEvaluator

- 根据 question_id 从受保护题库读取 EvaluationSpec。
- 调用 V11 确定性评分器，独立产生分数、outcome、error_type。
- 评估结果与原始答案一起保存。
- 学生模块不得调用或接收评分结果来修改答案。

### V12LearningCoordinator

```text
选择行动
→ 取公开题
→ 学生求解
→ 保存原始作答
→ 独立评估
→ 练习或测验证据分流
→ TyploreEngine 更新状态
→ DiagnosisEngine 重诊
→ DecisionEngine 生成下一行动
→ 保存完整周期
```

## 3. 三知识点题库

每个知识点至少包含：

- 一道学习/练习材料。
- 一道训练题。
- 一道独立题。
- 对迁移实验，另有未见新题，与训练题 question_id 和情境均不同。

题目均使用 `simulated/inferred` 标注为合成实验材料，不标为真实教材原题。

V12 新增题库复用 `learning_materials` 表，通过 metadata 区分训练题、独立题和
迁移题。只有 approved 题可调用。

## 4. 学生答案生成

V12 不把 `correct/incorrect` 作为学生求解器输入。模拟学生求解器读取公开选项
和自身推理策略：

- 正确概念策略依据物理关系选择对应选项。
- 错误概念策略选择符合自身误解的选项文本。
- 数值求解策略从题干参数推导并计算。

求解器不知道标准答案索引。独立评分器之后可能判定它错误。

输出证据：

```text
StudentAnswerDraft
  answer_text
  explanation
  derivation_steps[]
  strategy
  confidence
  data_origin="simulated"
```

## 5. 状态变化规则

- 仅执行学习动作本身不增加掌握度。
- 必须存在学生答案、评估分数和证据才能改变知识状态。
- 练习反馈可以产生学习事件并更新知识。
- 独立测验保存测量证据，不产生教学增益。
- 纠错学习后必须用新的独立题复测；原题重复不计纠错成功。
- 迁移必须使用新题，题目标识、情境和参数均不能与训练题相同。

## 6. 学习周期记录

每个 cycle 至少保存：

- cycle_id、student_id、knowledge_id。
- selected_action、learning_material。
- public_question_id、student_answer_draft。
- evaluation_result、error_type。
- before_state、after_state、event_id、assessment_id、transition_id。
- next_action_id、next_action。
- data_origins。

状态变更仍以现有事件/评估/转移/快照为准；cycle 是任务恢复和实验查询索引。

## 7. 三个实验

### 实验 A：反馈差异

- 两个学生 UnifiedStudentState 完全相同。
- 学生 A 通过求解器生成并在评估中得到正确结果。
- 学生 B 通过同一公开题、模拟错误策略生成答案，评估得到概念错误。
- 比较诊断、候选评分和下一步行动。
- 任何 outcome 都来自独立评估，不在实验中直接传 correct/incorrect。

### 实验 B：错误纠正

1. 学生用错误概念策略在独立题上暴露概念错误。
2. 评估确认错误并识别 concept。
3. 规划器选择概念纠错/学习材料。
4. 学生完成针对性学习。
5. 使用不同的新独立题复测。
6. 比较纠错前、学习后、复测后证据；只有新题正确才能判定本次错误得到纠正。

### 实验 C：知识迁移

1. 学生学习一个知识点并完成训练题。
2. 使用不同 question_id、不同情境和参数的新题。
3. 该新题在训练前不出现在学生可见材料中。
4. 比较训练表现与新题表现，单独记录 transfer evidence。

## 8. 实施阶段

### 阶段 1：合同与防泄漏测试

- PublicQuestion 与 EvaluationSpec 分离。
- StudentSolver 函数签名不含 rubric/expected answer。

### 阶段 2：三知识点内容与求解

- 注册 K2/K3/K4 的教材/练习/训练/独立/迁移材料。
- 实现离线模拟学生求解器。

### 阶段 3：独立评估与周期

- 独立评估服务读取私有规格。
- 周期保存与完整回放。
- 原有 TyploreEngine 写状态。

### 阶段 4：实验 A/B/C

- 每个实验使用独立临时数据库与唯一学生 ID。
- 输出 JSON/Markdown 报告，全部标为 simulated。

### 阶段 5：验证与交付

- 新测试与 V11 的 95 项回归。
- 语法检查、自检、实验。
- 不修改现有 UI。

## 9. 回滚与限制

- V12 可独立删除，不影响 V11。
- 不修改 schema 4；新服务失败时 V11 原接口仍可用。
- 模拟学生推理器用于验证闭环数据流，不证明真实教学效果。
- 模型作为学生或评估器的接入保留接口，但本阶段不以外部 API 可用为测试前提。
