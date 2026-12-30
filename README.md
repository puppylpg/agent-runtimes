# agent-runtimes

[五个框架项目](./frameworks/)和[十一个 SDK 项目](./sdks/)用同一个 DeepSeek 模型、同一份本地订单数据，回答[同一个问题](./shared/scenario.json)。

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

从仓库根目录进入 [AgentScope](./frameworks/agentscope/)，用 [uv](https://docs.astral.sh/uv/) 安装依赖。`--mock_llm` 用模拟模型回复驱动本地订单查询，无需 API Key，预期合计 **428 元**。

```bash
cd frameworks/agentscope
uv sync --locked
uv run --locked python -m framework.main --mock_llm
```

在 [`reply = await model(...)`](./frameworks/agentscope/framework/loop.py#L50) 这一行打断点。第二次停下时，`history` 里就有两次工具调用和两份结果。

接着从当前目录切换到 [AgentScope 的 SDK 示例](./sdks/agentscope/)，同样的工作收进了[一次 `agent.reply()`](./sdks/agentscope/agent.py)。

```bash
cd ../../sdks/agentscope
uv sync --locked
uv run --locked python main.py --mock_llm
```

设置 `DEEPSEEK_API_KEY` 并去掉 `--mock_llm` 就会发出真实请求，消耗 API 额度。详见[模型配置和全部运行命令](./docs/running.md)、[全仓离线检查](./docs/running.md#检查整个仓库)和 [OpenIDEA 调试配置](./docs/openidea.md)。

## 为什么分成 Framework 和 SDK

同一个框架可以有两种用法。这里按**示例里谁负责推进循环**分目录。

- [frameworks/](./frameworks/README.md) 里由应用自己写循环。`framework/` 展示循环本身，`custom_sdk/` 把它封装成订单客户端，`demo/` 演示业务方如何使用客户端。
- [sdks/](./sdks/README.md) 里由现成的 Agent 或 Runner 推进循环。应用配置模型和工具，提交任务、接收结果。每个框架下的 `sdk/README.md` 都指向这里的对应项目。

| 同一套组件 | 自己写循环 | 调用原生 SDK |
| --- | --- | --- |
| AgentScope | [消息和 Toolkit](./frameworks/agentscope/) | [`Agent.reply()`](./sdks/agentscope/) |
| OpenAI Agents SDK v0 | [Model 和 FunctionTool](./frameworks/openai-agents-sdk/) | [`Runner.run()`](./sdks/openai-agents-sdk-v0/) |
| Google ADK | [LlmRequest 和 FunctionTool](./frameworks/google-adk/) | [`Runner.run_async()`](./sdks/google-adk/) |
| Eino（Go） | [ChatModel 和 InvokableTool](./frameworks/eino/) | [`ChatModelAgent` 和 `Runner`](./sdks/eino/) |
| Pi（TypeScript） | [pi-ai 和 AgentTool](./frameworks/pi/) | [`Agent.prompt()`](./sdks/pi-agent-core/) |

还可以直接使用 [OpenAI Agents SDK v1 Alpha](./sdks/openai-agents-sdk-v1/)、[Claude Agent SDK](./sdks/claude-sdk/)、[Codex SDK](./sdks/codex-sdk/)、[DeepSeek Harness SDK](./sdks/deepseek-harness-sdk/)，或通过[进程内会话](./sdks/pi-embed-runtime/)和 [RPC](./sdks/pi-rpc/) 调用 Pi。

**OpenAI Agents SDK v0 和 v1 的示例有什么区别？** 假设想把两次 `get_order` 合并成一次批量查询，再按 A、B 分别回填结果。在 [v0 的手写循环](./frameworks/openai-agents-sdk/framework/loop.py)里，拿到模型回复时工具还没执行，可以在这里改。也可以把调度交给 [`Runner.run()`](./sdks/openai-agents-sdk-v0/agent.py)。

[v1 Alpha 示例](./sdks/openai-agents-sdk-v1/README.md#想自己控制循环可以改哪里)用的是内嵌 Codex Core 的新入口。等 Python 函数被回调时，循环已经把这一批请求拆开了，每次只传进来一个订单号。v1 还保留了 [Classic 兼容入口](https://openai.github.io/openai-agents-python/beta/v1/migration/)，仍可用原来的组件搭循环。

### 同一个 Pi，四种接法

四个项目都使用 Pi 1.12.0。沿着同一笔订单看，**谁控制循环**和**循环在哪个进程运行**是两个可以分开比较的问题。

| 示例 | 谁决定发出第二次模型请求 | 循环和订单工具在哪里 |
| --- | --- | --- |
| [Pi Framework](./frameworks/pi/) | 应用在[手写循环](./frameworks/pi/framework/loop.ts)中收齐工具结果，再请求模型 | 都在 Node.js 应用进程 |
| [Pi Agent Core](./sdks/pi-agent-core/) | 调用 [`Agent.prompt()`](./sdks/pi-agent-core/agent.ts)，由 Agent 本身推进循环 | 都在 Node.js 应用进程 |
| [Pi 内嵌 Runtime](./sdks/pi-embed-runtime/) | 应用提交一次 `session.prompt()`，会话里的 Agent 负责后续请求 | 都在 Node.js 应用进程 |
| [Pi RPC](./sdks/pi-rpc/) | Python 发送一条 `prompt` 命令，Pi 会话里的 Agent 负责后续请求 | 循环在 Pi 子进程，订单工具在另一个 Python 进程 |

## 从应用到模型和订单工具

下图中间一列负责请求 DeepSeek。想看工具在哪个进程执行，见 [SDK 的两张查单路径图](./sdks/README.md#从应用追到订单工具)。

```mermaid
flowchart LR
    V0["五个框架项目"] -->|调用模型组件| PY["手写循环"]
    SDK["五个原生 SDK"] -->|调用内置循环| LOOP["Agent 或 Runner"]
    LOOP <-->|Chat Completions| D["DeepSeek"]
    PY <-->|Chat Completions| D
    V1["Agents SDK v1 Alpha"] -->|PyO3| R["进程内<br/>Codex Core"]
    R <-->|Responses| D
    C["Codex SDK"] -->|stdio JSON-RPC| S["app-server<br/>子进程"]
    S <-->|Responses| D
    A["Claude Agent SDK"] -->|stdio stream-json| B["Claude Code<br/>子进程"]
    B <-->|Messages| D
    H["DeepSeek Harness SDK"] -->|stdio JSON-RPC| T["dsh 子进程"]
    T <-->|Messages| D
    E["Pi 内嵌 Runtime"] -->|session.prompt| I["进程内<br/>Pi Agent Core"]
    I <-->|Chat Completions| D
    P["Pi RPC"] -->|stdio JSONL| Q["pi --mode rpc<br/>子进程"]
    Q <-->|Chat Completions| D
```

在 [Codex 示例](./sdks/codex-sdk/agent.py#L119-L140)中，Python 的 `async for` 只读取事件。真正发出第二次模型请求的是 `codex app-server` 子进程，查单的则是它启动的 [MCP 服务](./shared/order_mcp.py)。

## 参考文档

- [同一个 `get_order` 怎样接入不同示例？](./docs/tools.md) 对照工具注册、调用和回调的代码。
- [同一笔订单怎样发给模型？](./docs/model-protocols.md) 对照 Chat Completions、Messages 和 Responses 的请求报文。
- [沿着 SDK 源码，能找到发出第二次请求的代码吗？](./docs/source-code.md) Codex 可以一路追到 Rust 的 Agent Loop。Claude Agent SDK 的 Python 封装开源，Claude Code 内部的循环没有公开。
- [怎样运行和检查全部示例？](./docs/running.md) 查看 DeepSeek 环境变量、各入口的运行命令和离线检查方法。
- [怎样用 OpenIDEA 调试？](./docs/openidea.md) 配置 Python 解释器和运行入口，跟着两笔订单打断点。
