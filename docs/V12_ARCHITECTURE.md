# Typlore V12 架构

## 1. 分层

```text
LearningUnit(synthetic_demo)
  ├─ 概念/公式/条件/推导/正反例/常见错误
  └─ 训练、评估、迁移、延迟题 ID

QuestionBank
  ├─ PublicQuestion ──────────────→ StudentSolver
  └─ EvaluationSpec（私有）──────→ IndependentEvaluator

StudentSolver
  ├─ 离线程序模拟推理
  └─ 可选 ModelBackedStudentSolver（仅公开题）
        ↓ StudentAnswerDraft / StudentResponse
IndependentEvaluator
  → GradingResult + 细分错误依据
        ↓
V12LearningCoordinator
  → TyploreEngine.execute_graded_action()
  → LearningEvent / Assessment / StateTransition / Snapshot
  → V12TrajectoryService
        ↓
Evidence Processing
  ├─ V12KnowledgeProfileService（七维估计）
  ├─ V12LearningMemoryService（错误/策略历史）
  └─ V12LearningStrategy（下一学习动作）
```

## 2. 学生与评分边界

学生只看到 question_id、knowledge_id、purpose、question_type、prompt、options、difficulty、reasoning_key、public_context。标准答案、rubric、distractor_errors 只在 EvaluationSpec 中。模型学生提示同样只序列化 PublicQuestion。评估器接口不接收 mastery、学生画像或规划结果。

## 3. 多维知识状态

维度：concept_understanding、formula_understanding、calculation、application、reasoning、transfer、retention。

每维保存 estimate、confidence、evidence_sources、last_evidence_at、evidence_count、status 和 updates。

状态：not_learned、touched_insufficient_evidence、not_mastered、emerging、stable。

`stable` 至少需要 3 条路径支持的证据、2 次独立/迁移/延迟成功、置信度和估计阈值。读取教材或执行动作不会更新这些值；必须先生成学生答案并完成独立评分。

## 4. 细分错误

支持 concept_confusion、velocity_acceleration_confusion、formula_selection_error、formula_condition_error、sign_error、unit_error、calculation_error、incomplete_reasoning、unknown。每条错误包含原答案、判断规则、知识点、推荐动作和后续验证题。

## 5. 策略

```text
速度/加速度混淆 → explain
公式选择/条件错误 → derive
正负号 → example
单位/计算 → practice
推理不完整 → derive
证据不足/unknown → diagnose
概念稳定而迁移未稳定 → transfer
```

每次策略保存 reason、used_evidence、expected_effect、verification_role，并在新题验证后更新 effective/partial/ineffective。

## 6. 持久化

schema 4 保持不变：原始事件、评分、转移、快照在原证据表；pending task 和 cycle 保存于 app_settings；多维画像、错误记忆、策略历史保存为带版本 JSON；V12TrajectoryService 联查 cycle 与原事件、评估、转移、快照和决策。

## 7. 完整流程

```text
创建学生与初始状态 → 加载加速度 LearningUnit → 前测公开题
→ 学生生成答案 → 独立评分 → 细分错误 → 策略选择
→ 针对性学习 → 新题后测 → 多维状态与错误记忆更新
→ 新情境迁移 → 延迟测试 → 策略效果与完整轨迹
```
