# 一个 get_order，几种调用方式

打开 [`shared/orders.py`](../shared/orders.py#L53-L55)，`get_order("DEMO-1001")` 就是一次普通的 Python 函数调用。模型看到的是工具名、说明和参数格式。等模型说“帮我查 DEMO-1001”，**跑循环的代码怎么找到并执行这个函数**，才是几种接法的区别。

## 为什么有的示例要用 MCP

Google ADK 的循环和函数在同一进程。[注册时](../frameworks/google-adk/framework/loop.py#L35-L36)写 `FunctionTool(get_order)`，[执行时](../frameworks/google-adk/framework/loop.py#L70-L77)按名字从 `request.tools_dict` 取出工具，传入参数就能调用。仓库里的四个框架和 Agents SDK v1 的示例都不需要 MCP。

换成独立的 CLI 子进程，它拿不到父进程内存里的 Python 函数对象。两个进程得传消息。[MCP](https://modelcontextprotocol.io/docs/learn/architecture) 规定了如何列出工具（`tools/list`）、按名字和参数调用工具（`tools/call`）并返回结果。这里有两种接法，都不用开 HTTP 端口。

- **Claude 回到原来的 Python 进程。** [`create_order_server()`](../sdks/claude-sdk/claude_mcp.py#L29-L32) 把回调放进名为 `orders` 的进程内 MCP 服务，[`mcp_servers`](../sdks/claude-sdk/agent.py#L49-L55) 把服务交给 SDK。`claude` 子进程通过标准输出发来请求，SDK [分发消息](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/query.py#L711-L743)并[调用回调](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/__init__.py#L620-L633)。在 [`claude_get_order`](../sdks/claude-sdk/claude_mcp.py#L20-L21) 里就能看到熟悉的 `get_order(args["orderId"])`。
- **Codex 示例另起一个 Python 进程。** [`thread_config()`](../sdks/codex-sdk/agent.py#L20-L32) 交给 Codex 的是启动命令。App Server 启动 [`shared.order_mcp`](../shared/order_mcp.py#L31-L32)，通过标准输入输出调用 [`@server.tool` 注册的函数](../shared/order_mcp.py#L18-L23)。原应用里的 [`turn.stream()`](../sdks/codex-sdk/agent.py#L126-L140) 只展示工具事件，在这里再查一次就重复了。

## Codex 可以不用 MCP 吗

可以。跨进程调用也能复用 App Server 和 Python SDK 之间的 JSON-RPC 连接，见[两种接法的时序图](../sdks/codex-sdk/README.md)。

本项目锁定的 `openai-codex==0.172.0` 没有 `with_tools()`，但同版 App Server 已有实验性的 [`dynamicTools`](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server-protocol/src/protocol/v2/thread.rs#L154-L160)，可以用 [`item/tool/call`](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server-protocol/src/protocol/common.rs#L1964-L1968) 请求客户端执行函数。[上游 Python SDK](https://github.com/openai/codex/blob/main/sdk/python/docs/python-tools.md) 进一步把这套协议封装成了 `with_tools()`。

## 在哪里注册工具

| 示例 | 共享查询怎样变成工具 |
| --- | --- |
| [Google ADK](../frameworks/google-adk/framework/loop.py#L36) | 直接把 `get_order` 交给 `FunctionTool`，ADK 接收字典结果 |
| [OpenAI Agents SDK v0](../frameworks/openai-agents-sdk/framework/components.py#L37-L47) | 用 `@function_tool` 注册，将查询结果序列化为 JSON 文本 |
| [AgentScope](../frameworks/agentscope/framework/components.py#L63-L87) | 把指定目录的订单表传给 `lookup_order`，通过 `Toolkit` 注册，并向业务方发送工具事件 |
| [Eino](../frameworks/eino/internal/orderdemo/tool.go#L14) | 三个入口共用 Go 的 `Lookup` 函数与 `InferTool`，读取相同的订单和场景 JSON |
| [OpenAI Agents SDK v1 Alpha](../sdks/openai-agents-sdk-v1/agent.py#L17-L32) | `@codex.function_tool` 注册 Python 函数，函数返回订单字典，由 SDK 转成 JSON 文本 |
| [Claude Agent SDK](../sdks/claude-sdk/claude_mcp.py#L14-L32) | 在应用进程内注册 MCP 工具，把字典转换成文本块和 `is_error` 标志 |
| [Codex](../sdks/codex-sdk/agent.py#L20-L32)、[DeepSeek Harness](../sdks/deepseek-harness-sdk/agent.py#L29-L40) | 两者各自启动 `python -m shared.order_mcp`，复用同一份 [FastMCP 服务代码](../shared/order_mcp.py#L14-L32) |
| [Codex 主分支的 Python 函数接口（仅注释）](../sdks/codex-sdk/agent.py#L105-L117) | `codex.with_tools(tools=[get_order])` 把函数绑定到新线程，SDK 在应用进程执行它，无需启动订单 MCP 服务 |

## 在哪里改查询逻辑

七个 Python 项目通过各自的 `pyproject.toml` 引用[仓库根目录的本地包](../pyproject.toml) `agent-demo-shared`。`uv sync --locked` 会以可编辑方式安装它。Eino 用 Go 实现相同的查询。两种语言共用[订单数据](../shared/orders.json)与[场景配置](../shared/scenario.json)。

- 想改订单号的格式或错误码，查看 Python 的 [`lookup_order`](../shared/orders.py#L31-L50) 和 Go 的 [`Lookup`](../frameworks/eino/internal/orderdemo/data.go)。
- 想改工具结果的包装格式，只改对应的适配器。例如 [Claude 的回调](../sdks/claude-sdk/claude_mcp.py#L14-L28)负责把订单字典转换为文本块。
- 想看模型如何收到查询结果，可以对照[三种模型协议中的请求片段](./model-protocols.md#用一笔订单对比三种协议)。
