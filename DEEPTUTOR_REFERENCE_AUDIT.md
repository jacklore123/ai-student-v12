# DeepTutor 参考审计

审计日期：2026-12-17。对象为 `jacklore123/DeepTutor` 的 `main` 分支。以下结论来自读取源码，不以 README 代替实现证据。

## 1. `deeptutor/book`

- `models.py` 中的 `BookInputs`、`SourceAnchor`、`Chapter`、`ConceptNode`、`ConceptEdge`、`SourceChunk`、`Block`、`Book` 建立了“原始输入—来源锚点—章节—概念图—内容块”的对象关系。
- 适合 Typlore：来源锚点、章节与概念边应进入持久化模型，而不是只存一段长文本。
- 不适合直接复制：DeepTutor 的 Book 同时承担生成式内容编排，Typlore 当前阶段只需要教材来源、知识图与学习材料，不应因此重写 UI 或引入其生成书系统。
- Typlore 适配：`KnowledgeEngine` 只保存经过程序校验的结构；模型只能提出候选并被标为 `inferred/unreviewed`。

## 2. `deeptutor/learning`

- `models.py::QuizAttempt/ErrorRecord/RepetitionState/ReviewTask` 将答题、错误状态和间隔复习分开建模。
- `mastery.py::compute_mastery` 是近期正确率加权并带证据数量上限的简单策略，不是通用心理测量模型。
- `service.py::grade_and_record` 把答题记录、掌握度、间隔复习队列放在同一服务流程中。
- `policy.py::next_objective` 优先处理待回答问题和到期复习，然后按模块顺序选择未达标目标；它并非根据完整学生状态评分候选行动。
- 适合 Typlore：错误重试历史、题型门槛、到期复习优先、服务入口统一。
- 不应直接采用：把最近正确率直接叫“掌握度”，以及把所有测验尝试统一累加。Typlore 还需区分学习反馈与无反馈独立测验，并保留 `real/simulated/inferred`。

## 3. `deeptutor/knowledge`

- `manager.py` 主要管理知识库生命周期、文档装载、检索与进度；它解决的是检索增强，不自动等于可靠的教材语义图。
- 适合 Typlore：统一内容入口和来源登记。
- 不应直接替代：Typlore 的 `knowledge_points`、前置关系、材料来源和知识状态投影。向量检索可作为未来证据召回，不应成为掌握度事实来源。

## 4. `deeptutor/services/memory`

- `document.py/store.py` 区分长期记忆实体和文档存储。
- `consolidator/references.py` 强调 L2 条目引用原始 trace；但它明确把 L3 当作文本综合层，并令 L3 的引用检测返回空集合。
- `consolidator/guards.py` 对长期记忆采用客观性约束，防止模型写入心理诊断式断言。
- 适合 Typlore：摘要要有原始引用、合并/去重应由独立步骤完成、长期总结需限制主观断言。
- 不能照搬：Typlore 的 L3 也必须保留最终可追溯到原始学习事件 ID 的路径；不能因为“高层摘要”就失去证据链。

## 5. `deeptutor/capabilities/mastery`

- 提供“先提问、再根据回答更新”的能力闭环和工具边界，提示问题不等于学习完成。
- 适合 Typlore：诊断与决策分离，诊断只基于证据。
- 不应复制：面向聊天导师的工具循环、外部提示词组织和独立进度存储。

## 总结

DeepTutor 值得吸收的是对象建模、证据化学习记录、错误/复习调度、统一答题入口和分层记忆约束。Typlore 应保留学生中心、统一 SQLite 账本、来源类型隔离、可解释规则规划、4380 天轨迹和现有界面，不复制其完整产品形态。
