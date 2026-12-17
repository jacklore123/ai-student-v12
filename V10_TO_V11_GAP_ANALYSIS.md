# V10 到 V11 差距分析

| 领域 | V10 已有 | V10 缺口 | V11 处理 |
|---|---|---|---|
| 学生状态 | UnifiedStudentState、StateEngine、事务事件链 | 来源、诊断与记忆证据关联不足 | 保持状态引擎单写入口，新增只追加诊断/决策/记忆 |
| 教材 | ContentIngestor 可读多种文件 | 未持久化版本、哈希、页码和章节关系 | 新增来源、章节、锚点、材料表与 KnowledgeEngine |
| 知识图 | knowledge_points 可存前置 JSON | 写入边界未统一拒绝环与缺失前置 | 知识 API 在事务内校验并回滚无效修改 |
| 诊断 | 状态投影、错误评估、AI 报告 | 缺独立诊断边界与证据 ID 结果 | DiagnosisEngine 只读估计并可选保存 |
| 规划 | Rule/Fixed/MCTS、LearningAction | 只保存最终行动，缺完整候选评分 | RuleStrategy 生成候选，DecisionEngine 持久化全部依据 |
| 测验 | 学习和测试共用 Assessment 更新 | 测验可能被当作学习增益 | assessment_only 冻结知识、认知、记忆和天数 |
| 记忆 | MemoryState 名单与事件轨迹 | 无 L0—L3 摘要版本和证据校验 | LearningMemoryService 与 memory_records |
| 界面 | V9/V10 清晰工作台 | 新数据没有展示 | V11App 只追加诊断、记忆摘要和来源导入登记 |

## 不变项

- SQLite 是唯一权威状态存储。
- 学习写入继续通过 `StateEngine.record_learning()` 原子事务。
- 旧算法、V5 兼容桥、4380 天模拟和 MCTS 适配器保留。
- 不把模拟、模型推断或自述转换成真实数据。
