# agent-runtimes

用七个 Agent 框架和 SDK 实现同一个订单助手。用户问两笔订单一共多少钱。假设模型在一次回复里发出两次 `get_order` 调用，谁去查订单，把两份结果交回模型，再拿到 **428 元** 的最终回答？

这段反复调用模型和工具的过程叫 **Agent Loop**。围绕它管理消息、执行工具、设置限制的运行逻辑，这里统称为 **Harness**。所有示例都用 DeepSeek 和同一组虚构订单，方便比较不同实现。

## 为什么分成 Framework 和 SDK

Framework 关注怎样用组件搭建 Agent，SDK 关注怎样让应用调用它。一个产品可以同时提供这两种能力。这个仓库按示例展示的用法分组，判断依据是**谁负责推进 Agent Loop，应用能否用同一套组件接手这个循环**。

| 目录 | 这组示例展示什么 | 包含哪些项目 |
| --- | --- | --- |
| [frameworks/](./frameworks/README.md) | 用同一套模型和工具组件，既能自己搭循环，也能直接用内置循环，还能把自己的实现封装成 SDK | [AgentScope](./frameworks/agentscope/README.md)、[OpenAI Agents SDK](./frameworks/openai-agents-sdk/README.md)、[Google ADK](./frameworks/google-adk/README.md)、[Eino](./frameworks/eino/README.md) |
| [sdks/](./sdks/README.md) | 通过 SDK 驱动已有的 Harness。应用配置工具和权限、提交任务、接收事件和结果，运行时推进循环 | [Claude Agent SDK](./sdks/claude-sdk/README.md)、[Codex SDK](./sdks/codex-sdk/README.md)、[DeepSeek Harness SDK](./sdks/deepseek-harness-sdk/README.md) |

### Framework 可以直接当 SDK 用，也可以自己搭

**为什么 OpenAI Agents SDK 名字里有 SDK，却放在 `frameworks/`？** 创建 `Agent` 再调用 `Runner.run()`，就是把框架当 SDK 用。它还允许应用直接使用模型和工具组件，自己决定两笔查询怎样执行。这个项目展示了三种用法。

1. **当 SDK 用**。在 [`sdk/`](./frameworks/openai-agents-sdk/sdk/agent.py) 里，把模型、指令和工具交给 `Agent`，调用 `Runner.run()` 等待答案。Runner 负责多轮调度。
2. **当框架用**。在 [`framework/`](./frameworks/openai-agents-sdk/framework/loop.py) 里，应用调用 `model.get_response()`，逐个执行工具，按 `call_id` 回填结果，再决定是否继续请求模型。想把两次查询改成并发执行，就可以从这里改。
3. **自己封装 SDK**。在 [`custom_sdk/`](./frameworks/openai-agents-sdk/custom_sdk/client.py) 里，订单客户端复用 `framework/` 的手写循环，管理连接和执行限制。[`demo/`](./frameworks/openai-agents-sdk/demo/main.py) 里的业务代码只调用 `client.ask(...)`，拿到答案和查询记录。这个 SDK 的使用者无需了解模型消息格式。

### SDK 可以怎样定制现成的 Harness

顶层 `sdks/` 的三个例子都把循环交给已有的运行时。业务方仍能决定开放什么工具、怎样发起任务，以及怎样把执行过程展示给用户。

| 示例 | 应用怎样接入订单工具 | 应用怎样发起任务、拿到结果 | 谁推进循环 |
| --- | --- | --- | --- |
| [Claude Agent SDK](./sdks/claude-sdk/agent.py) | 在 Python 进程内注册 MCP 服务，预批准只读订单查询 | `query()` 提交问题，`receive_response()` 读取消息并检查结束状态 | Claude Code |
| [Codex SDK](./sdks/codex-sdk/agent.py) | 配置 stdio MCP 服务，只开放 `get_order` | 创建线程，调用 `thread.turn()`，从 `turn.stream()` 读取工具事件和最终回答 | Codex app-server |
| [DeepSeek Harness SDK](./sdks/deepseek-harness-sdk/agent.py) | 通过插件配置调整 `sdk-minimal`，挂载 stdio MCP 服务 | 调用 `session.run()`，通过通知回调展示工具调用和结果 | `dsh` |

读源码时可以追踪一个动作。**两笔订单查完之后，谁把结果放进下一次模型请求？** OpenAI 示例的手写循环在应用代码里做这件事。Codex 示例虽然也有 `async for`，它遍历的是执行事件，下一次模型请求由 app-server 发起。这个区别也解释了为什么两段看起来都在“循环”的代码分属不同目录。

## 第一次运行

建议先打开 AgentScope。下面三个入口使用同一份订单数据和同一个 [uv](https://docs.astral.sh/uv/) 环境。带上 `--check` 会用模拟模型回复驱动真实的本地工具，无需 API Key。从仓库根目录执行。

```bash
cd frameworks/agentscope
uv sync --locked

# 自己写循环，跟踪每一次模型调用
uv run --locked python -m framework.main --check

# 让 AgentScope 的 Agent.reply() 接管循环
uv run --locked python -m sdk.main --check

# 业务方只调用自有订单 SDK
uv run --locked python -m demo.main --check
```

## 框架示例的四个目录和三个入口

四个框架的目录结构相同。展开 [`frameworks/agentscope/`](./frameworks/agentscope/)，可以先比较 `framework/` 和 `sdk/`，再沿着 `demo/ → custom_sdk/ → framework/` 看业务方如何调用我们自己封装的 SDK。

| 目录 | 谁负责什么 | 用 AgentScope 看代码 |
| --- | --- | --- |
| `framework/` | **把 AgentScope 当框架用**。应用负责组织消息、调用模型、执行工具和判断何时结束 | [模型与工具](./frameworks/agentscope/framework/components.py) · [手写循环](./frameworks/agentscope/framework/loop.py) |
| `sdk/` | **把 AgentScope 当 SDK 用**。应用调用 `Agent.reply()`，框架负责多轮调度 | [Agent.reply()](./frameworks/agentscope/sdk/agent.py) |
| `custom_sdk/` | **自己封装订单 SDK**。复用 `framework/` 的手写循环，管理连接和执行限制，返回回答和查询记录 | [请求与结果](./frameworks/agentscope/custom_sdk/models.py) · [客户端](./frameworks/agentscope/custom_sdk/client.py) |
| `demo/` | **业务方调用 `custom_sdk`**。提交问题，读取回答和工具记录 | [业务 demo](./frameworks/agentscope/demo/main.py) |

```mermaid
flowchart LR
    A["framework 直接运行"] --> L["手写 Agent Loop"]
    D["demo 业务调用"] --> S["custom_sdk 自己封装的订单 SDK"] --> L
    P["sdk 直接调用 Agent.reply()"] --> R["框架内置 Agent Loop"]
    L --> M["模型适配器和 get_order 工具"]
    R --> M
```

以查两笔订单为例，第一次读代码可以在 [`run_loop()`](./frameworks/agentscope/framework/loop.py) 的 `reply = await model(...)` 打断点。第一次停下时，`history` 里只有系统指令和用户问题。第二次停下时，看看模型发出的两个工具调用和两份查询结果怎样通过 ID 配对。再换到 [`sdk/`](./frameworks/agentscope/sdk/agent.py)，观察这些工作怎样收在一次 `agent.reply()` 调用里。

最后看 [`demo/`](./frameworks/agentscope/demo/main.py)。`custom_sdk/` 是库，调试它时从 `demo/` 启动。三个 Python 框架示例各自实现了下面这组业务接口。用相同的代码就能向不同实现提问。

```python
from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest

async def query_orders():
    config = OrderAgentConfig.from_env()
    async with OrderAgentClient(config) as client:
        result = await client.ask(OrderRequest(question="查询 DEMO-1001 和 DEMO-1002 的合计金额"))
        return result.answer, result.tool_calls
```

业务代码可以把 `answer` 展示给用户，也可以检查 `tool_calls` 核对查询记录。SDK 内部把配置和问题交给前面的手写循环。四份订单 SDK 都是各自子项目内的本地模块，完整代码导航见[框架对照表](./frameworks/README.md)。

### 用 OpenIDEA 调试 Python 入口

**每个 Python 子项目都有自己的 uv 环境，同一子项目的多个入口共用它。** 例如，AgentScope 的三个入口都用 `frameworks/agentscope/.venv/bin/python`。Google ADK 和 OpenAI Agents SDK 依赖的 `openai` 版本不同，分别保留各自的虚拟环境，调试时就能用到对应版本。

首次克隆后，在仓库根目录用 Bash 或 zsh 执行以下命令。已经同步过六个子项目的依赖时，直接执行最后一行即可。

```bash
for project in frameworks/*/pyproject.toml sdks/*/pyproject.toml
do
    uv sync --locked --project "$(dirname "$project")" || break
done
python3 scripts/setup_openidea.py
```

在 OpenIDEA 里只打开 `agent-runtimes/` 这一个根目录。[配置脚本](./scripts/setup_openidea.py) 在根目录的 `.openidea/run.toml` 里生成 12 个 Run/Debug 配置。每个配置分别指定工作目录和解释器。[根目录的 pyproject.toml](./pyproject.toml) 为各示例指定独立的依赖搜索路径，方便在同一个项目里阅读和调试代码。

- **项目树**。展开 `agent-runtimes → frameworks → agentscope`，就能看到 `framework/`、`sdk/`、`custom_sdk/` 和 `demo/`。
- **运行菜单**。选择 `agentscope / framework`、`agentscope / sdk` 或 `agentscope / demo`。其他框架同理。三个预置 Harness SDK 选择各自的 `main`。默认运行会请求真实模型，离线调试请先在 `Run → Edit Configurations…` 的 Arguments 中填入 `--check`。
- **从旧版升级**。重新执行 `python3 scripts/setup_openidea.py`，再重新打开仓库。脚本会更新与旧版输出完全一致的工作区、解释器和运行配置，保留手动修改过的文件和个人的 `run.local.toml`。如果自己配过内置循环的入口，请将模块名改为 `sdk.main`。

要单独调试根目录的 `shared/` 模块，可在根目录执行 `uv venv --python 3.12`，再运行 `uv pip install --python .venv/bin/python -e '.[mcp]'`。已有根环境时跳过创建步骤。

只想手动配置一个入口时，可以直接在 `Run → Edit Configurations…` 新建 Python 配置。以打开整个仓库、调试 AgentScope 为例。

| 配置项 | 填写内容 |
| --- | --- |
| Working directory | `frameworks/agentscope` |
| Interpreter | 选子项目的 `.venv/bin/python`，也可选 `Custom command` 后在 Command 填 `.venv/bin/python` |
| Execute | `Module` |
| Module | `framework.main`、`sdk.main` 或 `demo.main`，填其中一个 |
| Arguments | `--check` |

用模块名启动可让 Python 从子项目根目录找到相邻的包。切换到 OpenAI Agents SDK 或 Google ADK 时，相应调整工作目录和虚拟环境。旧的 `main.py` 脚本入口仍会转到内置循环。

## 一次配置，运行全部示例

七个项目共 15 个运行入口，四个框架各有三个，三个预置 Harness SDK 各有一个。真实运行时，程序从启动进程继承环境变量。如果已经在 `~/.zshrc` 里用 `export` 导出了这三项，直接从该终端运行即可。刚改完配置时，新开一个 zsh 终端或在当前终端执行 `source ~/.zshrc`。从 IDE 启动时也要让运行进程继承相同的环境。示例不会自行执行 shell 配置或加载项目 `.env`。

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
├── frameworks/
│   ├── agentscope/               # Python，下面展开四个目录
│   │   ├── framework/            # 当作框架使用，自己组装 Agent Loop
│   │   ├── sdk/                  # 当作 SDK 使用，直接调用 Agent.reply()
│   │   ├── custom_sdk/           # 自己把手写循环封装成订单 SDK
│   │   └── demo/                 # 业务方调用 custom_sdk
│   ├── openai-agents-sdk/        # Python，同样的目录结构
│   ├── google-adk/               # Python，同上
│   └── eino/                     # Go，custom_sdk/ 的包名为 customsdk
├── sdks/
│   ├── claude-sdk/               # Claude Code
│   ├── codex-sdk/                # Codex app-server
│   └── deepseek-harness-sdk/     # dsh
├── pyproject.toml                # Python 本地依赖 agent-demo-shared
├── shared/                       # 订单、场景、查询函数、MCP 服务和模型配置
└── scripts/
    ├── check.py                  # 统一离线检查
    └── setup_openidea.py         # 在根项目中生成 Python 调试配置
```

### 各示例为什么选用这些协议

四个框架在应用代码中选择模型适配器。每个框架的三条路径使用同一种模型协议，区别在于谁推进循环、谁对业务方提供接口。顶层 `sdks/` 的三个示例沿用各自运行时的模型接口。

| 示例 | Agent 入口与工具 | 模型协议 | 选择原因与代码 |
| --- | --- | --- | --- |
| [OpenAI Agents SDK](./frameworks/openai-agents-sdk/README.md) | 手写循环或 `Runner`，配合 `@function_tool` | Chat Completions | [OpenAIChatCompletionsModel](./frameworks/openai-agents-sdk/framework/components.py) 将 SDK 内部消息转换为 DeepSeek 兼容的请求。 |
| [Google ADK](./frameworks/google-adk/README.md) | 手写循环或 `Runner`，配合 `FunctionTool` | Chat Completions | [OpenAILlm](./frameworks/google-adk/framework/loop.py) 转换 ADK 的消息和工具定义，[客户端](./frameworks/google-adk/framework/model.py) 补充 DeepSeek 参数。 |
| [CloudWeGo Eino ADK](./frameworks/eino/README.md) | 手写循环或 `ChatModelAgent`，配合 `InferTool` | Chat Completions | [openai.NewChatModel](./frameworks/eino/internal/deepseek/model.go) 把 DeepSeek 的兼容接口接到 Eino 的聊天模型接口上。 |
| [AgentScope 2.x](./frameworks/agentscope/README.md) | 手写循环或 `Agent.reply`，配合 `Toolkit` | Chat Completions | [DeepSeekChatModel](./frameworks/agentscope/framework/components.py) 转换消息并处理 DeepSeek 的思考模式参数。 |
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
| [Google ADK](./frameworks/google-adk/framework/loop.py) | 直接把 `get_order` 交给 `FunctionTool`，ADK 接收字典结果 |
| [OpenAI Agents SDK](./frameworks/openai-agents-sdk/framework/components.py) | 用 `@function_tool` 注册，将查询结果序列化为 JSON 文本 |
| [AgentScope](./frameworks/agentscope/framework/components.py) | 把指定目录的订单表传给 `lookup_order`，通过 `Toolkit` 注册，并向业务方发送工具事件 |
| [Claude Agent SDK](./sdks/claude-sdk/claude_mcp.py) | 在进程内把字典转换成文本块和 `is_error` 标志 |
| [Codex、DeepSeek Harness](./shared/order_mcp.py) | 两者都执行 `python -m shared.order_mcp`，用同一份 FastMCP 服务代码通过 stdio 传递请求和结果 |
| [Eino](./frameworks/eino/internal/orderdemo/tool.go) | 三个入口共用 Go 的 `Lookup` 函数与 `InferTool`，读取相同的订单和场景 JSON |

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

下面节选此前用 `deepseek-v4-pro` 实测默认问题时的关键字段。该次实测覆盖目录调整前的 9 个入口。新增的手写循环和调整后的 SDK 路径另有离线检查，实际模型的调用顺序和措辞可能不同。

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

## 运行命令速查

在选定的子项目目录中安装依赖。六个 Python 项目分别执行 `uv sync --locked`，Eino 执行 `go mod download`。Python 项目通过 [uv](https://docs.astral.sh/uv/) 选择 Python 3.12，Eino 要求 Go 1.23+。请保留根目录的 `pyproject.toml`、`shared/` 和各子项目的相对位置。

| 所在子项目 | 运行方式 | 离线检查 |
| --- | --- | --- |
| AgentScope、OpenAI Agents SDK、Google ADK | 手写循环 | `uv run --locked python -m framework.main --check` |
| 同上 | 框架内置循环 | `uv run --locked python -m sdk.main --check` |
| 同上 | 业务 demo → 订单 SDK | `uv run --locked python -m demo.main --check` |
| Eino | 手写循环 | `go run ./framework --check` |
| Eino | 框架内置循环 | `go run ./sdk --check` |
| Eino | 业务 demo → 订单 SDK | `go run ./demo --check` |
| Claude、Codex、DeepSeek Harness | 调用预置运行时 | `uv run --locked python main.py --check` |

真实调用时去掉 `--check`，可在命令末尾加上自定义问题，例如 `uv run --locked python -m demo.main "查询 DEMO-9999"`。这会向配置的模型服务发送请求并产生费用。所有入口支持 `--help`。

原来的 Python 框架入口 `python main.py` 和 Eino 的 `go run .` 继续运行内置循环。AgentScope 的 `python sdk_demo.py` 和 Eino 的 `go run ./examples/sdk` 转到新的业务 demo。兼容命令不重复计入入口总数。

### 检查整个仓库

各子项目安装好依赖后，从仓库根目录执行以下命令。

```bash
python3 scripts/check.py
```

[检查脚本](./scripts/check.py) 运行共享订单测试、Python 编译和单元测试、Go 静态检查、构建和测试，以及全部 15 个入口的 `--check`。框架示例使用模拟模型响应，验证多次工具调用和结果配对。Claude 与 Codex 检查工具及配置，DeepSeek Harness 启动实际的 `dsh` 与本机模拟服务交互。离线检查不会验证真实密钥或模型服务的可用性。

## 官方资料

- [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview)
- [Codex SDK](https://developers.openai.com/codex/sdk)
- [DeepSeek Harness Python SDK](https://github.com/deepseek-ai/deepseek-harness/blob/master/python/sdk/README.zh.md)
- [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/)
- [Google ADK](https://adk.dev/)
- [Eino](https://www.cloudwego.io/docs/eino/)
- [AgentScope](https://github.com/agentscope-ai/agentscope)
