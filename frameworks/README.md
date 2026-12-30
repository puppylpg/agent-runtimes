# 用框架搭建订单助手

每行是同一个框架的三种用法。可以直接看手写循环，跟着业务 demo 看它怎样被封装成订单 SDK，或点最后一列看框架自带的循环。

| 框架 | 手写循环 | 自封装 SDK | 业务调用 | 原生 SDK 项目 |
| --- | --- | --- | --- | --- |
| [AgentScope](./agentscope/) | [消息和 Toolkit](./agentscope/framework/loop.py) | [OrderAgentClient](./agentscope/custom_sdk/client.py) | [demo](./agentscope/demo/main.py) | [Agent.reply](../sdks/agentscope/) |
| [OpenAI Agents SDK v0](./openai-agents-sdk/) | [Model 和 FunctionTool](./openai-agents-sdk/framework/loop.py) | [OrderAgentClient](./openai-agents-sdk/custom_sdk/client.py) | [demo](./openai-agents-sdk/demo/main.py) | [Runner.run](../sdks/openai-agents-sdk-v0/) |
| [Google ADK](./google-adk/) | [LlmRequest 和 FunctionTool](./google-adk/framework/loop.py) | [OrderAgentClient](./google-adk/custom_sdk/client.py) | [demo](./google-adk/demo/main.py) | [Runner.run_async](../sdks/google-adk/) |
| [Eino](./eino/) | [Generate 和 InvokableRun](./eino/framework/loop/loop.go) | [customsdk.Client](./eino/custom_sdk/client.go) | [demo](./eino/demo/app/app.go) | [ChatModelAgent 和 Runner](../sdks/eino/) |
| [Pi](./pi/) | [pi-ai 和 AgentTool](./pi/framework/loop.ts) | [OrderAgentClient](./pi/custom_sdk/client.ts) | [demo](./pi/demo/main.ts) | [Agent.prompt](../sdks/pi-agent-core/) |

## 三个入口，两个循环

```mermaid
flowchart LR
    subgraph F["frameworks/"]
        A["framework 入口"] --> B["应用手写的循环"]
        D["demo 业务调用"] --> S["custom_sdk 订单客户端"] --> B
    end
    subgraph N["sdks/"]
        P["main 入口"] --> R["框架内置的 Agent 或 Runner"]
    end
    B --> C["模型适配器和订单工具"]
    R --> C
```

`custom_sdk/` 是项目内的库，从 `demo/` 启动。安装依赖和离线运行命令见[运行指南](../docs/running.md#运行命令速查)。
