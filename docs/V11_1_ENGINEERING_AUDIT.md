# Typlore V11 第一阶段工程稳定性审计与修复报告

日期：2026-12-17

## 1. 审计范围

本次只审计以下现有链路，没有新增学习功能、没有修改界面、没有修改数据库
schema，也没有重新构建单文件或 EXE：

- 入口与引擎：`ai学生V11.py`、`TyploreEngine`。
- 状态：`UnifiedStudentState`、`StateEngine`、`student_states`。
- 证据：`learning_events`、`assessments`、`state_transitions`。
- 历史：`state_snapshots`、`recompute_state()`、`TrajectoryService`。
- 存储：`TyploreStore.atomic()`、SQLite WAL、schema 4。
- 回归：V5—V11 现有测试与旧库兼容测试。

所有新增测试均使用 `tempfile.TemporaryDirectory()` 创建独立 SQLite 数据库，
没有读取或修改用户学习数据库。

## 2. B1 历史重放的审计结论

### 已经可靠的部分

现有 `recompute_state()` 每次都从最早的可靠初始快照建立独立的诊断状态：

- 不更新 `student_states` 当前状态。
- 不追加 `state_transitions`。
- 不修改原始 `learning_events` 或 `assessments`。
- 使用固定事件排序 `(timestamp, event_id)`。
- 持久化重算时只追加 `source=state_engine_recompute` 的快照。

重复重放一次、三次，以及关闭并重新打开数据库后重放，得到完全相同的状态。
这部分已由新测试证明，不需要重写。

### 问题 B1-1：独立测验在历史重放中被误算成学习增益

**现象**

V11 实时写入已经区分学习反馈和 `assessment_only` 独立测验。实时状态在独立
测验后不增加掌握度，但旧 `recompute_state()` 只检查评估是否有数值分数，
没有读取事件中的 `assessment_only`。因此一次只答对、从未学习的独立测验，
在历史重放中会生成 `k1.mastery=0.45`。

**根本原因**

实时写入路径有 `update_knowledge=False`，但历史重放路径没有读取同一语义。
两条路径使用了不同的“是否属于学习增益”规则。

**修复**

`StateEngine.recompute_state()` 在应用评估前检查：

- `event.observation["assessment_only"]`
- `event.input["assessment_only"]`

显式独立测验仍计入历史事件总数，但不计入用于知识重算的评估数量，也不产生
掌握度增量。测验后的讲解仍是另一条普通学习事件，会正常重算。

**验证结果**

```text
修复前：replayed_events=1，replayed_assessments=1，knowledge_state 出现 k1
修复后：replayed_events=1，replayed_assessments=0，knowledge_state={}
```

### 问题 B1-2：重算算法版本文档不准确

重算使用独立的固定步长知识算法，却在返回结果中写成实时
`STATE_ENGINE_VERSION`。两个算法语义不同，不能共用一个版本标签。

**修复**

继续完成完整状态重放后，返回 `STATE_REPLAY_VERSION="typlore-state-replay/2"`。实时写入仍使用
`typlore-state-engine/6.1`，快照仍以 `state_engine_recompute` 来源区分。

### 问题 B1-3：重放可能把事后转移快照误当初始基准

**现象**

历史导入或测试数据中的事件时间可能早于程序当前时间。初始快照使用程序创建
时间，而第一次学习后的转移快照使用事件时间，因此按快照时间排序时，转移
快照可能排在初始快照之前。旧 `_recompute_baseline()` 会把它误当基准，随后
再次重放同一事件，造成认知、日计数和记忆增量重复累计。

专项对照测试中，实时引擎执行“正确练习→错误练习→休息”后：

```text
current_day=3
memory_strength=0.97
fatigue≈0.0533
attention=0.85
```

修复前重放从头再次应用第一个已包含在快照中的事件，日计数、动机、困惑和
疲劳均与实时状态不一致。

**根本原因**

“快照时间 ≤ 重算时间”不能证明该快照是事件发生前的基准。状态转移快照是
事件后的结果；重算快照也是派生结果，两者都不应作为历史事件重放的初始条目。

**修复**

- 只使用最早的不可变 `state_engine_initial` 作为元数据基准。
- 绝不把 `state_transition` 或 `state_engine_recompute` 当初始基准。
- 从初始基准重放时清空知识投影并把 `current_day` 设为 0，然后只按事件累计。
- 没有初始快照时，从学生原始元数据构建空基准，不读取当前状态。

**完整状态重放**

`typlore-state-replay/2` 现在按事件重建：

- 学习状态：科目、主题、活动和学习阶段。
- 认知状态：注意力、疲劳、动机、困惑及其证据来源。
- 日计数与 `memory_strength`。
- 休息对疲劳和注意力的规则效果。
- 独立测验只修改当前活动上下文，不产生学习增益。

所有增量都从初始基准开始，每个事件只应用一次。知识掌握度继续采用单独
版本化的固定步长诊断算法；没有修改实时自适应掌握度公式，也没有把两个算法
伪装成相同结果。

## 3. B2 状态更新与事务一致性

### 已经可靠的部分

正常学习事务保持以下统一入口：

```text
StateEngine.record_learning()
  BEGIN IMMEDIATE
  → 确保当前状态
  → 写 learning_event
  → 写 assessment / 更新知识投影
  → 构建 after_state 并更新认知
  → 写 state_transition
  → 写 state_snapshot 与 current_state
  COMMIT
```

外层 `TyploreStore.atomic()` 使用可重入深度。内层写入只加入同一个事务。
在写出状态转移之后、写状态快照时注入异常，外层事务会回滚事件、评估、转移、
快照、当前状态和知识投影。该故障注入测试通过。

### 问题 B2-1：并发首次初始化存在“检查后写入”竞态

**现象**

两个独立 SQLite 连接第一次同时写入同一学生时，都可能在事务外看到“尚无状态”。
随后两边各自创建 `state_engine_initial`。较慢的一个初始空状态可能在另一个
真实学习事务提交后才写入，覆盖已经提交的 `current_day` 等字段。

修复前重复观察到的数据：

```text
learning_events:       2
assessments:           2
state_transitions:     2
每个转移 before→after: 0→1，两个事务都从旧状态开始
state_engine_initial:  2
当前 current_day:      1（应为 2）
```

事件没有丢失，但状态增量发生丢失，这正是 B2 要阻止的情况。

**根本原因**

`StateEngine.ensure_state()` 先在事务外读取当前状态，再在另一个事务中写初始
快照。`get_current_state → write_state_snapshot` 之间没有写锁保护。

**修复**

把“学生与当前状态检查、构建初始状态、写初始快照并设为当前”全部放入
`with self.store.atomic()`。`atomic()` 最外层使用 `BEGIN IMMEDIATE`，所以：

- 第一个连接建立唯一初始快照并提交。
- 第二个连接获得写锁后重新读取，看到已存在状态并直接返回。
- 后续学习事务依次读取前一个已提交状态。

**验证结果**

```text
两个连接同时开始
learning_events=2
assessments=2
state_transitions=2
初始快照=1
当前 current_day=2
knowledge_states.attempts=2
correct_count=1，error_count=1
提交序转移：0→1，1→2
并发期间第三个连接持续读取：无锁错误，state_version 单调不倒退
```

并发测试连续执行 10 次全部通过。

## 4. `next_actions` 的定位

`StateEngine.next_actions()` 原逻辑和返回值保持不变。函数文档已明确标注：
它是保留下来的“到期复习 + 低掌握度项目”启发式列表，不是
`DecisionEngine`，不比较候选动态评分，也不是真正反馈驱动的 LearningPlanner。

## 5. 修改文件

源代码：

- `ai_student/services/state_engine.py`
- `ai_student/engine/typlore_engine.py`（新事件额外记录已解析主题，旧事件使用
  知识点目录回退，便于精确恢复学习上下文）

新增自动化测试：

- `tests/test_v11_1_stability.py`

文档：

- `docs/V11_1_ENGINEERING_AUDIT.md`
- `docs/V11_TEST_REPORT.md`（补充 V11.1 结果）

未修改：

- `ai_student/storage/schema.sql`
- `ai_student/storage/database.py`
- UI 模块
- V5—V10 兼容内核
- 单文件程序与桌面 EXE

## 6. 测试结果

新增 5 项专项测试全部通过：

1. 同一批历史事件重放一次、三次，以及重启数据库后结果一致。
2. 独立测验事件不进入学习增益重算。
3. 状态转移写入之后注入异常，所有相关写操作一起回滚。
4. 两个独立连接并发学习，不丢事件、评估、转移或状态增量。
5. 实时引擎完整状态与历史重放对照：认知、学习状态、记忆强度和日计数一致。

完整回归结果：

```text
python -X utf8 -m unittest discover -s tests
Ran 81 tests in 11.127s
OK
```

通过率：81/81，100%。

另外：

- `compileall`：通过。
- `python ai学生V11.py --selftest-v11`：五项通过。
- 原有 V5、V6、V7.1、V10 及 V11 测试继续通过。

## 7. 数据库兼容与数据安全

- 数据库 schema 仍为 4，没有迁移，没有新增或删除表、列、索引、触发器。
- 已有数据库不需要停机迁移。
- 旧 schema 2/3 自动备份和升级逻辑没有改动。
- 原始事件、评估、快照仍只追加。
- 全部新测试只使用临时数据库。
- 稳定性修复完成后，按项目负责人要求重新生成了单文件与 EXE，并放入新的
  `F:\AI学生V11_工程稳定版` 目录；原 `F:\AI学生V11` 目录保持不变。

## 8. 尚未解决的问题

1. `recompute_state()` 的知识掌握度仍采用独立固定步长算法，不声称与实时自适应
   步长逐字段完全相等；认知、学习状态、记忆强度和日计数已经完整重放。
   通用 `StateEngine.record_learning()` 调用者传入的自定义 `mutate_after`
   回调无法从事件反推，完整动作重放当前只覆盖 TyploreEngine 自身规则。
2. 两个并发调用者若携带不同且乱序的事件时间戳，数据库按提交顺序更新状态；
   当前保证不丢增量，但尚未提供跨调用者的全局时间排序或冲突拒绝协议。
3. `next_actions()` 仍是简单启发式，不是反馈驱动 LearningPlanner。
4. 规则权重、认知增量与遗忘参数仍未经真实学生数据校准。

## 9. 下一阶段建议

本次两阶段稳定化已经完成。后续可继续：

- 在获得真实数据依据后再决定是否统一知识重算与实时算法；
- 明确同一学生并发写入的因果顺序、幂等键和冲突策略；
- 在规则基线稳定后，再建设真正读取历史错误和延迟保持证据的 LearningPlanner。
