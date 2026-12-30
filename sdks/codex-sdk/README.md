# Codex Python SDK 订单助手

Python 提交一次 `thread.turn(prompt)`。本机 `codex app-server` 子进程里的 Rust 核心负责请求模型、调用订单 MCP 服务和回填结果。

## 运行

```bash
cd sdks/codex-sdk
uv sync --locked
uv run --locked python main.py --mock_llm
```

[`--mock_llm`](./main.py) 验证模型和线程配置，并在空目录中启动真实的 [FastMCP 服务](../../shared/order_mcp.py)检查两笔订单和错误分支。离线检查跳过 Codex 和模型请求。

[配置 DeepSeek](../../docs/running.md#配置-deepseek) 后，在当前目录运行 `uv run --locked python main.py "查询 DEMO-1001"` 会产生真实请求。自建网关需支持流式 [Responses API](https://api-docs.deepseek.com/zh-cn/guides/responses_api/) 和 Codex 的 MCP 工具命名空间（`namespace`）。

## 一次提问如何查两笔订单

```mermaid
sequenceDiagram
    participant A as Python 应用与 SDK
    participant C as Codex 子进程
    participant T as 订单 MCP 子进程
    participant M as DeepSeek
    A->>C: 启动 app-server，建立 stdio JSON-RPC 连接
    A->>C: thread/start，注册 orders 服务
    C->>T: 启动 python -m shared.order_mcp，发现工具
    A->>C: turn/start，提交问题
    C->>M: POST /responses
    M-->>C: 两个 get_order 调用
    loop 每笔订单
        C-->>A: item/started
        C->>T: tools/call，传入订单号
        T-->>C: 订单数据
        C-->>A: item/completed
    end
    C->>M: 按 call_id 回填两份结果
    M-->>C: 最终回答
    C-->>A: 助手消息和 turn/completed
```

- [runtime_config](./agent.py#L35-L75) 设置临时工作区和 `CODEX_HOME`，隔离个人指令与 MCP 配置。Codex 从环境读取密钥，命令行只传变量名。
- [thread_options](./agent.py#L78-L90) 使用只读沙箱，订单服务只启用 `get_order`。MCP 进程按自身权限运行。
- [turn.stream()](./agent.py#L119-L153) 用于展示进度和读取回答。收到 `turn/completed` 后还要检查状态。整轮限时 120 秒，退出时关闭子进程。

## 不用 MCP，能直接传入 get_order 吗？

可以，见 [`with_tools()` 注释示例](./agent.py#L105-L117)。**锁定的 `openai-codex==0.172.0` 没有这个方法**，只替换 `CODEX_BIN` 无效。需要支持[该接口的 Python SDK](https://github.com/openai/codex/blob/main/sdk/python/docs/python-tools.md)及配套的 App Server，并保留默认的 `experimental_api=True`。

移除 `mcp_servers`，用 `codex.with_tools(tools=[get_order])` 返回的对象创建线程。此时模型请求查单后，工具调用走已有的 JSON-RPC 连接。

```mermaid
sequenceDiagram
    participant C as Codex 子进程
    participant A as Python 应用与 SDK
    C->>A: item/tool/call，传入订单号
    Note over A: 调用 get_order(orderId)
    A-->>C: 返回订单数据
```

此时工具按[应用进程的权限](https://github.com/openai/codex/blob/main/sdk/python/docs/api-reference.md#python-tools)执行，进度事件变为 `dynamicToolCall`。循环仍在 Codex 子进程里。

## SDK 启动的是哪个 Codex

[uv.lock](./uv.lock) 固定了 Python SDK 和 `openai-codex-cli-bin` 的版本，均为 `0.172.0`。SDK 默认启动配套的 `codex app-server --listen stdio://`。要复用本机同版 CLI，可以跳过运行时包，指定可执行文件的绝对路径。

```bash
uv sync --locked --no-install-package openai-codex-cli-bin
export CODEX_BIN=/absolute/path/to/codex
uv run --locked --no-sync python main.py
```

### 从源码看各部分如何配合

以下链接固定到 [rust-v0.172.0](https://github.com/openai/codex/tree/rust-v0.172.0)。

| 组件 | 关键代码 |
| --- | --- |
| [Python SDK](https://github.com/openai/codex/blob/rust-v0.172.0/sdk/python/src/openai_codex/client.py#L242-L278) | 拼装启动参数，调用 `subprocess.Popen` 并连接管道。配套二进制由 [python-runtime](https://github.com/openai/codex/tree/rust-v0.172.0/sdk/python-runtime) 分发。 |
| [CLI](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/cli/src/main.rs#L1300-L1383) | 选择 `app-server` 入口。交互式 [TUI](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/tui/src/lib.rs#L309-L335) 也可以在进程内启动 App Server。 |
| [App Server](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server/src/lib.rs#L843-L853) | 建立 stdio 连接，再[分发 JSON-RPC 请求](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server/src/lib.rs#L1249-L1268)。 |
| [Rust 核心](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/session/turn.rs#L198-L220) | 从 `run_turn` 追到[模型请求和继续条件](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/session/turn.rs#L632-L716)，再看[工具调度](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/stream_events_utils.rs#L357-L400)。 |
| [TypeScript SDK](https://github.com/openai/codex/blob/rust-v0.172.0/sdk/typescript/src/exec.ts#L85-L98) | 同版本采用另一个入口 `codex exec --experimental-json`，[启动进程并读取事件](https://github.com/openai/codex/blob/rust-v0.172.0/sdk/typescript/src/exec.ts#L203-L247)。 |
