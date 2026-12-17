# V9 → V10 数据迁移

V10 沿用 SQLite schema v3，不删除表、不改字段名。

迁移工具：

```text
python tools/migrate_v9_to_v10.py "F:\ai学生\V9\数据\v6\typlore.db"
```

迁移会先创建 `.pre_v10.时间戳.bak` 备份，记录每张表迁移前后行数，校验 schema 和行数不变。
