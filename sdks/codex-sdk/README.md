# Codex Python SDK + DeepSeek 订单查询 Agent

在 [agent.py](./agent.py) 中，Python 只提交一次问题，然后用 `async for event in turn.stream()` 显示两笔订单的查询过程。谁负责把两份结果交回模型，拿到合计 **428 元** 的回答？

**本机 Codex 子进程里的 Rust 核心 `codex-core` 负责推进 Agent Loop。** Python SDK 启动这个进程、发送请求、解析事件。远端 DeepSeek 根据问题和工具描述选择动作，另一个本地 Python 进程执行 `get_order(orderId)`，读取[演示订单](../../shared/orders.json)。应用里的 `async for` 只负责接收事件。

## 一次提问如何查两笔订单

一个 `thread` 保存会话上下文，一个 `turn` 包含一次提问引发的模型请求、工具调用和最终回答。下图假设 DeepSeek 在同一次响应里请求查询两笔订单。模型也可以先查一笔，再根据结果决定查下一笔。这两种情况都只需要应用调用一次 `thread.turn(prompt)`。

```mermaid
sequenceDiagram
    participant A as Python 应用与 SDK
    participant C as 本机 Codex 子进程
    participant T as 本机订单 MCP 服务
    participant M as 远端 DeepSeek
    A->>C: 启动 codex app-server，通过 stdio 初始化
    A->>C: thread/start，注册 orders 服务
    C->>T: 启动 python -m shared.order_mcp
    C->>T: MCP 初始化和 tools/list
    T-->>C: get_order 的描述和参数定义
    A->>C: turn/start，提交两笔订单的问题
    C->>M: POST /responses，发送指令、问题和工具定义
    M-->>C: 请求调用 get_order 两次
    loop 每笔订单各调用一次
        C-->>A: item/started，工具调用开始
        C->>T: MCP tools/call，传入订单号
        T-->>C: 返回订单数据，金额单位为分
        C-->>A: item/completed，工具调用完成
    end
    C->>M: POST /responses，按调用 ID 回填两份结果
    M-->>C: 返回商品、状态和合计 428 元
    C-->>A: item/completed，助手最终消息
    C-->>A: turn/completed，本轮结束
```

图里有两条独立的本机管道。Python SDK 通过 **App Server 的 JSON-RPC 协议** 和 Codex 通信。Codex 作为 **MCP 客户端**，通过另一条 stdio 管道访问 [FastMCP 服务](../../shared/order_mcp.py)。服务调用 [shared.orders.get_order](../../shared/orders.py)，查得机械键盘 `DEMO-1001` 为 29900 分，无线鼠标 `DEMO-1002` 为 12900 分。

两次调用的函数名都是 `get_order`。Codex 给每份返回值附上对应的 `call_id`，即使后查的订单先返回，模型也能把金额和订单号对上，再根据[场景指令](../../shared/scenario.json)换算成元并回答。

## 不用 MCP，能直接传入 get_order 吗？

可以，见 [`agent.py` 中的注释](./agent.py#L105-L117)。[本项目锁定的 `openai-codex==0.172.0`](./pyproject.toml) 还没有 `with_tools()`，运行 `main.py` 仍走上面的 MCP 路径。注释采用 [Codex 主分支的 Python 工具接口](https://github.com/openai/codex/blob/main/sdk/python/docs/python-tools.md)，需要支持该接口的 Python SDK 自行启动配套的本地 App Server，并保留默认的 `experimental_api=True`。只换 `CODEX_BIN` 无法给 Python 包增加这个方法。

两种写法都用 [同一份 DeepSeek 配置](./agent.py#L35-L59) 和 [默认问题](../../shared/scenario.json) 查询 `DEMO-1001`、`DEMO-1002`。区别在于 DeepSeek 要查订单时，Codex 把订单号交给谁。

| | 当前可运行的 MCP 示例 | 注释里的 Python 函数示例 |
| --- | --- | --- |
| 创建线程前 | 配置启动命令 `python -m shared.order_mcp` | 移除 `mcp_servers`，用 `codex.with_tools(tools=[get_order])` 返回的对象创建线程 |
| 调用工具 | Codex 通过 `tools/call` 请求独立的订单服务进程 | Codex 通过 `item/tool/call` 请求应用里的 SDK 执行 [`get_order`](../../shared/orders.py#L53-L55) |
| 观察工具事件 | `mcpToolCall` | `dynamicToolCall` |

```mermaid
sequenceDiagram
    participant A as Python 应用与 SDK
    participant C as Codex 子进程
    participant M as DeepSeek
    A->>C: thread/start，声明 get_order
    A->>C: turn/start，提交两笔订单的问题
    C->>M: 问题和工具定义
    M-->>C: 请求查询两笔订单
    loop 每个订单号各一次
        C->>A: item/tool/call，传入订单号
        A->>A: 执行 get_order(orderId)
        A-->>C: 返回订单数据
    end
    C->>M: 按调用 ID 回填两份结果
    M-->>C: 机械键盘 299 元，无线鼠标 129 元，合计 428 元
    C-->>A: 最终回答和本轮结束事件
```

少了一个订单服务进程，**Agent Loop 仍在 Codex 子进程里**。Python SDK 通过已有的 JSON-RPC 连接接收回调，`turn.stream()` 只观察事件。函数用的是[应用进程的权限](https://github.com/openai/codex/blob/main/sdk/python/docs/api-reference.md#python-tools)，Codex 的只读沙箱不限制这个回调。

## SDK 启动的是哪个 Codex

终端输入 `codex`，默认进入交互式界面（TUI）。本例的 Python SDK 使用同一款程序的另一个入口，启动 `codex app-server --listen stdio://`，实际还会传入模型等配置。这个模式通过标准输入输出接收程序请求，无需在终端里预先打开 Codex。

默认安装时，`openai-codex==0.172.0` 会拉取同版本的 `openai-codex-cli-bin`。前者提供 Python 接口，后者按操作系统和 CPU 架构分发编译好的 Codex。这样 SDK 可以固定配套版本，项目无需依赖终端 `PATH` 里恰好装了哪个版本。两份 Codex 的路径和版本可以不同。下文也给出了复用本机 CLI 的方法。

### 从源码看各部分如何配合

下表链接都固定到 [openai/codex 的 rust-v0.172.0](https://github.com/openai/codex/tree/rust-v0.172.0)。这里的 CLI、核心、App Server 和 SDK 采用 [Apache 2.0 许可证](https://github.com/openai/codex/blob/rust-v0.172.0/LICENSE)。开发者既能直接安装二进制，也能查看推进循环的源码。[官方开源清单](https://developers.openai.com/codex/open-source/)列出的 IDE 扩展和 Codex Cloud 服务仍未开源。

| 源码位置 | 读代码时看什么 |
| --- | --- |
| [sdk/python](https://github.com/openai/codex/blob/rust-v0.172.0/sdk/python/src/openai_codex/client.py#L229-L263) | Python 客户端拼装启动参数，调用 `subprocess.Popen` 并连接子进程的标准输入输出 |
| [sdk/python-runtime](https://github.com/openai/codex/tree/rust-v0.172.0/sdk/python-runtime) | 发布时把编译产物打成各平台的 `openai-codex-cli-bin` wheel。查找 Agent Loop 的实现要看下面的 Rust 核心 |
| [codex-rs/cli](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/cli/src/main.rs#L1087-L1290) | 同一个可执行程序解析参数，选择交互界面、`app-server` 等入口 |
| [codex-rs/tui](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/tui/src/lib.rs#L309-L335) | 本地交互界面可以在进程内启动 App Server。Python 示例则通过子进程访问它 |
| [codex-rs/app-server](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server/src/lib.rs#L424-L503) | 接收客户端请求，管理会话与执行轮次，向客户端发送进度和结果 |
| [codex-rs/core](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/session/turn.rs#L198-L220) | 从 `run_turn` 进入[模型请求循环](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/session/turn.rs#L536-L646)，遇到[工具调用](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/stream_events_utils.rs#L357-L400)时执行工具，标记还需要再请求模型 |
| [sdk/typescript](https://github.com/openai/codex/blob/rust-v0.172.0/sdk/typescript/src/exec.ts#L85-L98) | 同一标签里的 TypeScript SDK 启动 `codex exec --experimental-json`，逐行读取 JSON 事件。不同语言和版本可选用不同入口 |

### 对照其他 SDK

| 订单示例 | 谁执行 Agent Loop | 工具在哪里执行 |
| --- | --- | --- |
| 本例 `openai-codex` 0.172.0 | Python SDK 启动 Codex 子进程，进程中的 `codex-core` 推进循环 | Codex 启动单独的订单 MCP 服务进程 |
| Codex 主分支的 `with_tools()`（仅注释） | 仍由 Codex 子进程中的 `codex-core` 推进循环 | 应用进程里的 SDK 直接调用 Python 函数 |
| [Claude Agent SDK](../claude-sdk/) | Python SDK 启动 Claude Code 子进程，Claude Code 通过 Messages API 请求 DeepSeek | 应用进程提供 SDK 内的 MCP 工具 |
| [OpenAI Agents SDK Python v1 alpha](../openai-agents-sdk-v1/) | [PyO3 扩展直接链接 `codex-core` 0.173.0](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/native/codex/Cargo.toml#L17-L30)，循环在 Python 应用进程里运行 | 应用注册 Python 函数工具 |

对照本例与 OpenAI Agents SDK v1 可以看到，同一套 Rust 核心既能随可执行程序单独启动，也能作为库嵌入 Python。若想自己写模型和工具之间的循环，可以看 [OpenAI Agents SDK v0 的手写示例](../../frameworks/openai-agents-sdk/framework/loop.py)。

## 运行

需要 Python 3.11+ 和 [uv](https://docs.astral.sh/uv/)。`.python-version` 选择 Python 3.12。从仓库根目录执行。前三行可以在没有 API Key 的情况下完成，后面的真实查询需要配置 DeepSeek。

```bash
cd sdks/codex-sdk
uv sync --locked
uv run main.py --check
uv run main.py
uv run main.py "查询 DEMO-1001 的商品、金额和状态"
uv run main.py "帮我查询 DEMO-9999"
```

实际运行从启动进程的环境读取配置，详见 [共享配置](../../shared/deepseek_config.py)。如果刚编辑过 `~/.zshrc`，请在同一个终端先执行 `source ~/.zshrc`。无需项目 `.env` 或 OpenAI 登录。

| 环境变量 | 用途 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 必填。Codex 的自定义模型提供方从该变量读取密钥 |
| `DEEPSEEK_MODEL` | 默认 `deepseek-flash` |
| `DEEPSEEK_BASE_URL` | 默认 `https://api.deepseek.com`，Codex 在根地址后追加 `/responses` |

DeepSeek 官方根地址同时支持 Chat Completions 和 Responses。使用自定义网关时，需要支持流式 Responses 和 Codex 的 MCP 工具命名空间（`namespace`）。仅实现 Chat Completions 的网关无法运行这个示例。真实调用会消耗 DeepSeek API 额度。

依赖版本见 [uv.lock](./uv.lock)。MCP 固定在 `mcp==1.30.0`，因为这里使用 v1 的 FastMCP API。运行本例无需另外安装 Node.js。

如已安装同版 Codex CLI，可选用环境变量 `CODEX_BIN` 指定该程序的绝对路径，并跳过 SDK 附带的运行时。

```bash
uv sync --locked --no-install-package openai-codex-cli-bin
export CODEX_BIN=/absolute/path/to/codex
uv run --locked --no-sync main.py
```

## 对照 Python 调用和协议

示例在启动 app-server 时注册名为 `deepseek_demo` 的 DeepSeek 提供方，设置 `wire_api="responses"`、`env_key="DEEPSEEK_API_KEY"` 和 `base_url`。线程沿用同一提供方和模型。下面摘出一次问答的主要步骤，完整的错误处理与清理见 [agent.py](./agent.py)。

```python
# 初始化时启动 app-server 并完成 initialize / initialized 握手。
config = runtime_config(directory, home, model, base_url)
async with AsyncCodex(config) as codex:
    # thread/start 创建临时会话，指定模型、指令、权限和订单 MCP 服务。
    thread = await codex.thread_start(**thread_options(directory, model))
    # turn/start 提交一次提问，拿到用于订阅事件的句柄。
    turn = await thread.turn(prompt)
    async for event in turn.stream():
        # 观察工具事件和回答，收到 turn/completed 后检查本轮是否成功。
        ...
```

[main.py](./main.py) 接收自定义问题并打印最终回答。实际代码把初始化和执行都放在 `try/finally` 内，保证初始化期间被取消也会调用 `close()`。超过 120 秒或发生 API 错误时以非零状态退出。

## 配置范围

每次问答都会创建两个临时目录，等子进程退出后一起清理。

- `CodexConfig.cwd` 指向空工作区，避免加载本仓库的项目配置。`uv sync --locked` 会把共享包装入项目虚拟环境。Codex 用 `sys.executable` 指定该环境的 Python，再用 `-m shared.order_mcp` 启动工具服务，因此工作目录变化不影响模块加载。
- `CodexConfig.env` 为 app-server 指定临时的 `CODEX_HOME`，避免混入个人配置中的指令和 MCP 服务。子进程从环境继承 `DEEPSEEK_API_KEY`，命令行只传变量名。父进程的配置与登录记录保持原样。

线程注册 `orders` 服务，只启用 `get_order`。示例还关闭了 shell、搜索、hooks、插件等与订单查询无关的功能。系统和管理员配置仍然生效。

`Sandbox.read_only` 配置 Codex 的本地执行限制。即使关闭 shell，`codex-core` 仍能推进循环、调用 MCP 工具。独立的 MCP 服务按自己的权限执行，不能单凭这里的只读设置推断它也只能读文件。

## 无 Key 检查

```bash
uv run main.py --help
uv run main.py --check
uv run python -m compileall -q main.py agent.py ../../shared
```

`--check` 用虚构配置验证提供方、模型、Responses 端点、临时目录、凭据变量和 MCP 工具列表。它从线程配置中提取实际的启动命令与参数，在空目录中启动 FastMCP 子进程，经 MCP 协议调用工具，检查两笔订单、合计金额、订单不存在和格式错误。检查不读取用户 Codex 配置，不启动 Codex app-server，也不请求模型。

离线检查通过不代表真实 API 已连通。运行真实任务前需要有效 API Key、可用模型以及正常的 Codex runtime。复制项目时请保留与 `shared/` 的相对位置。

## 官方资料

- [DeepSeek 接入 Codex](https://api-docs.deepseek.com/zh-cn/quick_start/agent_integrations/codex/)
- [DeepSeek Responses API](https://api-docs.deepseek.com/zh-cn/guides/responses_api/)
- [Codex SDK（包含 Python）](https://developers.openai.com/codex/sdk/)
- [Python SDK API](https://github.com/openai/codex/blob/rust-v0.172.0/sdk/python/docs/api-reference.md)
- [Codex MCP 配置](https://developers.openai.com/codex/mcp/)
- [MCP Python SDK v1](https://github.com/modelcontextprotocol/python-sdk/tree/v1.x)
