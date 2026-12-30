# agent-runtimes

八个示例用同一个 DeepSeek 模型、同一份本地订单数据，回答[同一个问题](./shared/scenario.json)。

> 请查询 DEMO-1001 和 DEMO-1002，分别说明商品、金额和订单状态，并计算两笔订单的合计金额。

第一次请求 DeepSeek 时，模型知道有个工具叫 `get_order(orderId)`，还不知道[两笔订单](./shared/orders.json)的金额。假设它在同一条回复里要求查两笔订单，谁去查？谁把结果送回去？

```mermaid
sequenceDiagram
    participant App as 业务应用
    participant R as Agent 循环
    participant T as 本地订单工具
    participant M as DeepSeek
    App->>R: 提交一次问题
    R->>M: ① 发送问题和工具定义
    M-->>R: 一条回复，两次工具调用<br/>A 查 DEMO-1001，B 查 DEMO-1002
    R->>T: get_order("DEMO-1001")
    T-->>R: 机械键盘，29900 分，待发货
    R->>T: get_order("DEMO-1002")
    T-->>R: 无线鼠标，12900 分，已发货
    R->>M: ② 按调用 ID 把 A、B 两份结果一起发回
    M-->>R: 两笔订单的明细和合计<br/>299 元 + 129 元 = 428 元
    R-->>App: 返回最终回答
```

图里的 A、B 是两次调用的 ID。即使鼠标先查完，也能靠 ID 把结果配回去。模型也可能分两次提出查询，那就得多请求一次模型。

读代码时，盯住 **② 这次请求是谁发的**，就能找到负责推进 Agent Loop 的那段程序，也就是这里说的 **Agent Runtime**。它维护上下文、调用模型、调度工具。围绕模型组织这套循环、工具和权限控制的代码常被称为 **Harness**。沙箱管的是执行命令时能访问哪些资源。

## 先跑一次

从仓库根目录进入 [AgentScope](./frameworks/agentscope/)，用 [uv](https://docs.astral.sh/uv/) 安装依赖。`--check` 用模拟模型回复驱动本地订单查询，无需 API Key，预期合计 **428 元**。

```bash
cd frameworks/agentscope
uv sync --locked
uv run --locked python -m framework.main --check
```

在 [`reply = await model(...)`](./frameworks/agentscope/framework/loop.py#L50) 这一行打断点。第二次停下时，`history` 里就有两次工具调用和两份结果。换成 `uv run --locked python -m sdk.main --check`，同样的工作收进了[一次 `agent.reply()`](./frameworks/agentscope/sdk/agent.py)。

设置 `DEEPSEEK_API_KEY` 并去掉 `--check` 就会发出真实请求，消耗 API 额度。详见[模型配置和全部运行命令](./docs/running.md)、[全仓离线检查](./docs/running.md#检查整个仓库)和 [OpenIDEA 调试配置](./docs/openidea.md)。

## 为什么分成 Framework 和 SDK

Framework 提供搭建 Agent 的组件，SDK 提供应用调用 Agent 的接口。同一个项目可以两者兼有。这里按**应用能否用同一套组件接手循环**分组。

| 目录 | 能动手改什么 | 示例 |
| --- | --- | --- |
| [frameworks/](./frameworks/README.md) | 自己写循环、改用框架内置循环，或把手写循环封装成订单 SDK 供业务方调用 | [AgentScope](./frameworks/agentscope/)、[OpenAI Agents SDK v0](./frameworks/openai-agents-sdk/)、[Google ADK](./frameworks/google-adk/)、[Eino（Go）](./frameworks/eino/) |
| [sdks/](./sdks/README.md) | 配置模型、工具和权限，提交任务、接收事件。现成的运行时负责推进循环 | [OpenAI Agents SDK v1 Alpha](./sdks/openai-agents-sdk-v1/)、[Claude Agent SDK](./sdks/claude-sdk/)、[Codex SDK](./sdks/codex-sdk/)、[DeepSeek Harness SDK](./sdks/deepseek-harness-sdk/) |

**为什么 OpenAI Agents SDK 分到了两个目录？** 假设想把两次 `get_order` 合并成一次批量查询，再按 A、B 分别回填结果。在 [v0 的手写循环](./frameworks/openai-agents-sdk/framework/loop.py)里，拿到模型回复时工具还没执行，可以在这里改。也可以把调度交给 [`Runner.run()`](./frameworks/openai-agents-sdk/sdk/agent.py)。

[v1 Alpha 示例](./sdks/openai-agents-sdk-v1/README.md#想自己控制循环可以改哪里)用的是内嵌 Codex Core 的新入口。等 Python 函数被回调时，循环已经把这一批请求拆开了，每次只传进来一个订单号。v1 还保留了 [Classic 兼容入口](https://openai.github.io/openai-agents-python/beta/v1/migration/)，仍可用原来的组件搭循环。

## 从应用到模型和订单工具

下图中间一列负责向 DeepSeek 发出请求。比如在 [Codex 示例](./sdks/codex-sdk/agent.py#L119-L140)里，Python 的 `async for` 只读取事件，下一次模型请求由 `codex app-server` 子进程发出。

```mermaid
flowchart LR
    V0["四个框架示例"] -->|直接调用| PY["进程内手写循环或框架内置循环"]
    PY <-->|Chat Completions| D["DeepSeek"]
    V1["Agents SDK v1 Alpha"] -->|PyO3| R["进程内 Codex Core"]
    R <-->|Responses| D
    C["Codex SDK"] -->|stdio JSON-RPC| S["app-server 子进程的 Codex Core"]
    S <-->|Responses| D
    A["Claude Agent SDK"] -->|stdio JSON| B["Claude Code 子进程"]
    B <-->|Messages| D
    H["DeepSeek Harness SDK"] -->|stdio JSON-RPC| T["dsh 子进程"]
    T <-->|Messages| D
```

**工具和循环可以在不同进程里。** 四个框架和 Agents SDK v1 都能在同一进程里直接调用函数。Claude Code 通过 MCP 回到 Python 应用查单。Codex 和 `dsh` 示例则各自启动一个[订单 MCP 服务](./shared/order_mcp.py)。

跨进程调用也可以不用 MCP。Codex 还有一种[直接注册 Python 函数的写法](./sdks/codex-sdk/agent.py#L105-L117)，通过 JSON-RPC 回调应用。项目锁定的 `openai-codex==0.172.0` 尚无 `with_tools()`，这条路径只在注释里展示。

## 参考文档

- [同一个 `get_order` 怎样接入八个示例？](./docs/tools.md) 对照工具注册、调用和回调的代码。
- [同一笔订单怎样发给模型？](./docs/model-protocols.md) 对照 Chat Completions、Messages 和 Responses 的请求报文。
- [沿着 SDK 源码，能找到发出第二次请求的代码吗？](./docs/source-code.md) Codex 可以一路追到 Rust 的 Agent Loop。Claude Agent SDK 的 Python 封装开源，Claude Code 内部的循环没有公开。
- [怎样运行和检查全部示例？](./docs/running.md) 查看 DeepSeek 环境变量、各入口的运行命令和离线检查方法。
- [怎样用 OpenIDEA 调试？](./docs/openidea.md) 配置 Python 解释器和运行入口，跟着两笔订单打断点。
