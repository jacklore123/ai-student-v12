# Typlore V12：V11 工程审计报告

## 1. 结论

V11 的统一状态、SQLite 证据账本、事务、知识图和规则候选是可复用基础，但“自主答题”不能仅由外部传入 `outcome` 来证明。V12 必须在独立目录增加学生作答、公开题隔离、独立评分、多维证据、错误记忆与策略效果。

## 2. 审计发现

### 2.1 外部 outcome 依赖

`TyploreEngine.execute_action(outcome=...)` 和 `run_independent_assessment(outcome=...)` 接受外部结果并直接映射分数。V11.2 的 coordinator 已能保存题目并调用评分器，但其 Question 同时包含 expected_answer 和 rubric，公开给求解器会泄漏评分秘密。

V12 处理：PublicQuestion 与 EvaluationSpec 分离；学生求解器只接收公开题；evaluator 在答案冻结后读取评分规格。

### 2.2 教材导入

V11 `ContentIngestor` 最初只返回内存文档，`ingest_material()` 只登记来源，不自动产生章节、知识点和题目。后续 V11.2 已保留文本/页/幻灯片分段。

V12 处理：明确区分来源登记、文本分段、synthetic_demo LearningUnit、训练题、评估题和迁移题，不伪造真实教材页码。

### 2.3 前置图不一致

旧 RuleStrategy 只读取 `prerequisites_json`，图校验同时读取依赖边。V11.2 已增加 CourseGraphService 合并去重；V12 保留。

### 2.4 未知知识点静默回退

旧 `TyploreEngine._resolve_knowledge()` 对不存在的非空知识点 ID 会回退到课程第一个知识点，可能把错误记录记到错误知识点。

V12 修复：非空未知 ID 明确抛出 `ValueError`；V12 题库未知 ID 抛出 `LookupError`。失败时不产生事件。

### 2.5 单一 mastery 不足

V11 `knowledge_states` 主要提供单一 mastery 和有限 understanding/application/transfer 字段，不能单独表示七个维度及证据数量、稳定掌握阶段。

V12 处理：在不改 schema 4 的前提下，新增版本化多维画像，持久化于 `app_settings` JSON；每次更新引用具体 assessment/evidence ID。

### 2.6 错误信息不足

V11 错误类型较粗，错误历史主要从 assessments 临时聚合，缺少反复出现、纠错状态和新题验证。

V12 处理：增加细分错误诊断、错误记忆、策略历史和策略效果，重启后仍恢复。

## 3. 可复用模块

- TyploreStore：事务、WAL、事件与快照。
- StateEngine / TyploreEngine：统一状态写入。
- KnowledgeEngine / CourseGraphService：课程图。
- DiagnosisEngine：证据诊断。
- DecisionEngine：候选和淘汰记录。
- DeterministicGrader：确定性物理题评分基础。
- V11 UI：不重写。

## 4. V12 新增最小模块

- `v12/models.py`：Question、StudentResponse、GradingResult、LearningEvidence。
- `v12/learning_unit.py`：加速度 LearningUnit。
- `v12/knowledge_profile.py`：七维证据状态。
- `v12/error_diagnosis.py`：细粒度错误。
- `v12/memory.py`：ErrorMemory、StrategyHistory。
- `v12/strategy.py`：证据驱动规则策略。
- `v12/acceleration_engine.py`：完整流程。
- `v12/full_experiments.py`：任务书 A/B/C。

## 5. 兼容与数据风险

- V12 是独立目录，不覆盖 V11。
- schema 保持 4，无破坏性迁移。
- 结构化 JSON 的新字段带 schema_version。
- 兼容旧数据，未知数据不自动标成真实或已掌握。
- 主要风险是 JSON 状态查询不如关系表高效；规模化前需 schema 5 迁移方案。
