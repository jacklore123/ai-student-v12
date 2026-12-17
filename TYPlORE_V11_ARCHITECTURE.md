# Typlore V11 架构

```text
UI（V11App 继承 V10App / V9App）
│  只负责展示、输入文件、触发服务
├── KnowledgeEngine
│   ├─ 来源/版本/哈希
│   ├─ 章节/知识点/页码锚点
│   ├─ 前置依赖校验
│   └─ 例题/练习/图像材料
├── DiagnosisEngine（只读状态与评估 → 推断结果）
├── DecisionEngine
│   ├─ RuleStrategy（候选评分）
│   ├─ FixedStrategy
│   └─ LegacyMCTSStrategy（适配器）
├── TyploreEngine
│   ├─ 学习行动执行
│   └─ 独立测验执行（assessment_only）
├── StateEngine（唯一状态写入口、单事务）
├── LearningMemoryService（L1/L2/L3 → L0 引用）
└── TyploreStore / SQLite schema 4
    ├─ 原 V6 学生与轨迹表
    ├─ 教材来源与迁移辅助表
    ├─ decision_records / diagnosis_records
    └─ memory_records
```

## 不变量

1. `learning_events`、`assessments`、`state_transitions`、`state_snapshots`、决策、诊断和记忆只追加。
2. 诊断、候选策略和记忆不能绕过 StateEngine 修改学生知识状态。
3. 独立测验与学习反馈分开；测验后的讲解是另一条事件。
4. 数据来源只有 `real/simulated/inferred/self_reported`，不得混写。
5. 知识图在写入边界检查自依赖、缺失前置与环。
6. 模型接口只提交候选，不直接写权威事实。

## 模块边界

- `knowledge/` 只管理教材身份、结构与材料。
- `diagnosis/` 只估计缺口，不制定学习路线。
- `intelligence/` 只根据输入状态产生候选行动。
- `engine/` 负责执行并把结果交给 StateEngine。
- `memory/` 只保存可追溯到原始事件的分层摘要。
