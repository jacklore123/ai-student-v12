# Typlore V10 统一引擎架构

```text
V10 界面（保留 V9 外观）
          |
          v
    TyploreEngine
      |       |       |
      v       v       v
StateEngine DecisionEngine TrajectoryService
      |       |             |
      v       v             v
 Unify State LearningAction TyploreStore
                  |
                  v
       StudentCore / Memory / Planner / legacy MCTS adapter
```

TyploreEngine 是唯一完整学习循环入口：

```text
读取统一状态 → 决策 → 执行 → 事件 → 评估 → 状态转移 → 快照 → 下一次决策
```

`AIStudentEngine` 只保留为经典兼容工作台和策略算法来源，不再作为 V10 主流程中的第二个长期学生状态。
