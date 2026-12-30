# Claude Agent SDK 订单助手

Claude Code 在子进程里请求模型，`get_order` 则在 Python 应用里执行。两者通过 SDK 的双向 stdio 连接交换消息。

## 安装和离线检查

```bash
cd sdks/claude-sdk
uv sync --locked
uv run --locked python main.py --mock_llm
```

[`--mock_llm`](./main.py) 只检查 DeepSeek 的配置映射和进程内 MCP 工具。它用内存 MCP 客户端查两笔订单并验证两个错误分支，跳过 Claude Code 和模型请求。

[配置 DeepSeek](../../docs/running.md#配置-deepseek) 后，在当前目录运行 `uv run --locked python main.py "查询 DEMO-1001"` 会产生真实请求。自建网关需支持流式 [Messages API](https://api-docs.deepseek.com/zh-cn/guides/anthropic_api/) 和工具调用。示例将密钥和网关地址分别映射到子进程的 `ANTHROPIC_AUTH_TOKEN` 和 `ANTHROPIC_BASE_URL`。

## 一次提问怎样查到两笔订单

```mermaid
sequenceDiagram
    participant P as Python 应用与 SDK
    participant T as get_order 工具
    participant C as Claude Code 子进程
    participant D as DeepSeek
    Note over P,T: 同一个 Python 进程
    P->>T: 注册 MCP 服务 orders
    P->>C: 进入 async with，启动 claude
    P->>C: query 提交问题
    C->>D: POST /anthropic/v1/messages
    D-->>C: 两个 tool_use
    loop 每笔订单
        C->>P: mcp_message（stdout）
        P->>T: 调用 get_order
        T-->>P: 订单数据
        P-->>C: control_response（stdin）
    end
    C->>D: 带上两份 tool_result 再次请求
    D-->>C: 最终回答
    C-->>P: ResultMessage
```

- [claude_mcp.py](./claude_mcp.py) 用 `@tool` 和 `create_sdk_mcp_server` 注册工具。SDK 收到 [`mcp_message`](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/query.py#L711-L743) 后调用 Python 函数，再把文本和错误标记写回子进程。
- [agent.py](./agent.py#L48-L64) 关闭内置工具，只预批准 `mcp__orders__get_order`。每次运行使用临时配置和工作目录，最多 6 轮。`max_budget_usd=0.5` 按 CLI 估价，不能精确限制 DeepSeek 账单。
- [run_order_agent](./agent.py#L68-L98) 读取消息直至 `ResultMessage`，再检查任务是否成功。[main.py](./main.py) 设置 180 秒总超时，`show_event()` 只展示进度。

## 安装包里有什么，源码在哪里

本例锁定 [Python SDK 0.2.189](./pyproject.toml)。官方 wheel [附带](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/scripts/download_cli.py#L336-L372) [Claude Code 2.1.332](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_cli_version.py)。SDK [优先使用随包的 CLI](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/transport/subprocess_cli.py#L273-L300)，也可以在 `ClaudeAgentOptions.cli_path` 指定兼容版本。

进入 `async with ClaudeSDKClient(...)` 时，SDK 才[建立连接](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/client.py#L159-L174)并[启动子进程](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/transport/subprocess_cli.py#L828-L850)。Python 封装层可查源码，Claude Code 的完整循环未公开。详见[开源范围](../../docs/source-code.md)和 [SDK API](https://code.claude.com/docs/en/agent-sdk/python)。
