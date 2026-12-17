# Typlore V12 第一阶段实验报告

原始结果：

- `reports/v12_first_phase/v12_first_phase_experiments.json`
- `reports/v12_first_phase/v12_first_phase_experiment_report.md`

所有实验数据均为 `simulated`，评分由独立确定性规则产生，不是实际学生实验。

## 实验 A：反馈差异

两名学生初始 UnifiedStudentState 相同，看到同一个 `V12-K2-IND-PRE` 公开题。

- 学生 A 使用自身准确推理策略，生成答案 B、解释和推导步骤。
- 学生 B 使用自身概念误解策略，生成答案 A 和错误解释。
- 独立评分：A correct；B incorrect，错误类型 concept。
- 独立测验没有增加两人的掌握度。
- A 下一行动：learn_concept。
- B 下一行动：error_diagnosis。

差异不是实验直接写入 outcome：两个答案都由学生求解器在评分前生成。

## 实验 B：错误纠正

同一模拟学生经历三个不同周期：

1. 前测 `V12-K2-IND-PRE`：自主错误答案 → concept 错误。
2. 针对性练习 `V12-K2-TRAIN`：准确作答 → 练习反馈。
3. 新题后测 `V12-K2-IND-POST`：准确作答。

K2 掌握度：

```text
前测后：      0.30
针对性学习后：0.65
新题后测后：  0.65
```

前测与后测不是同一道题。后测没有制造额外教学增益；判定纠错成功依据是独立
新题实际评分正确，而不是重复原题或直接赋给 outcome。

## 实验 C：知识迁移

- 训练题：`V12-K3-TRAIN`，公式关系题，评分 correct。
- 迁移题：`V12-K3-TRANSFER`，新情境的 v-t 图斜率与初速度计算，评分 correct。
- question_id 不同。
- 题干情境不同。
- 选项集合不同。
- 迁移周期角色明确为 `transfer`。

这验证了离线模拟学生在设计好的近迁移题上能够迁移。单题、单次结果不能证明
真实学生的统计学习效果。

## 解释边界

模拟学生求解器的推理规则是系统自带代码，不是经真实大模型生成的自由答案。
它用于验证公开题隔离、答案生成、独立评分、状态更新和重规划接口能够工作。
