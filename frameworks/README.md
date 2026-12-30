# 从框架组件到订单 SDK

这里按[开发者能接手的工作](../README.md#为什么分成-framework-和-sdk)归类。四个框架都提供了可单独使用的模型和工具组件，也都能像 SDK 一样直接调用内置循环。

假设模型一次要求查询两笔订单。谁调用两次 `get_order`？谁把结果交回模型？业务方需要知道工具调用的 ID 吗？四个项目用相同的任务展示三种写法，点表格里的文件就能对照源码。

| 项目 | `framework/` 自己写循环 | `sdk/` 直接用内置循环 | `custom_sdk/` 自己封装 SDK | `demo/` 业务调用 |
| --- | --- | --- | --- | --- |
| [AgentScope](./agentscope/README.md) | [消息和 Toolkit](./agentscope/framework/loop.py) | [Agent.reply](./agentscope/sdk/agent.py) | [OrderAgentClient](./agentscope/custom_sdk/client.py) | [demo](./agentscope/demo/main.py) |
| [OpenAI Agents SDK v0](./openai-agents-sdk/README.md) | [Model 和 FunctionTool](./openai-agents-sdk/framework/loop.py) | [Runner.run](./openai-agents-sdk/sdk/agent.py) | [OrderAgentClient](./openai-agents-sdk/custom_sdk/client.py) | [demo](./openai-agents-sdk/demo/main.py) |
| [Google ADK](./google-adk/README.md) | [LlmRequest 和 FunctionTool](./google-adk/framework/loop.py) | [Runner.run_async](./google-adk/sdk/agent.py) | [OrderAgentClient](./google-adk/custom_sdk/client.py) | [demo](./google-adk/demo/main.py) |
| [Eino](./eino/README.md) | [Generate 和 InvokableRun](./eino/framework/loop/loop.go) | [ChatModelAgent 和 Runner](./eino/sdk/agent/agent.go) | [customsdk.Client](./eino/custom_sdk/client.go) | [demo](./eino/demo/app/app.go) |

## 三个入口，两个循环

```mermaid
flowchart LR
    A["framework 入口"] --> B["应用手写的循环"]
    D["demo 业务调用"] --> S["custom_sdk 自己封装的订单 SDK"] --> B
    P["sdk 入口"] --> R["框架内置的循环"]
    B --> C["模型适配器和订单工具"]
    R --> C
```

- **当框架用**。从 `framework/` 入口跟进循环体。观察一次模型回复里的多个调用如何逐个执行，工具结果怎样与调用 ID 配对，哪些分支会结束循环。
- **当 SDK 用**。打开 `sdk/`，找同样的模型和工具交给了哪个 Agent 或 Runner。上一条路径手写的历史维护和工具调度，这里交给了框架。
- **自己封装 SDK**。从 `demo/` 跟进 `custom_sdk/`。客户端封装 `framework/` 的手写循环，负责准备模型、设置运行限制、收集工具记录和返回结果。业务方拿到回答和查询记录，无需拼接模型消息。

这四份订单 SDK 都是项目内的示例库。它们各自和对应框架一起运行，尚未发布成独立安装包。顶层 [sdks/](../sdks/README.md) 则调用 Claude Code、Codex 和 DeepSeek Harness 的现成运行时。

**同一个包名为什么出现两次？** [OpenAI Agents SDK v0](./openai-agents-sdk/) 的模型、工具可以脱离 Runner 单独使用。[v1 Alpha 示例](../sdks/openai-agents-sdk-v1/) 选择进程内调用 Codex Core 的新入口。应用定义函数工具，内层循环由 Rust 推进。v1 仍有 Classic 兼容入口，目录归类只针对这里实际运行的代码。两个版本分别锁定依赖。

## 离线对照

在任意一个 Python 框架子项目里执行。每个子项目只需同步一次依赖，三个入口使用同一个虚拟环境。

```bash
uv sync --locked
uv run --locked python -m framework.main --check
uv run --locked python -m sdk.main --check
uv run --locked python -m demo.main --check
```

在 `frameworks/eino` 里执行 Go 版本。

```bash
go mod download
go run ./framework --check
go run ./sdk --check
go run ./demo --check
```

`--check` 使用模拟模型响应和本地订单工具。去掉该参数后，三个入口都会用 DeepSeek 的 Chat Completions 接口，真实请求会计费。八个项目共用[订单数据](../shared/orders.json)。模型配置和全仓检查见[运行指南](../docs/running.md)。
