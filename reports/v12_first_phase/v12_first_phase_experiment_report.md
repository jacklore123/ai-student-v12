# Typlore V12 自主学习闭环实验结果

所有学生、答案生成器、题库和轨迹均标记为 simulated；评分由独立规则评估器产生。

## 实验 A：反馈差异

- 初始知识状态相同：True
- 学生看到同一公开题：True
- A 自主答案 B → correct → learn_concept
- B 自主答案 A → incorrect(concept) → error_diagnosis
- 独立测验没有制造掌握度增长：True

## 实验 B：错误纠正

- 前测：incorrect，错误类型 concept
- 针对性学习：correct
- 新题后测：correct
- 前后使用不同题目：True
- 错误得到纠正：True

## 实验 C：知识迁移

- 训练题：V12-K3-TRAIN → correct
- 迁移新题：V12-K3-TRANSFER → correct
- 新题 ID 不同：True
- 新题情境不同：True

## 重复性

- 重复 3 次；A 行动差异率 1.000，B 纠错率 1.000，C 迁移正确率 1.000。

## 结论边界

这些结果证明离线代码能够完成公开题、自主答案、独立评分、证据更新和重规划的闭环验证。
它们不代表真实学生学习效果，也不能替代真实模型或真实学生的外部验证。
