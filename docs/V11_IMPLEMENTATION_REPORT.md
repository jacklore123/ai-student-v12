# Typlore V11 实施报告

日期：2026-12-17

## 1. 实施范围

本阶段在独立的 `F:\ai学生\V11` 中完成七项补全，没有覆盖 V10 源码，也没有删除 V5/V6/V9/V10 兼容目录和数据。SQLite 仍为唯一权威学生状态存储。

## 2. 七项能力与实现位置

| 能力 | 实现 | 验证重点 |
|---|---|---|
| 教材来源与材料 | `knowledge/engine.py`、`storage/schema.sql`、`storage/database.py` | 版本、SHA-256、页码、引文、章节、例题、练习、图像材料 |
| 依赖图校验 | `KnowledgeEngine.add_knowledge_point/add_edge/validate_graph` | 缺失前置回滚、自依赖拒绝、环拒绝、MVP DAG 通过 |
| 独立诊断 | `diagnosis/engine.py` | 只读估计、评估 ID、来源、置信度、错误分类、可追加保存 |
| 决策持久化 | `intelligence/strategies/rule_strategy.py`、`decision_engine.py` | 完整候选行动、分数组成、选中/淘汰原因、策略版本 |
| 测验分流 | `StateEngine.record_learning`、`TyploreEngine.run_independent_assessment` | 独立测验不改变掌握度、认知状态、记忆强度和学习天数 |
| 长期记忆 | `memory/service.py`、`memory_records` | L0 引用、L1/L2/L3、证据校验、版本替代、不删除旧总结 |
| UI 信息接入 | `ui/v11_app.py` | 保留界面结构和导入入口，增加诊断/记忆摘要与来源登记 |

## 3. 关键数据关系

- `knowledge_sources` 记录教材身份；`knowledge_chapters` 记录章节；`knowledge_point_sources` 把知识点锚定到来源与页码。
- `knowledge_edges` 和 `knowledge_points.prerequisites_json` 都参与图校验，任一处出现缺失前置或环都会阻止提交。
- `diagnosis_records` 保存一次推断结果，不能反向修改 `student_states`。
- `decision_records` 保存策略当时看到的上下文和候选，不充当学生状态。
- `learning_events` 与 `assessments` 是 L0 原始证据。L1—L3 的 `evidence_ids_json` 必须最终包含原始学习事件 ID。
- 状态更新仍由 `StateEngine.record_learning()` 在一个事务中写事件、评估、状态转移、快照和当前状态。

## 4. UI 与旧功能

- 保持现有左侧导航、主工作区、浅色卡片、蓝色主操作和九字/成长页面。
- AI 学生页面只追加诊断、置信度解释、证据数量和 L0—L3 数量。
- 原教材导入入口保留；V11 覆盖后的同一入口会登记来源哈希和待解析模态。
- V5 兼容内核、V10 引擎、MCTS 适配器、4380 天模拟、九字界面、模型 API 设置均未删除。

## 5. 诚实限制

1. 当前没有自动把任意教材转换为高准确率知识图。结构化 API、校验和人工审核边界已建立，模型提取仍需真实 Provider 与审核工作流。
2. 扫描 PDF OCR、视频/图像内容理解和摄像头自动观察仍是后续集成工作，不能把“已登记模态”当作“已经理解图像”。
3. 诊断和规则权重是透明基线，不是经真实学生数据校准的心理测量模型。
4. 所有实验和模拟仍保留 `simulated`，模型提取仍为 `inferred`，不会自动改成 `real`。
