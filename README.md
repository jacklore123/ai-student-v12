# Typlore AI学生 V12

V12 在独立目录中验证高中物理“加速度”知识点的自主学习闭环。V11 原目录和历史文档均保留。

## Windows 初学者启动

```powershell
cd "F:\ai学生\V12"
python ai学生V12.py
```

也可以运行交付文件夹中的 `AI学生V12.exe`。

## 自检

```powershell
python -X utf8 ai学生V12.py --version
python -X utf8 ai学生V12.py --selftest-v12
python -X utf8 ai学生V12.py --smoke
```

## 全部测试

```powershell
python -X utf8 -m unittest discover -s tests -v
```

当前结果：127 项全部通过。

## 任务书三项完整实验

```powershell
python -X utf8 tools\run_v12_full_experiments.py --output reports\v12_full
```

输出 `v12_full_experiments.json` 和 `v12_full_experiment_report.md`。

## 核心模块

```text
ai_student/v12/
  models.py                 版本化答题/评分/证据合同
  learning_unit.py          加速度 LearningUnit
  bank.py                   公开题与私有评分规格
  solver.py                 离线模拟学生
  model_solver.py           可选真实模型学生
  evaluator.py              独立评估
  error_diagnosis.py        九类细分错误
  knowledge_profile.py      七维知识状态
  memory.py                 错误记忆与策略效果
  strategy.py               证据驱动规则策略
  acceleration_engine.py    完整流程
  full_experiments.py       任务书 A/B/C
```

## 数据说明

当前学习单元、题目、答案与自动化实验全部为 `simulated/synthetic_demo`。确定性评分和规则诊断为推断方法。没有使用真实学生数据，也没有把合成结果标为真实效果。

详细文档：

- [V11 审计](docs/V12_V11_AUDIT.md)
- [V12 架构](docs/V12_ARCHITECTURE.md)
- [实施报告](docs/V12_IMPLEMENTATION_REPORT.md)
- [测试报告](docs/V12_TEST_REPORT.md)
- [已知问题](docs/V12_KNOWN_ISSUES.md)
