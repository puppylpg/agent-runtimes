# 用 SDK 或 RPC 提交任务后，谁在查单，谁在跑循环

点项目名查看运行命令，点接口名看调用代码。也可以直接[对照进程和工具调用图](#从应用追到订单工具)。

## 把框架当 SDK 用

这五个项目都使用 Chat Completions。最右一列链接到同一框架的手写循环。

| SDK 项目 | 交给谁推进循环 | 手写循环中对应的模型调用 |
| --- | --- | --- |
| [AgentScope](./agentscope/) | [`Agent.reply()`](./agentscope/agent.py) | [`model(...)`](../frameworks/agentscope/framework/loop.py) |
| [OpenAI Agents SDK v0](./openai-agents-sdk-v0/) | [`Runner.run()`](./openai-agents-sdk-v0/agent.py) | [`model.get_response()`](../frameworks/openai-agents-sdk/framework/loop.py) |
| [Google ADK](./google-adk/) | [`Runner.run_async()`](./google-adk/agent.py) | [`generate_content_async()`](../frameworks/google-adk/framework/loop.py) |
| [Eino ADK](./eino/) | [`ChatModelAgent` 和 `Runner.Query()`](./eino/agent/agent.go) | [`Generate()`](../frameworks/eino/framework/loop/loop.go) |
| [Pi Agent Core](./pi-agent-core/) | [`Agent.prompt()`](./pi-agent-core/agent.ts) | [`models.completeSimple()`](../frameworks/pi/framework/loop.ts) |

## 调用内嵌或独立进程里的运行时

| 项目 | 应用接口 | 模型协议 |
| --- | --- | --- |
| [OpenAI Agents SDK v1 Alpha](./openai-agents-sdk-v1/) | [`Agent.run()`](./openai-agents-sdk-v1/agent.py) | Responses |
| [Codex SDK](./codex-sdk/) | [`thread.turn()` 和 `turn.stream()`](./codex-sdk/agent.py#L119-L140) | Responses |
| [Claude Agent SDK](./claude-sdk/) | [`query()` 和 `receive_response()`](./claude-sdk/agent.py) | Messages |
| [DeepSeek Harness SDK](./deepseek-harness-sdk/) | [`session.run()`](./deepseek-harness-sdk/agent.py) | Messages |
| [Pi 内嵌 Runtime](./pi-embed-runtime/) | [`session.prompt()`](./pi-embed-runtime/agent.ts) | Chat Completions |
| [Pi RPC](./pi-rpc/) | [发送 `prompt` 命令](./pi-rpc/agent.py) | Chat Completions |

## 从应用追到订单工具

两张图按循环所在的进程分组。从左到右依次是应用入口、运行循环的组件和订单工具。

### 7 个项目在应用进程里跑循环

Agents SDK v1 通过 PyO3 调用 Rust 的 Codex Core，再回调 Python 查单，全程留在同一进程。

```mermaid
flowchart LR
    A["AgentScope"] -->|Agent.reply| B["Agent"]
    V["Agents SDK v0"] -->|Runner.run| R["Python Runner"]
    G["Google ADK"] -->|Runner.run_async| H["ADK Runner"]
    N["Agents SDK v1 Alpha"] -->|Agent.run · PyO3| C["Rust Codex Core"]
    B --> PY["Python 函数查单"]
    R --> PY
    H --> PY
    C --> PY
    E["Eino ADK"] -->|Runner.Query| F["ChatModelAgent"]
    F --> GO["Go 函数查单"]
    P["Pi Agent Core"] -->|agent.prompt| Q["Pi Agent"]
    I["Pi 内嵌 Runtime"] -->|session.prompt| Q
    Q --> TS["TypeScript 函数查单"]
```

三种语言的查询函数都读取[同一份订单数据](../shared/orders.json)，实现见 [Python](../shared/orders.py)、[Go](../shared/eino/orderdemo/data.go) 和 [TypeScript](../shared/pi/orders.mts)。

### 4 个项目在子进程里跑循环

Claude Code 通过 SDK 回到 Python 应用里查单。Codex、DeepSeek Harness 和 Pi RPC 各自启动一个独立的 [Python MCP 服务](../shared/order_mcp.py)查单。

```mermaid
flowchart LR
    E["Claude Agent SDK"] -->|stdio stream-json| F["Claude Code"]
    F -->|SDK 转发 MCP 调用| T["应用进程<br/>MCP 查单"]
    C["Codex SDK"] -->|stdio JSON-RPC| D["codex<br/>app-server"]
    D -.->|with_tools 仅注释| X["应用进程<br/>函数查单"]
    D -->|stdio MCP| M["独立进程<br/>MCP 查单"]
    G["DeepSeek Harness SDK"] -->|stdio JSON-RPC| H["dsh"]
    H -->|stdio MCP| M
    P["Pi RPC"] -->|stdio JSONL| Q["pi --mode rpc"]
    Q -->|stdio MCP| M
```

Codex 示例锁定的 `0.172.0` 走实线。虚线表示[注释中的 `with_tools()` 回调](./codex-sdk/README.md#不用-mcp能直接传入-get_order-吗)。

[运行命令](../docs/running.md#运行命令速查) · [工具注册](../docs/tools.md) · [模型协议](../docs/model-protocols.md) · [上游源码](../docs/source-code.md)
