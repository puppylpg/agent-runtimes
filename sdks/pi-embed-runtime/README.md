# 在 Node.js 进程内嵌入 Pi Runtime

需要 Node.js 22.19.0+ 和 npm。从仓库根目录运行。

```bash
cd sdks/pi-embed-runtime
npm ci
node main.ts --mock_llm
```

```mermaid
flowchart LR
    subgraph N["Node.js 应用进程"]
        App["业务应用"] -->|session.prompt| S["AgentSession"]
        S --> A["Agent Core 的循环"]
        A <-->|直接调用| T["get_order"]
    end
    A <-->|Chat Completions| M["DeepSeek"]
```

[agent.ts](./agent.ts) 用 `createAgentSession()` 创建内存会话。模型凭据只放在内存中，资源加载器跳过用户扩展、技能和项目指令。

`defineTool()` 定义查单工具，`customTools` 将它注册到会话。在 `execute()` 调用[本地查询函数](../../shared/pi/orders.mts)时打断点，可以看到离线演示里四次调用各自的 `callId`。

[配置真实模型](../../docs/running.md#配置-deepseek) · [Pi 会话 SDK 文档](https://github.com/earendil-works/pi/blob/v1.12.0/packages/coding-agent/docs/sdk.md)
