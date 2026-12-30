# AgentScope 的手写循环

从仓库根目录运行手写循环和业务 demo。直接调用 `Agent.reply()` 见[原生 SDK 示例](../../sdks/agentscope/)。

```bash
cd frameworks/agentscope
uv sync --locked
uv run --locked python -m framework.main --mock_llm
uv run --locked python -m demo.main --mock_llm
```

## 一条消息怎样变成三条

在 [`run_loop()`](./framework/loop.py) 里，`Toolkit.call_tool()` 会逐步返回内容。每次查询只取累积完成的 `ToolResponse`，让结果沿用调用 ID。

```mermaid
flowchart LR
    A["两个 ToolCallBlock"] --> M["一条 AssistantMsg"]
    B["两个 ToolResultBlock"] --> M
    M -->|DeepSeek 格式化器| C["assistant × 1<br/>tool × 2"]
```

AgentScope 2.0.12 的适配器转换回复时会丢失原始 `finish_reason`。[模型组件](../../shared/agentscope/components.py) 在转换前检查 `length` 和 `content_filter`，避免执行截断的工具调用或展示不完整的金额。

## 在业务代码里接收查询记录

[业务 demo](./demo/main.py) 可以订阅 `started` 和 `completed` 事件。[`OrderAgentClient`](./custom_sdk/client.py) 只把已完成的查询放进 `result.tool_calls`。以下代码放在异步函数中，使用[真实模型配置](../../docs/running.md#配置-deepseek)。

```python
from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest

config = OrderAgentConfig.from_env()
async with OrderAgentClient(config) as client:
    result = await client.ask(OrderRequest(question="查询 DEMO-1001 和 DEMO-1002 的合计金额"))
    print(result.answer)
    print(result.model, result.is_demo, len(result.tool_calls))
```

[`OrderAgentConfig`](./custom_sdk/models.py) 默认最多调用模型 6 轮，单次请求超时 60 秒，整次问答超时 180 秒。自定义 `shared_dir` 时需提供 `scenario.json` 和 `orders.json`。[离线检查](./checks.py)覆盖超时、截断、请求隔离和连接关闭。
