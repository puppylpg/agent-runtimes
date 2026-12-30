# 用 Google ADK 维护多轮请求

```bash
cd frameworks/google-adk
uv sync --locked
uv run --locked python -m framework.main --mock_llm
uv run --locked python -m demo.main --mock_llm
```

在 [`run_order_agent()`](./framework/loop.py) 里观察 `LlmRequest` 的两个字段。

- `tools_dict` 由 `append_tools([FunctionTool(get_order)])` 填充。应用按名称取出工具，调用 `tool.run_async()`。
- `contents` 先保存模型的完整回复，再把同一轮所有 `FunctionResponse` 放进一条 `Content`。每份结果都带有原调用 ID，下一次 `generate_content_async()` 就能区分同名调用。

ADK 2.15.1 的 [OpenAILlm](https://github.com/google/adk-python/blob/v2.15.1/src/google/adk/integrations/openai/_openai_llm.py) 未直接开放 `extra_body`，因此由 [DeepSeekClient](../../shared/google_adk/model.py) 在发送前关闭思考模式。

[模拟模型](../../shared/google_adk/mock.py)一次要求查四笔订单，包含未知订单和非法编号。[离线检查](./checks.py)还会验证重复 ID、输出截断和调用上限。想把这些步骤交给 ADK，见 [`Runner.run_async()` 示例](../../sdks/google-adk/)。

## 从业务端提问

[订单客户端](./custom_sdk/client.py)允许在同一连接上多次提问，每个 `ask()` 都有独立的历史和查询记录。超过调用上限时，`OrderAgentError.code` 为 `"limit"`。下例使用[真实模型配置](../../docs/running.md#配置-deepseek)。

```python
from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest


async def query(question: str) -> str:
    async with OrderAgentClient(OrderAgentConfig.from_env()) as client:
        result = await client.ask(OrderRequest(question=question))
        return result.answer
```

[业务 demo](./demo/main.py) 在真实提问时还会逐条展示 `result.tool_calls`。
