# Typlore V12 测试报告

## 最终完整回归

```text
python -X utf8 -m unittest discover -s tests
Ran 127 tests
OK
```

通过率 127/127。

## 任务书测试映射

1. 学生独立生成答案：通过离线求解器与模型接口公开载荷测试验证。
2. 学生答案持久化：评估证据和 V12 cycle 保存原始答案与推导。
3. 评分器不读取掌握度：评估器接口与源码依赖检查。
4. 学生无法提前读取标准答案：PublicQuestion 和 pending task 禁止字段检查。
5. 不同答案不同评分：correct、concept、formula、calculation 测试。
6. 错误答案触发细分错误：velocity_acceleration_confusion 等。
7. 错误影响策略：九类错误映射到 explain/derive/example/practice/diagnose。
8. 新证据改变多维状态：七维画像更新和重开恢复测试。
9. 未验证不能稳定掌握：无证据初始状态、单证据 touched 测试。
10. 未知知识点 ID：V12 题库和 TyploreEngine 均明确失败，无事件。
11. 错误记忆重启恢复：通过。
12. 新题验证纠错：独立 pre/post 题号不同且 post correct。
13. 迁移题非重复：训练/迁移/延迟三题 ID、题干、选项均不同。
14. simulated/inferred 区分：cycle 证据检查。
15. V11 原测试：原 95 项全部继续通过。

## 新增任务书验收测试

`tests/test_v12_taskbook.py` 13 项，覆盖版本合同、LearningUnit、多维状态、错误记忆、策略选择、完整流程、未知 ID、三实验与数据来源。

## 其他验证

```text
compileall：PASS
ai学生V12.py --version：AI学生 V12.0.0
ai学生V12.py --selftest-v12：6 项 PASS
ai学生V12.py --smoke：退出码 0
```

模型真实网络调用与真实学生实验为 NOT TESTED。
