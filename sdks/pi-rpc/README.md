# 用 Python 启动 Pi 子进程查订单

需要 uv、Node.js 22.19.0+ 和 npm。从仓库根目录运行，无需全局安装 `pi`。

```bash
cd sdks/pi-rpc
uv sync --locked
npm ci
uv run --locked python main.py --mock_llm
```

[agent.py](./agent.py) 用 `pi --mode rpc` 启动子进程，通过标准输入发送一条 `prompt` 命令。`--tools mcp__orders__get_order` 只开放[独立 Python 服务](../../shared/order_mcp.py)提供的查单工具。

下图只画两笔正常订单。离线演示还包含两次错误查询，各次调用可以并行。

```mermaid
sequenceDiagram
    participant P as Python 应用
    participant A as pi --mode rpc
    participant T as Python 订单 MCP 服务
    participant M as DeepSeek
    P->>A: prompt
    A-->>P: response，已接受问题
    A->>M: 问题和工具定义
    M-->>A: tool_calls，查询键盘和鼠标
    loop 每个调用
        A-->>P: tool_execution_start
        A->>T: tools/call，传入 orderId
        T-->>A: 商品、金额和状态
        A-->>P: tool_execution_end
    end
    A->>M: 按调用 ID 回填两条 tool 消息
    M-->>A: 两笔订单合计 428 元
    A-->>P: message_end，完整回答
    A-->>P: agent_settled，本次问答结束
```

- **何时取回答？** `agent_end` 后仍可能重试。`read_answer()` 等到 `agent_settled` 才取最后一条完整的助手消息。
- **怎样核对回填？** 在 [checks.py](./checks.py) 的 `answer_from_tools()` 打断点，检查第二次请求中的四个 `tool_call_id` 和对应结果。
- **怎样离线运行？** Pi 的 `--offline` 只关闭自动更新等后台请求。用示例的 `--mock_llm` 才会把模型请求发到本机。

[配置真实模型](../../docs/running.md#配置-deepseek) · [Pi RPC 协议](https://github.com/earendil-works/pi/blob/v1.12.0/packages/coding-agent/docs/rpc.md)
