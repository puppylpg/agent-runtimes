# 用 OpenAI Agents SDK v0 手写循环

```bash
cd frameworks/openai-agents-sdk
uv sync --locked
uv run --locked python -m framework.main --mock_llm
uv run --locked python -m demo.main --mock_llm
uv run --locked python -m unittest discover -v
```

## 在哪里改工具调度

在 [`run_loop()`](./framework/loop.py) 的 `model.get_response()` 之后打断点。此时 `response.output` 已包含两次 `function_call`，工具还没执行。如果要合并查询，可以在这里收集订单号。

1. 用 `response.to_input_items()` 把原始调用保存在 `history` 中。
2. 检查工具名和 `call_id`，通过 `tool.on_invoke_tool()` 调用 [`@function_tool` 注册的函数](../../shared/openai_agents_v0/components.py)。
3. 用 `ItemHelpers.tool_call_output_item()` 为每个调用追加对应的结果。只回填结果会丢失调用记录。

对照 [`Runner.run()` 示例](../../sdks/openai-agents-sdk-v0/)，这两种写法都使用 [`openai-agents==0.26.1`](./pyproject.toml)，Python 导入名为 `agents`。

## 读取业务结果

[业务 demo](./demo/main.py) 通过 [`OrderAgentClient`](./custom_sdk/client.py) 获取回答和查询记录。下例使用[真实模型配置](../../docs/running.md#配置-deepseek)。

```python
from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest

async def query(question: str):
    async with OrderAgentClient(OrderAgentConfig.from_env()) as client:
        result = await client.ask(OrderRequest(question=question))
        return result.answer, result.tool_calls
```

遍历 [`tool_calls`](./custom_sdk/models.py) 时，先检查 `lookup.result` 中是否有 `error`，成功后再取 `totalAmountCents`。[单元测试](./test_loop.py)覆盖轮数上限、截断回复、客户端关闭和连续提问之间的隔离。
