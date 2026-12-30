# Google ADK 的 Runner 事件流

```bash
cd sdks/google-adk
uv sync --locked
uv run --locked python main.py --mock_llm
```

[`Runner.run_async()`](./agent.py) 每次提问最多调用模型 6 次。**一次模型回复可以产生多个事件**，包括多次工具调用和结果。Runner 负责查单，读到调用事件时再执行工具会重复查询。

- 离线运行时，[模拟模型](../../shared/google_adk/mock.py)核对四笔查询，[checks.py](./checks.py) 检查最终事件中的 428 元合计和截断处理。终端只打印检查结论。
- [真实提问](../../docs/running.md#配置-deepseek)时，[main.py](./main.py) 逐个展示工具调用和结果，通过 `is_final_response()` 提取答案。每次启动都创建新的内存会话。

要自己维护 `request.contents`，见[手写循环](../../frameworks/google-adk/)。
