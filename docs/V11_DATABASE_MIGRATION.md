# V11 数据库迁移说明

## 版本

V11 使用 SQLite schema 4。原有 V6/V7/V10 数据库为 schema 2 或 3，升级只增加表、索引、触发器和兼容性支撑，不删除或重命名旧表。

## 新增结构

- `knowledge_sources`
- `knowledge_chapters`
- `knowledge_point_sources`
- `knowledge_edges`
- `learning_materials`
- `decision_records`
- `memory_records`
- `diagnosis_records`

决策、记忆、诊断以及原有事件/评估/转移/快照使用追加写入触发器，禁止通过普通 UPDATE/DELETE 改写证据。知识图与来源表可通过受控 API 幂等登记。

## 自动升级

`TyploreStore` 打开旧库时：

1. 读取 `PRAGMA user_version`。
2. 在执行新 schema 前，用 SQLite `VACUUM INTO` 创建 `.pre_v2.bak` 或 `.pre_v3.bak`。
3. 幂等创建新表和旧列。
4. 将版本更新为 4。

任何原有学生、学习事件、评估、转移和快照均不修改。

## 显式迁移

```powershell
python -X utf8 tools\migrate_v10_to_v11.py "F:\旧路径\typlore.db" --target "F:\ai学生\V11\数据\v6\typlore.db"
```

迁移器会：

1. 若源与目标不同则先复制目标。
2. 创建带时间戳的 `.pre_v11.*.bak`。
3. 统计升级前所有已有表的行数。
4. 调用当前存储初始化器。
5. 若任何旧表行数变化立即报错。

## 回滚

停止程序后，关闭所有数据库连接，将 `.pre_v3.bak`、`.pre_v2.bak` 或 `.pre_v11.*.bak` 复制为新的数据库文件即可恢复升级前状态。不要直接删除 `.db-wal` 或 `.db-shm`；应在程序关闭后操作备份。

## 已测试

- schema 2/3 升级到 4。
- 升级前备份存在。
- 学生、事件、评估、知识点、转移、快照行数保持不变。
- 升级后新表可写，关闭并重启后数据仍存在。
