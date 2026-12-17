# 自适应学习轨迹实验报告

本报告由 Typlore V10 `AdaptiveLearningExperiment` 自动生成。所有学生均为 synthetic/simulated 数据。

## 实验条件

- 重复次数：30
- 基础随机种子：20261217
- 掌握阈值：0.8
- 前置知识阈值：0.55
- 最大步数：240
- 延迟复测天数：7
- 自适应：RuleStrategy 每轮读取最新 TyploreEngine 状态决定目标。
- 固定：FixedStrategy 按 K1→K6 固定顺序，并执行统一前置回补规则。

## 学生初始状态

| 学生 | K1 | K2 | K3 | K4 | K5 | K6 | 总掌握 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 0.45 | 0.20 | 0.60 | 0.60 | 0.65 | 0.50 | 3.00 |
| B | 0.70 | 0.65 | 0.60 | 0.25 | 0.50 | 0.30 | 3.00 |
| C | 0.70 | 0.65 | 0.60 | 0.55 | 0.20 | 0.30 | 3.00 |

## 实际学习路线（第 1 次重复）

- adaptive · 学生A：K1(learn_concept,correct) → K2(learn_concept,correct) → K6(assessment,correct) → K2(learn_concept,correct) → K3(formula_application,correct) → K4(formula_application,incorrect) → K4(practice,correct) → K4(formula_application,correct) → K5(graph_analysis,correct) → (rest,rest) → K4(formula_application,partial) → K4(formula_application,correct) → K4(formula_application,correct) → K1(learn_concept,correct) → K6(assessment,correct) → (rest,rest) → K2(learn_concept,correct) → K3(formula_application,partial) → K3(formula_application,correct) → K3(formula_application,correct)
  掌握 0.500 → 0.849，用时 475 分钟，延迟保持 0.743，迁移 0.585，完成目标=True
- adaptive · 学生B：K4(formula_application,correct) → K5(graph_analysis,correct) → K6(assessment,correct) → K3(formula_application,correct) → K4(formula_application,correct) → K6(assessment,correct) → K2(learn_concept,correct) → K1(learn_concept,correct) → K5(graph_analysis,correct) → (rest,rest) → K4(formula_application,correct) → K3(formula_application,correct)
  掌握 0.500 → 0.851，用时 295 分钟，延迟保持 0.784，迁移 0.619，完成目标=True
- adaptive · 学生C：K5(graph_analysis,partial) → K5(practice,partial) → K5(practice,correct) → K6(assessment,correct) → K5(graph_analysis,partial) → K5(practice,correct) → K5(graph_analysis,correct) → K5(graph_analysis,correct) → K4(formula_application,correct) → (rest,rest) → K3(formula_application,correct) → K6(assessment,partial) → K6(practice,correct) → K2(learn_concept,correct) → K6(assessment,correct) → (rest,rest) → K1(learn_concept,correct) → K4(formula_application,correct) → K3(formula_application,correct)
  掌握 0.500 → 0.850，用时 440 分钟，延迟保持 0.776，迁移 0.625，完成目标=True
- fixed · 学生A：K1(learn_concept,correct) → K1(learn_concept,correct) → K2(learn_concept,correct) → K2(learn_concept,correct) → K2(learn_concept,correct) → K3(formula_application,partial) → K3(formula_application,correct) → K3(formula_application,correct) → K4(formula_application,correct) → K4(formula_application,partial) → K4(formula_application,correct) → K4(formula_application,correct) → K5(graph_analysis,correct) → K6(assessment,correct) → K6(assessment,partial) → K6(assessment,partial) → K6(assessment,correct) → K6(assessment,correct)
  掌握 0.500 → 0.845，用时 360 分钟，延迟保持 0.739，迁移 0.596，完成目标=True
- fixed · 学生B：K1(learn_concept,correct) → K2(learn_concept,correct) → K3(formula_application,correct) → K3(formula_application,correct) → K4(formula_application,partial) → K4(formula_application,correct) → K4(formula_application,correct) → K4(formula_application,correct) → K5(graph_analysis,correct) → K5(graph_analysis,correct) → K6(assessment,correct) → K6(assessment,correct)
  掌握 0.500 → 0.850，用时 240 分钟，延迟保持 0.772，迁移 0.630，完成目标=True
- fixed · 学生C：K1(learn_concept,correct) → K2(learn_concept,correct) → K3(formula_application,correct) → K3(formula_application,correct) → K4(formula_application,partial) → K4(formula_application,correct) → K4(formula_application,correct) → K5(graph_analysis,correct) → K5(graph_analysis,correct) → K5(graph_analysis,correct) → K6(assessment,incorrect) → K6(assessment,correct) → K6(assessment,correct) → K6(assessment,correct)
  掌握 0.500 → 0.849，用时 280 分钟，延迟保持 0.749，迁移 0.607，完成目标=True

## 汇总指标

| 条件 | 目标完成率 | 路线多样性 | 前置违反均值 | 掌握提升 | 学习时间 | 延迟保持 | 迁移得分 | 失败数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| adaptive | 1.000 | 1.000 | 0.000 | 0.346 | 465.5 | 0.755 | 0.621 | 0 |
| fixed | 1.000 | 1.000 | 0.000 | 0.346 | 383.1 | 0.753 | 0.626 | 0 |

## 失败案例

- 本次运行没有未完成目标的学生。

## 模型局限性

- 这是模拟反馈实验，不能直接证明真实学生学习效果。
- 正确概率、遗忘和迁移权重是可复现的规则假设，尚未用真实学生样本校准。
- 路线差异仅由初始知识分布、统一规则、历史错误与前置关系产生，没有按 student_id 指定路线。
- 延迟保持和迁移由独立探针计算，不将探针本身写成学习反馈。

## 导出文件

- students: `students.csv`
- learning_events: `learning_events.csv`
- learning_routes: `learning_routes.csv`
- knowledge_mastery: `knowledge_mastery.csv`
- experiment_metrics: `experiment_metrics.csv`
