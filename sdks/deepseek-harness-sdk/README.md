# DeepSeek Harness SDK 订单助手

Python 调用一次 `session.run()`，本机 `dsh` 子进程按模型要求调度订单 MCP 服务，最后把回答交回 Python。

## 先看效果

```bash
cd sdks/deepseek-harness-sdk
uv sync --locked
uv run --locked python main.py --mock_llm
```

[uv.lock](./uv.lock) 固定 Python SDK 和配套运行时为 `0.3.0rc2`。安装时会下载当前平台的 `dsh`，无需另装 Node.js。

[`--mock_llm`](./checks.py) 启动真实的 `dsh` 和 Python MCP 子进程。模拟模型在本机发送四个查询，再按 `tool_use_id` 核对两份订单、未知订单和非法订单号，用返回的金额计算合计。

```text
[模拟模型的最终回答]
DEMO-1001，机械键盘，299 元，待发货。
DEMO-1002，无线鼠标，129 元，已发货。
两笔订单合计 428 元。
```

[配置 DeepSeek](../../docs/running.md#配置-deepseek) 后，在当前目录运行 `uv run --locked python main.py "查询 DEMO-1002 是否已发货"` 会产生真实请求。自建网关需支持流式 [Messages API](https://api-docs.deepseek.com/zh-cn/guides/anthropic_api/) 和工具调用。

## 谁在推进 Agent Loop

```mermaid
sequenceDiagram
    participant P as Python 应用与 SDK
    participant D as 本机 dsh
    participant T as 订单 MCP 子进程
    participant M as DeepSeek
    P->>D: 启动 sdk-minimal，发送 initialize
    P->>D: session/query，提交问题
    D->>M: POST /anthropic/v1/messages
    M-->>D: tool_use，请求查询订单
    D-->>P: session.event，报告工具调用
    D->>T: MCP tools/call，调用 get_order
    T-->>D: 订单结果
    D-->>P: session.event，报告工具结果
    D->>M: 按 tool_use_id 回填 tool_result
    M-->>D: 最终回答
    D-->>P: 回答事件和 session.status 空闲通知
```

- [write_patch](./agent.py#L22-L46) 调整 [sdk-minimal 配置](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/packages/bundle/sdk-minimal/cordis.patch.yml)，关闭 Shell、图片读取等插件，让 `dsh` 用当前 Python 启动 [shared.order_mcp](../../shared/order_mcp.py)。模型看到的工具名是 `mcp__orders__get_order`。
- [run_order_agent](./agent.py#L64-L109) 创建临时工作区和独立的 Harness 主目录。单次 SDK 请求限时 30 秒，真实问答阶段限时 180 秒。
- [session.run()](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/python/sdk/src/deepseek_harness/api.py#L217-L279) 通过 stdio JSON-RPC 提交问题并等待会话回到空闲。循环和工具调度见 `dsh` 的 [turn()](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/packages/core/agent-loop/src/agent.ts#L315-L360) 和 [tools.execute()](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/packages/core/agent-loop/src/agent.ts#L566-L587)。
