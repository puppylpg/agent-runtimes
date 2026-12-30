# 四种 SDK，谁在查单，谁在跑循环

在 [frameworks/](../frameworks/README.md) 里，应用可以拿出模型和工具组件自己写循环。这里的四个示例都使用现成的 Agent Loop。**判断循环在哪，看哪个组件收齐订单、按调用 ID 回填结果、再次请求 DeepSeek。** 它既可以是一个子进程，也可以是嵌在应用中的库。

| 示例 | 应用入口 | 谁推进循环 | 谁执行 `get_order` | DeepSeek 接口 |
| --- | --- | --- | --- | --- |
| [OpenAI Agents SDK v1 Alpha](./openai-agents-sdk-v1/) | `Agent.run()` | 进程内的 Rust Codex Core | 应用内直接回调 Python 函数 | Responses |
| [Codex SDK](./codex-sdk/) | `thread.turn()` 和 `turn.stream()` | `codex app-server` 子进程中的 Rust Codex Core | 当前示例用独立的 stdio MCP 进程。[主分支的写法（仅注释）](./codex-sdk/agent.py#L105-L117)回调应用里的 Python 函数 | Responses |
| [Claude Agent SDK](./claude-sdk/) | `query()` 和 `receive_response()` | `claude` 子进程 | SDK 回调应用内的 MCP 服务 | Messages |
| [DeepSeek Harness SDK](./deepseek-harness-sdk/) | `session.run()` | `dsh` 子进程 | 单独的 stdio MCP 进程 | Messages |

## 从应用追到订单工具

图中的箭头表示调用路径，四个运行时都会另行请求远端 DeepSeek。本仓库用同一份 [shared/orders.py](../shared/orders.py)，各项目独立运行。

```mermaid
flowchart LR
    A["Agents SDK v1"] -->|PyO3| B["进程内 Codex Core"]
    B -->|函数回调| T["Python 主进程内查单"]
    C["Codex SDK"] -->|stdio JSON-RPC| D["codex app-server"]
    D -->|stdio MCP| M["独立进程查单"]
    D -.->|with_tools 仅注释| T
    E["Claude Agent SDK"] -->|stdio stream-json| F["Claude Code"]
    F -->|SDK 转发 MCP 调用| T
    G["DeepSeek Harness SDK"] -->|stdio JSON-RPC| H["dsh"]
    H -->|stdio MCP| M
```

图中虚线是[两笔订单不走 MCP 的调用路径](./codex-sdk/README.md#不用-mcp能直接传入-get_order-吗)。Codex 示例锁定的 `0.172.0` 仍走实线。上游支持 `with_tools()` 的 SDK 可通过现有 JSON-RPC 连接接收 `item/tool/call`，在应用里查单。

- **同一个核心，两种接口**。对照 [v1 的函数注册](./openai-agents-sdk-v1/agent.py)和 [Codex 的线程配置](./codex-sdk/agent.py)。前者让应用定义 Agent，后者让应用控制一次 Codex 会话。二者都复用[开源的 Codex Core](https://github.com/openai/codex/tree/main/codex-rs/core)，用的是不同版本。
- **同样启动子进程，工具位置不同**。对照 [Claude 的进程内 MCP](./claude-sdk/claude_mcp.py) 和 [Codex、dsh 共用的 stdio MCP](../shared/order_mcp.py)。Claude 的 [Python SDK 封装层](https://github.com/anthropics/claude-agent-sdk-python)开源，完整 Claude Code 核心未公开。详见[各组件的开源范围和源码入口](../docs/source-code.md)。
- **想自己调度两个调用**。看 [v0 的手写循环](../frameworks/openai-agents-sdk/framework/loop.py)。在 v1 示例里能调整工具、输入与调用上限，`Agent.run()` 仍会自行推进到本轮结束。

## 运行

从仓库根目录进入表中任意一个项目。v1 的原生 wheel 有[平台限制](./openai-agents-sdk-v1/README.md#先跑一次)。各项目分别使用独立的 Python 3.12 环境。

```bash
cd sdks/openai-agents-sdk-v1
uv sync --locked
uv run --locked python main.py --check
```

`--check` 无需 API Key。v1 和 DeepSeek Harness 用本机模拟模型驱动真实运行时，Claude 和 Codex 检查配置与实际 MCP 工具。按[共享配置](../docs/running.md#配置-deepseek)设置 DeepSeek 环境变量，去掉 `--check` 即可请求真实模型，会消耗 API 额度。请保留各子项目与根目录 `shared/` 的相对位置。
