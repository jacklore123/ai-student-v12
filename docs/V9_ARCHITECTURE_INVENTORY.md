# V9 双引擎架构清单

## 旧引擎有效能力

- `ai_student_legacy.AIStudentEngine`：五维认知、注意力/疲劳/保持率、4380 天模拟。
- `MCTSPlanner`：克隆学生状态上的 MCTS 推演。
- `SkillState / ErrorRecord / LearningEpisode`：九字、错误、学习闭环。
- `DataVault`：逐日档案、CSV/JSONL、报告。
- 九字秘法、教材投喂、视频/摄像头观察。

## 新引擎有效能力

- `TyploreStore`：SQLite v3、事务、迁移和不可变证据。
- `StateEngine`：统一事件、评估、转移、快照和当前状态。
- `LearningPlanner`：规则学习建议。
- `TrajectoryService`：历史查询、对比和重算。
- `MultimodalDatasetImporter`、`ContentIngestor`、`MentorService`。

## 状态冲突

V9 同时持有 `AIStudentEngine.student/sim/dims/skills` 和 SQLite `student_states/knowledge_states`。旧模拟通过 Bridge 同步到数据库，但数据库中的学习结果不能驱动旧引擎下一次动作。

## V10 决策

- 保留旧引擎作为可选策略和高级兼容工作台。
- 新主流程使用 `TyploreEngine`，唯一权威状态是 `TyploreStore + StateEngine`。
- 旧 MCTS 通过 `LegacyMCTSStrategy` 读取统一状态，返回统一 `LearningAction`。
- 旧引擎的独立持久状态不再参与 V10 主学习循环。
