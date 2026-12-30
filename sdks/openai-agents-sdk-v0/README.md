# OpenAI Agents SDK v0 的 Python Runner

```bash
cd sdks/openai-agents-sdk-v0
uv sync --locked
uv run --locked python main.py --mock_llm
```

[main.py](./main.py) 把[模型](../../shared/openai_agents_v0/components.py)和[打印查询记录的回调](../../shared/openai_agents_v0/cli.py)传给 [`run_order_agent()`](./agent.py)。这里调用 `Runner.run()`，设置 `max_turns=6` 并关闭跟踪上传，最后读取 `result.final_output`。

[模拟模型](../../shared/openai_agents_v0/mock.py)会检查下一轮请求中的原始调用和工具结果。三次提问应分别得到 **428 元**、`ORDER_NOT_FOUND` 和 `INVALID_ORDER_ID`。想在工具执行前拿到整批调用，见 [v0 手写循环](../../frameworks/openai-agents-sdk/)。

[配置真实模型](../../docs/running.md#配置-deepseek)
