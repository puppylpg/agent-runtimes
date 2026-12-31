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

## 从提交问题到拿到回答

以[默认问题](../../shared/scenario.json)为例，用户想查 `DEMO-1001` 和 `DEMO-1002` 并计算合计金额。Python 应用只提交一次问题。DeepSeek 决定需要哪些订单数据，Claude Code 负责调度工具，并把查询结果带回模型。

```mermaid
sequenceDiagram
    participant App as Python 应用
    participant SDK as Claude Agent SDK
    participant CC as Claude Code 子进程
    participant LLM as DeepSeek

    App->>SDK: 进入 ClaudeSDKClient 会话
    SDK->>CC: 启动 claude，建立双向连接
    App->>SDK: await client.query(prompt)
    SDK->>CC: 提交问题
    SDK-->>App: query 返回 None
    App->>SDK: 遍历 client.receive_response()
    loop Agent 执行循环
        CC->>LLM: 发送问题和已有上下文
        LLM-->>CC: 请求调用工具或给出回答
        CC-->>SDK: 工具调用请求或回答
        SDK-->>App: AssistantMessage
        opt 需要查单
            CC->>SDK: 请求执行 get_order
            SDK-->>CC: 返回 Python 工具的查询结果
            CC-->>SDK: 工具结果
            SDK-->>App: UserMessage（工具结果）
        end
    end
    CC-->>SDK: 执行状态、回答和统计信息
    SDK-->>App: ResultMessage，随后结束迭代
    App->>SDK: 退出 async with
    SDK->>CC: 关闭连接和子进程
```

1. [`main()`](./main.py#L91-L102) 读取 DeepSeek 配置和用户问题，调用 `run_order_agent()`。180 秒超时覆盖整次问答。
2. [`create_agent_options()`](./agent.py#L12-L65) 配置模型、系统提示词、订单工具和运行限制。进入 [`async with ClaudeSDKClient(...)`](./agent.py#L80-L86) 时，SDK 才启动 Claude Code。
3. [`await client.query(prompt)`](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/client.py#L272-L306) 把问题写给子进程后就返回 `None`。Claude Code 可以多次请求模型，SDK 在后台处理工具调用。应用只需读取消息，无须再执行一遍工具。
4. [`run_order_agent()`](./agent.py#L87-L99) 保存最后的 `ResultMessage`，退出客户端后检查执行状态。成功时，`main()` 打印 `result.result` 中的回答和 `result.num_turns` 中的轮数。

### 只要最终回答，能省掉哪一步？

可以省掉显示进度的回调。把 [`main.py` 中的调用](./main.py#L96-L101) 改成下面这样，调用方就只等最终结果。

```python
async with asyncio.timeout(180):
    result = await run_order_agent(
        prompt,
        api_key=config.api_key,
        model=config.model,
        base_url=config.anthropic_base_url,
    )
print(result.result)
```

调用方能直接等到结果，是因为 `run_order_agent()` 在内部读完了这次回复。下面两个 `if` 分别负责展示进度和保存结果。

```python
async for message in client.receive_response():
    if on_message is not None:
        on_message(message)        # 可选，交给 show_event 展示进度
    if isinstance(message, ResultMessage):
        result = message           # 保存本次问答的结束消息
```

- **[`client.receive_response()`](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/client.py#L602-L605) 返回一个异步迭代器。** 用 `async for` 逐条读取消息。迭代器把 `ResultMessage` 交给循环体后会自动结束。
- **`ResultMessage` 是这次回复的最后一条消息。** 它和中间消息走同一条流，不能单独 `await`。达到轮次上限也会收到结束消息，因此还要检查 `subtype == "success"` 且 `is_error` 为假。
- **[`show_event()`](./main.py#L27-L41) 只负责展示进度。** 去掉 `on_message=show_event` 后，循环仍然读取消息并保存结果。

也可以直接遍历 `client.receive_messages()`，自行判断哪条消息标志着本次回复结束。`receive_response()` 已经做了这一步。如果只调用 `client.query()` 就退出 `async with`，SDK 会断开连接，应用拿不到最终回答。

## 一次提问怎样查到两笔订单

下面展开第一张图中的工具调用过程。假设 DeepSeek 一次返回两个 `tool_use`，每个对应一笔订单。即使模型分两轮查询，应用也只需调用一次 `client.query()`。

```mermaid
sequenceDiagram
    participant T as get_order 工具
    participant P as Python 应用与 SDK
    participant C as Claude Code 子进程
    participant D as DeepSeek
    Note over T,P: 同一个 Python 进程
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

## 安装包里有什么，源码在哪里

本例锁定 [Python SDK 0.2.189](./pyproject.toml)。官方 wheel [附带](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/scripts/download_cli.py#L336-L372) [Claude Code 2.1.332](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_cli_version.py)。SDK [优先使用随包的 CLI](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/transport/subprocess_cli.py#L273-L300)，也可以在 `ClaudeAgentOptions.cli_path` 指定兼容版本。

进入 `async with ClaudeSDKClient(...)` 时，SDK 才[建立连接](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/client.py#L159-L174)并[启动子进程](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/transport/subprocess_cli.py#L828-L850)。Python 封装层可查源码，Claude Code 的完整循环未公开。详见[开源范围](../../docs/source-code.md)和 [SDK API](https://code.claude.com/docs/en/agent-sdk/python)。
