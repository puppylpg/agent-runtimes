# agent-runtimes

用同一个订单查询助手，对比七种 Agent SDK 和开发框架如何组织模型与工具之间的执行循环。仓库按**谁负责搭建 Agent 运行时**分成两类。

| 目录 | 定位 | 开发者主要做什么 | 本仓库中的项目 |
| --- | --- | --- | --- |
| `frameworks/` | 构建 Agent 的开发框架，也可以作为开发自有 Agent SDK 的底座 | 在应用代码中组合模型、工具、状态与执行编排，构建 Agent / Harness；进一步封装配置、请求和结果接口，形成自己的 SDK | Eino、AgentScope、OpenAI Agents SDK、Google ADK |
| `sdks/` | 接入已有 Agent 运行能力的 SDK | 用指令、工具、权限和会话等公开接口定制 Agent | Claude Agent SDK、Codex SDK、DeepSeek Harness SDK |

`frameworks/` 提供构建 Agent 的组件、抽象与运行机制，让开发者在自己的程序中组织这些能力。OpenAI Agents SDK 和 Google ADK 都提供应用侧 Agent 的定义、工具接入和执行编排能力，因此与 Eino、AgentScope 一起归入这一类；产品名称中包含 SDK 或 ADK，不影响这里的归类。

`sdks/` 中的示例分别调用 Claude Code、Codex 和 DeepSeek Harness 的 Agent 运行时。以 DeepSeek 为例，Python SDK 启动 `dsh`，用配置补丁接入订单工具，由 `dsh` 执行模型和工具之间的调用循环。DeepSeek Harness 本身也支持插件组合，这里按示例使用的 Python 客户端接口归类。

SDK 与框架的能力可以重叠：框架可以通过 SDK 形式交付，Claude / Codex SDK 也可以再封装成自己的业务 SDK。这里的分类依据是**主要定位和控制边界**；“开发 Agent SDK 的框架”描述的是框架可以承担的用途。

所有示例统一调用 **DeepSeek**。每个子项目保留自己的 Agent SDK 或框架，共用订单数据、提示词和模型配置，方便比较同一个任务在不同运行环境下的实现。

## 第一次运行

建议先从 OpenAI Agents SDK 开始。代码中的 `from agents import Agent` 来自第三方依赖 [`openai-agents`](./frameworks/openai-agents-sdk/pyproject.toml)。仓库自己的代码用 `from shared import orders` 引入订单工具。安装 [uv](https://docs.astral.sh/uv/) 后，从仓库根目录执行以下命令。

```bash
cd frameworks/openai-agents-sdk
uv sync --locked

# 第一步只验证工具和本地数据，无需 API Key。
uv run --locked python main.py --check

# 在终端导出下文的 DeepSeek 环境变量后，再执行这一步。真实调用会计费。
uv run --locked python main.py
```

带着这三个问题读源码。

1. **模型怎么知道能查订单？** [agent.py](./frameworks/openai-agents-sdk/agent.py) 用 `@function_tool` 包装[共享查询函数](./shared/orders.py)。函数名、参数类型和说明会出现在工具定义中，订单数据留在本地。
2. **谁决定要查哪笔订单？** [agent.py](./frameworks/openai-agents-sdk/agent.py) 把指令和工具交给 Agent。模型读到问题和工具定义后，给出工具名及参数。Runner 根据参数执行本地函数，把查询结果交回模型。一次模型回复可以包含多次工具调用。
3. **怎么分辨工具结果和最终回答？** [main.py](./frameworks/openai-agents-sdk/main.py) 提交用户问题并打印最终文本。运行中先看 `[调用工具]` 和 `[工具结果]`，再看 `[最终回答]`。工具返回的 `totalAmountCents` 单位是分，模型要把金额换算为元再求和。

接下来可以对照 [Claude 的进程内 MCP 工具](./sdks/claude-sdk/claude_mcp.py) 和 [Codex、DeepSeek Harness 共用的独立 MCP 进程](./shared/order_mcp.py)，再看 [Eino 的 Go 客户端](./frameworks/eino/ordersdk/client.go) 和 [AgentScope 的 Python 客户端](./frameworks/agentscope/order_sdk/client.py) 如何把执行过程封装成业务接口。

## 一次配置，运行全部示例

七个项目的九个入口都从启动进程继承环境变量。如果已经在 `~/.zshrc` 里用 `export` 导出了这三项，直接从该终端运行即可。刚改完配置时，新开一个 zsh 终端或在当前终端执行 `source ~/.zshrc`。从 IDE 启动时也要让运行进程继承相同的环境。示例不会自行执行 shell 配置或加载项目 `.env`。

| 变量 | 用途 | 未设置时 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥 | 真实调用前报错，`--check` 无需密钥 |
| `DEEPSEEK_MODEL` | 所有入口使用同一个模型 ID，例如 `deepseek-v4-pro` | `deepseek-flash` |
| `DEEPSEEK_BASE_URL` | OpenAI 兼容的 API 根地址 | `https://api.deepseek.com` |

使用 DeepSeek 官方服务时，只需设置一个根地址 `https://api.deepseek.com`。程序也接受官方地址末尾的 `/v1`。**同一个模型可以通过不同的 API 协议调用。** 模型适配器决定怎样组织请求和解析响应，DeepSeek 在不同路径上接收这些请求。

| 协议 | 示例 | 官方请求路径 |
| --- | --- | --- |
| [OpenAI Chat Completions](https://api-docs.deepseek.com/zh-cn/guides/tool_calls/) | OpenAI Agents SDK、Google ADK、Eino、AgentScope | `/chat/completions` |
| [Anthropic Messages](https://api-docs.deepseek.com/zh-cn/guides/anthropic_api/) | Claude Agent SDK、DeepSeek Harness SDK | `/anthropic/v1/messages` |
| [OpenAI Responses](https://api-docs.deepseek.com/zh-cn/guides/responses_api/) | Codex SDK | `/responses` |

Claude Code 和 DeepSeek Harness 的客户端都会在基址后追加 `/v1/messages`。因此示例会先把 `https://api.deepseek.com/anthropic` 传给它们。请求仍然发往 DeepSeek。下文解释[各示例为什么选用这些协议](#各示例为什么选用这些协议)，再[用一笔订单对比三种协议](#用一笔订单对比三种协议)。

如果使用自建网关，网关需要支持相应协议。Chat Completions 和 Responses 保留网关前缀，Messages 将末尾的 `/v1` 换为 `/anthropic`，或在根地址后追加 `/anthropic`。只支持 Chat Completions 的网关无法覆盖全部示例。配置逻辑见 [Python 公共配置](./shared/deepseek_config.py) 和 [Go 配置](./frameworks/eino/internal/deepseek/config.go)。

## 目录与示例

```text
agent-runtimes/
├── sdks/                         # 接入封装好的 Agent 运行能力
│   ├── claude-sdk/               # Python
│   ├── codex-sdk/                # Python
│   └── deepseek-harness-sdk/     # Python
├── frameworks/                   # 构建 Agent，可作为自有 SDK 的底座
│   ├── openai-agents-sdk/        # Python
│   ├── google-adk/               # Python
│   ├── eino/                     # Go：原生入口 + ordersdk + 消费示例
│   └── agentscope/               # Python：原生入口 + order_sdk + 消费示例
├── pyproject.toml                # 声明 Python 本地依赖 agent-demo-shared
├── shared/                       # 订单、场景、查询函数、MCP 服务和模型配置
└── scripts/check.py              # 统一离线检查
```

### 各示例为什么选用这些协议

四个框架示例在应用代码中选择模型适配器，三个 SDK 示例沿用各自运行时的模型接口。表中列出本仓库的具体选择。Eino 和 AgentScope 各有两个入口，封装成自有 SDK 后仍使用相同的协议。

| 示例 | Agent 入口与工具 | 模型协议 | 选择原因与代码 |
| --- | --- | --- | --- |
| [OpenAI Agents SDK](./frameworks/openai-agents-sdk/README.md) | `Agent` / `Runner` + `@function_tool` | Chat Completions | 显式选用 [`OpenAIChatCompletionsModel`](./frameworks/openai-agents-sdk/agent.py#L33)，让 Runner 直接通过 DeepSeek 的 OpenAI 兼容接口调用模型。 |
| [Google ADK](./frameworks/google-adk/README.md) | `Runner` + `FunctionTool` | Chat Completions | 由 ADK 自带的 [`OpenAILlm`](./frameworks/google-adk/agent.py#L38) 转换 ADK 的消息和工具定义，保留原有的会话管理和工具调度。 |
| [CloudWeGo Eino ADK](./frameworks/eino/README.md) | `ChatModelAgent` / `Runner` + `InferTool` | Chat Completions | [直接构建](./frameworks/eino/agent.go#L25)和 [`ordersdk`](./frameworks/eino/ordersdk/client.go#L111) 都用 `openai.NewChatModel`，把 DeepSeek 的兼容接口接到 Eino 的聊天模型接口上。 |
| [AgentScope 2.x](./frameworks/agentscope/README.md) | `Agent` / `Toolkit` + `FunctionTool` | Chat Completions | 两个入口共用内置的 [`DeepSeekChatModel`](./frameworks/agentscope/order_sdk/_runtime.py#L23)，由它转换消息并处理 DeepSeek 的思考模式参数。 |
| [Claude Agent SDK](./sdks/claude-sdk/README.md) | `ClaudeSDKClient` + 进程内 MCP 工具 | Messages | Claude Code 按 Messages 格式收发请求。示例设置子进程的 [`ANTHROPIC_BASE_URL`](./sdks/claude-sdk/agent.py#L26)，接入 [DeepSeek 的 Claude Code 兼容端点](https://api-docs.deepseek.com/zh-cn/quick_start/agent_integrations/claude_code/)。 |
| [DeepSeek Harness SDK](./sdks/deepseek-harness-sdk/README.md) | `DeepSeekHarness` / `sdk-minimal` + stdio MCP 工具 | Messages | Python SDK 启动 `dsh` 并选择 [`deepseek-official`](./sdks/deepseek-harness-sdk/agent.py#L84)。这个适配器只实现了 Messages，原因见下节。 |
| [Codex SDK](./sdks/codex-sdk/README.md) | `AsyncCodex` / app-server + stdio MCP 工具 | Responses | Codex 按 Responses 事件流处理模型输出和工具调用。示例为 DeepSeek 配置 [`wire_api="responses"`](./sdks/codex-sdk/agent.py#L55)，让 app-server 直接使用该接口。 |

四个框架示例显式使用 DeepSeek 的[非思考模式](https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/)，多轮工具调用时无需额外回传 `reasoning_content`。三个 SDK 由各自的运行时处理这些细节。

### 为什么 DeepSeek Harness 的官方适配器只用 Messages

本仓库[锁定的版本](./sdks/deepseek-harness-sdk/pyproject.toml)是 `0.3.0rc2`。DeepSeek 团队曾在官方适配器中支持 Chat Completions，后来[移除了这套实现](https://github.com/deepseek-ai/deepseek-harness/commit/99e22ebbeb1e24139abdd01812651b4cfb26785f)。团队的[设计记录](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/.agents/notes/archived/simplification/2026-09-19-deepseek-messages-only.zh.md?plain=1#L8-L26)解释了两方面的取舍。

- **多轮执行需要保留上下文。** 模型发出 `get_order` 调用后，Harness 要把这次调用和对应的订单结果一起交回模型。开启思考模式时，还可能需要保留思考内容和签名。Messages 用不同类型的内容块表示这些信息，方便[下一轮按原结构回传](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/.agents/notes/archived/feature/2026-09-07-deepseek-messages-adapter.zh.md?plain=1#L8-L18)。它也能满足 Harness 上传图片、在对话中途更新系统指令等需求。
- **维护第二套协议的收益有限。** 官方适配器所需的能力已经齐备。保留 Chat Completions 还要分别维护请求编码、流式响应解析、文件处理、配置和测试。团队因此选择只维护一套实现。

这个决定只约束 `deepseek-official`。如果要让 Harness 接入只支持 Chat Completions 的网关，可以在自定义组合中挂载 [`llm-pi-ai` 适配器](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/packages/llm/llm-pi-ai/README.zh.md?plain=1#L63-L72)，选择 `openai-completions`。只改官方适配器的 Base URL，发出的请求仍是 Messages 格式。

## 一份订单查询，怎样接入不同的运行时

六个 Python 项目通过各自的 `pyproject.toml` 引用[仓库根目录的本地包](./pyproject.toml) `agent-demo-shared`。在子项目里运行 `uv sync --locked` 就会以可编辑方式安装它。修改 [`shared/orders.py`](./shared/orders.py) 后，再次运行任意 Python 示例都会用到新逻辑。

`lookup_order` 负责校验订单号、查表和返回错误码。默认工具 `get_order(orderId)` 固定使用演示数据，模型只需要填写订单号。各示例保留运行时要求的接入代码。

| 示例 | 共享查询怎样变成工具 |
| --- | --- |
| [Google ADK](./frameworks/google-adk/agent.py) | 直接把 `get_order` 交给 `FunctionTool`，ADK 接收字典结果 |
| [OpenAI Agents SDK](./frameworks/openai-agents-sdk/agent.py) | 用 `@function_tool` 注册，打印调用过程并返回 JSON 文本 |
| [AgentScope](./frameworks/agentscope/order_sdk/_tools.py) | 把指定目录的订单表传给 `lookup_order`，通过 `Toolkit` 注册，并向业务方发送工具事件 |
| [Claude Agent SDK](./sdks/claude-sdk/claude_mcp.py) | 在进程内把字典转换成文本块和 `is_error` 标志 |
| [Codex、DeepSeek Harness](./shared/order_mcp.py) | 两者都执行 `python -m shared.order_mcp`，用同一份 FastMCP 服务代码通过 stdio 传递请求和结果 |
| [Eino](./frameworks/eino/internal/orderdemo/tool.go) | 直接入口和自有 SDK 共用 Go 的 `Lookup` 函数与 `InferTool`，读取相同的订单和场景 JSON |

例如，想改订单号的校验规则，只需改 Python 的 [`lookup_order`](./shared/orders.py) 和 Go 的 [`Lookup`](./frameworks/eino/internal/orderdemo/data.go)。想改 Claude 返回的内容块格式，只需改 Claude 的适配器。

## 语言选择

本仓库优先使用官方支持的 **Python 或 Go**，每个项目使用对应 SDK / 框架的原生接口。

- Claude、Codex 和 DeepSeek Harness 使用各自的官方 Python SDK，展示如何启动和调用 Agent 运行时。
- OpenAI Agents SDK、Google ADK 和 AgentScope 使用 Python，展示 Python 函数如何成为工具。
- Eino 使用 Go，展示结构体 schema 与 Go 工具函数的接入。

## 所有项目演示同一件事

默认问题：

> 请查询 DEMO-1001 和 DEMO-1002，分别说明商品、金额和订单状态，并计算两笔订单的合计金额。

| 订单 | 商品 | 金额 | 状态 |
| --- | --- | --- | --- |
| DEMO-1001 | 机械键盘 × 1 | 299 元 | 待发货 |
| DEMO-1002 | 无线鼠标 × 1 | 129 元 | 已发货 |

每个项目都定义 `get_order(orderId)` 工具。模型需要实际调用工具、读取结果，再给出 **428 元**的合计；未知订单返回 `ORDER_NOT_FOUND`，非法格式返回 `INVALID_ORDER_ID`。所有数据均为虚构。

- [`shared/orders.json`](./shared/orders.json)：统一订单，金额单位为分。
- [`shared/scenario.json`](./shared/scenario.json)：统一提示词、默认任务和预期合计。

### 怎样核对一次真实调用

本仓库的 9 个入口使用 `deepseek-v4-pro` 实测默认问题时，每个入口都成功调用了两次 `get_order`，分别查到上述两笔订单，并回答合计 **428 元**。下面节选一次调用的关键字段，省略了其余返回值。

```text
[调用工具] get_order {"orderId": "DEMO-1001"}
[工具结果] {"orderId": "DEMO-1001", "totalAmountCents": 29900, "status": "待发货"}
[调用工具] get_order {"orderId": "DEMO-1002"}
[工具结果] {"orderId": "DEMO-1002", "totalAmountCents": 12900, "status": "已发货"}
[最终回答] 两笔订单合计 428.00 元。
```

不同运行时可能给工具名加上 `mcp__orders__` 前缀，也可能先发出两个调用再依次返回结果。核对时按订单号匹配参数和返回值。可以再试一次“查询 DEMO-9999”，观察模型怎样根据工具返回的 `ORDER_NOT_FOUND` 解释查询失败的原因。

## 用一笔订单对比三种协议

以默认任务的第一笔订单为例。用户问“查一下 DEMO-1001 的金额和状态”。模型请求调用 `get_order`，运行时执行工具，查到金额为 `29900` 分、状态为“待发货”。模型收到结果后，才能回答“订单 DEMO-1001 的金额为 299 元，待发货”。

这三种协议都能完成上述过程。区别在于**模型怎样表达一次工具调用，运行时又怎样把结果交回模型**。在使用 MCP 的示例中，MCP 负责运行时与订单工具之间的通信。下表比较的是运行时与模型服务之间的通信。

| 对比项 | OpenAI Chat Completions | Anthropic Messages | OpenAI Responses |
| --- | --- | --- | --- |
| 请求怎样组织 | `messages` 中按角色排列消息 | `messages` 中的每条消息可包含多个内容块 | `input` 可包含消息、工具调用、工具结果等独立项 |
| 系统指令的常见写法 | `role: "system"` 消息 | 顶层 `system` | 顶层 `instructions` |
| 模型在哪里请求调用工具 | `assistant` 消息的 `tool_calls` 数组 | `assistant` 消息中的 `tool_use` 块 | `output` 中的 `function_call` 项 |
| 工具参数 | `function.arguments`，JSON 字符串 | `input`，JSON 对象 | `arguments`，JSON 字符串 |
| 运行时怎样回传结果 | `role: "tool"` 消息 | `user` 消息中的 `tool_result` 块 | 下一次 `input` 中的 `function_call_output` 项 |

以下是三种协议在**工具执行完毕后，下一次请求里新增的片段**。每段都先保留模型发出的调用，再追加运行时生成的结果。为方便对照，工具名统一简写为 `get_order`，调用 ID 统一写作 `call_1`，省略了原始问题、工具定义、推理信息和部分订单字段。

### OpenAI Chat Completions 用两条不同角色的消息

模型在 `assistant` 消息的 `tool_calls` 里给出函数和参数。运行时追加一条 `tool` 消息，用 `tool_call_id` 指向这次调用的 `id`。

```json
{
  "messages": [
    {
      "role": "assistant",
      "tool_calls": [{
        "id": "call_1",
        "type": "function",
        "function": {"name": "get_order", "arguments": "{\"orderId\":\"DEMO-1001\"}"}
      }]
    },
    {
      "role": "tool",
      "tool_call_id": "call_1",
      "content": "{\"orderId\":\"DEMO-1001\",\"totalAmountCents\":29900,\"status\":\"待发货\"}"
    }
  ]
}
```

### Anthropic Messages 在消息里放入不同类型的内容块

模型用 `tool_use` 块发起调用，参数直接写成对象。运行时把 `tool_result` 块放入紧接着的 `user` 消息，按 `tool_use_id` 对应到原调用。这里的 `user` 表示客户端回传的数据，用户无需手动输入查询结果。

```json
{
  "messages": [
    {
      "role": "assistant",
      "content": [{
        "type": "tool_use",
        "id": "call_1",
        "name": "get_order",
        "input": {"orderId": "DEMO-1001"}
      }]
    },
    {
      "role": "user",
      "content": [{
        "type": "tool_result",
        "tool_use_id": "call_1",
        "content": "{\"orderId\":\"DEMO-1001\",\"totalAmountCents\":29900,\"status\":\"待发货\"}"
      }]
    }
  ]
}
```

### OpenAI Responses 把调用和结果表示为独立的项

模型在上一轮的 `output` 中返回 `function_call`。运行时将它和新生成的 `function_call_output` 一起放入下一轮的 `input`，两项通过相同的 `call_id` 配对。

```json
{
  "input": [
    {
      "type": "function_call",
      "call_id": "call_1",
      "name": "get_order",
      "arguments": "{\"orderId\":\"DEMO-1001\"}"
    },
    {
      "type": "function_call_output",
      "call_id": "call_1",
      "output": "{\"orderId\":\"DEMO-1001\",\"totalAmountCents\":29900,\"status\":\"待发货\"}"
    }
  ]
}
```

回到两笔订单的默认任务。假如模型一次发出两个 `get_order` 调用，第二次调用的 ID 是 `call_2`，Chat Completions 会追加两条 `tool` 消息，Messages 会在同一条 `user` 消息中放两个 `tool_result` 块，Responses 会追加两个 `function_call_output` 项。两次调用的工具名相同，靠调用 ID 就能区分各自的返回值。模型拿到两笔金额后，按 `(29900 + 12900) / 100` 算出 **428 元**。

## 开始运行

进入所选子目录安装依赖，再运行本地检查；以下检查命令都不请求真实模型：

| 项目 | 安装依赖（在子目录内） | 本地检查 | 真实调用 |
| --- | --- | --- | --- |
| Claude | `uv sync --locked` | `uv run --locked python main.py --check` | `uv run --locked python main.py` |
| Codex | `uv sync --locked` | `uv run --locked python main.py --check` | `uv run --locked python main.py` |
| DeepSeek Harness | `uv sync --locked` | `uv run --locked python main.py --check` | `uv run --locked python main.py` |
| OpenAI Agents | `uv sync --locked` | `uv run --locked python main.py --check` | `uv run --locked python main.py` |
| Google ADK | `uv sync --locked` | `uv run --locked python main.py --check` | `uv run --locked python main.py` |
| Eino：直接构建 | `go mod download` | `go run . --check` | `go run .` |
| Eino：自有 SDK | 同上 | `go run ./examples/sdk --check` | `go run ./examples/sdk` |
| AgentScope：直接构建 | `uv sync --locked` | `uv run --locked python main.py --check` | `uv run --locked python main.py` |
| AgentScope：自有 SDK | 同上 | `uv run --locked python sdk_demo.py --check` | `uv run --locked python sdk_demo.py` |

Python 示例通过 uv 选择 Python 3.12，Eino 要求 Go 1.23+。请保留根目录的 `pyproject.toml`、`shared/` 和各子项目的相对位置。Claude、Codex 和 DeepSeek Harness 的标准 Python 安装会带上所需运行时。

每个项目都支持自定义问题和 `--help`。各入口共享上面的 DeepSeek 配置，无需再准备各 SDK 厂商的模型密钥。

依赖安装后，也可以从仓库根目录统一检查（使用已有虚拟环境，不自动下载或同步依赖）：

```bash
python3 scripts/check.py
```

该命令检查 Python 编译、Go 构建与测试、工具调度及错误处理。Google ADK、DeepSeek Harness 和两套自有 SDK 还使用本地模拟模型响应验证执行循环。检查不请求真实模型。真实调用需要有效的 Key、模型权限和网络，按 DeepSeek 的服务规则计费。

## Eino 与 AgentScope 的两种用法

Eino 与 AgentScope 这两个示例进一步展示了从直接使用框架到封装自有 SDK 的关系：

```text
直接构建：  演示入口 → 框架的 Agent / 模型 / 工具 / Runner → 订单结果
封装 SDK：  业务调用示例 → 自有 SDK 的配置、请求和结果接口 → 框架实现 → 订单结果
```

先阅读直接构建入口，了解框架的原生 API；再阅读 SDK 的实现和消费入口，观察哪些约定被封装起来。自有 SDK 负责组织模型、工具、执行限制和结果处理，业务调用示例通过自己的接口发起请求，不需要直接导入 Eino 或 AgentScope 的类型。两种用法使用相同的订单工具和共享数据。

这里的自有 SDK 是本地可复用模块，尚未发布到包仓库；重点是演示框架如何成为业务 SDK 的底座。

## 官方资料

- [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview)
- [Codex SDK](https://developers.openai.com/codex/sdk)
- [DeepSeek Harness Python SDK](https://github.com/deepseek-ai/deepseek-harness/blob/master/python/sdk/README.zh.md)
- [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/)
- [Google ADK](https://adk.dev/)
- [Eino](https://www.cloudwego.io/docs/eino/)
- [AgentScope](https://github.com/agentscope-ai/agentscope)
