# V12.1 模型学生接口与重复性报告

## 1. 模型学生接口

新增 `ModelBackedStudentSolver`：

```text
PublicQuestion
→ 仅公开题干、选项、题型、难度的消息
→ OpenAI 兼容或 Ollama 模型
→ StudentAnswerDraft
```

模型请求不包含 expected_answer、rubric、distractor_errors 或 API Key。模型输出
必须包含答案、解释、至少一个推导步骤和置信度，否则按失败关闭，不生成学生答案。

模型输出标记：

```text
data_origin = simulated
generation_source = model_generated
model_version = provider:model
prompt_hash = SHA-256
```

这里的 simulated 表示“模型扮演的模拟学生”，不是真实学生数据；模型引擎版本通过
`model_versions` 记录，事件和 cycle 均可追溯。

模型配置复用现有“系统设置”中的 `llm_provider`，未复制新的密钥存储。

## 2. 重复实验

新增 `run_repeated_experiments()`，默认可对 A/B/C 运行多次并汇总：

- 成功次数。
- 比例。
- Wilson 95% 区间。
- 每个重复的独立 run id 和种子。

当前离线确定性求解器重复 3 次：

```text
A 行动差异率：1.000
B 错误纠正率：1.000
C 迁移正确率：1.000
```

这些区间只表示当前确定性模拟流程重复运行的稳定性，不表示真实学生总体概率。

## 3. 测试结果

新增 6 项测试：

1. 模型学生只收到公开载荷，提示中不含答案、rubric、错误映射、密钥。
2. 模型生成错误答案后仍由独立评估器判定 concept 错误。
3. 非法模型答案失败关闭，不提交状态。
4. 复用已有 DeepSeek/Ollama 设置且脱敏显示不泄露密钥。
5. 三项实验重复运行的确定性汇总。
6. 报告写入重复性统计。

完整测试：

```text
Ran 114 tests
OK
```

## 4. 未执行项

当前环境没有在测试中向真实 DeepSeek/OpenAI 服务发送付费请求，因此：

- 模型接口请求构造：PASS（通过注入 transport）。
- 模型返回 JSON 验证：PASS。
- 公开题防泄漏边界：PASS。
- 真实网络 API 调用与延迟：NOT TESTED。

需要用户先在系统设置保存有效的 DeepSeek/Ollama 配置，再显式运行模型学生任务。
